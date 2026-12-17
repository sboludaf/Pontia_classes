#!/usr/bin/env python3
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    Stack,
    CustomResource,
    aws_ec2 as ec2,
    aws_ecr_assets as ecr_assets,
    aws_ecs as ecs,
    aws_elasticloadbalancingv2 as elbv2,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_rds as rds,
    custom_resources as cr,
)
from constructs import Construct


ROOT = Path(__file__).resolve().parent


class LotteryStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Dos AZ sin NAT: ECS sale a internet desde subredes públicas para ECR,
        # logs y secretos; RDS solo ocupa subredes aisladas sin ruta a internet.
        vpc = ec2.Vpc(
            self,
            "Vpc",
            availability_zones=[
                cdk.Fn.select(index, cdk.Fn.get_azs()) for index in range(2)
            ],
            nat_gateways=0,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="Public", subnet_type=ec2.SubnetType.PUBLIC, cidr_mask=24
                ),
                ec2.SubnetConfiguration(
                    name="Database",
                    subnet_type=ec2.SubnetType.PRIVATE_ISOLATED,
                    cidr_mask=24,
                ),
            ],
        )
        public_subnets = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC)

        # Las tareas tienen IP pública para salida, pero solo aceptan tráfico
        # del ALB; PostgreSQL acepta conexiones únicamente desde el backend.
        alb_sg = ec2.SecurityGroup(self, "AlbSecurityGroup", vpc=vpc)
        alb_sg.add_ingress_rule(ec2.Peer.any_ipv4(), ec2.Port.tcp(80), "Public HTTP")

        frontend_sg = ec2.SecurityGroup(self, "FrontendSecurityGroup", vpc=vpc)
        frontend_sg.add_ingress_rule(alb_sg, ec2.Port.tcp(80), "ALB to frontend")

        backend_sg = ec2.SecurityGroup(self, "BackendSecurityGroup", vpc=vpc)
        backend_sg.add_ingress_rule(alb_sg, ec2.Port.tcp(8000), "ALB to API")

        database_sg = ec2.SecurityGroup(self, "DatabaseSecurityGroup", vpc=vpc)
        database_sg.add_ingress_rule(
            backend_sg, ec2.Port.tcp(5432), "API to PostgreSQL"
        )
        bootstrap_sg = ec2.SecurityGroup(self, "BootstrapSecurityGroup", vpc=vpc)
        database_sg.add_ingress_rule(
            bootstrap_sg, ec2.Port.tcp(5432), "Bootstrap task to PostgreSQL"
        )

        # Una instantánea final conserva los datos si se destruye el stack.
        database = rds.DatabaseInstance(
            self,
            "Database",
            engine=rds.DatabaseInstanceEngine.postgres(
                version=rds.PostgresEngineVersion.VER_16
            ),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_ISOLATED
            ),
            apply_immediately=True,
            publicly_accessible=False,
            security_groups=[database_sg],
            instance_type=ec2.InstanceType.of(
                ec2.InstanceClass.T4G, ec2.InstanceSize.SMALL
            ),
            iam_authentication=True,
            allocated_storage=20,
            storage_encrypted=True,
            credentials=rds.Credentials.from_generated_secret("lottery"),
            database_name="lottery",
            backup_retention=Duration.days(7),
            removal_policy=cdk.RemovalPolicy.SNAPSHOT,
        )

        # CDK construye ambas imágenes para x86_64 incluso en equipos Mac ARM
        # y las publica en el ECR de bootstrap.
        cluster = ecs.Cluster(self, "Cluster", vpc=vpc)
        frontend_task = ecs.FargateTaskDefinition(
            self,
            "FrontendTask",
            cpu=256,
            memory_limit_mib=512,
            runtime_platform=ecs.RuntimePlatform(
                cpu_architecture=ecs.CpuArchitecture.X86_64,
                operating_system_family=ecs.OperatingSystemFamily.LINUX,
            ),
        )
        frontend_task.add_container(
            "frontend",
            image=ecs.ContainerImage.from_asset(
                str(ROOT / "frontend"),
                build_args={"NGINX_CONFIG": "aws.conf.template"},
                platform=ecr_assets.Platform.LINUX_AMD64,
            ),
            logging=ecs.LogDrivers.aws_logs(
                stream_prefix="frontend",
                log_group=logs.LogGroup(
                    self,
                    "FrontendLogs",
                    retention=logs.RetentionDays.ONE_WEEK,
                    removal_policy=cdk.RemovalPolicy.DESTROY,
                ),
            ),
            port_mappings=[ecs.PortMapping(container_port=80)],
        )

        backend_task = ecs.FargateTaskDefinition(
            self,
            "BackendTask",
            cpu=256,
            memory_limit_mib=512,
            runtime_platform=ecs.RuntimePlatform(
                cpu_architecture=ecs.CpuArchitecture.X86_64,
                operating_system_family=ecs.OperatingSystemFamily.LINUX,
            ),
        )
        backend_task.add_container(
            "backend",
            image=ecs.ContainerImage.from_asset(
                str(ROOT / "backend"), platform=ecr_assets.Platform.LINUX_AMD64
            ),
            logging=ecs.LogDrivers.aws_logs(
                stream_prefix="backend",
                log_group=logs.LogGroup(
                    self,
                    "BackendLogs",
                    retention=logs.RetentionDays.ONE_WEEK,
                    removal_policy=cdk.RemovalPolicy.DESTROY,
                ),
            ),
            # La API firma un token IAM por conexión usando su rol de tarea.
            # Nunca recibe el secreto maestro ni PGPASSWORD.
            environment={
                "PGHOST": database.db_instance_endpoint_address,
                "PGPORT": database.db_instance_endpoint_port,
                "PGDATABASE": "lottery",
                "PGUSER": "lottery_app",
                "PG_AUTH_MODE": "iam",
                "PGSSLMODE": "verify-full",
                "PGSSLROOTCERT": "/etc/ssl/certs/rds-global-bundle.pem",
                "AWS_REGION": self.region,
            },
            port_mappings=[ecs.PortMapping(container_port=8000)],
        )
        database.grant_connect(backend_task.task_role, "lottery_app")

        # Un job Fargate efímero configura el usuario SQL rds_iam. Solo este
        # job recibe el secreto maestro; la API se actualiza cuando termina.
        bootstrap_task = ecs.FargateTaskDefinition(
            self,
            "BootstrapTask",
            cpu=256,
            memory_limit_mib=512,
            runtime_platform=ecs.RuntimePlatform(
                cpu_architecture=ecs.CpuArchitecture.X86_64,
                operating_system_family=ecs.OperatingSystemFamily.LINUX,
            ),
        )
        bootstrap_task.add_container(
            "bootstrap",
            image=ecs.ContainerImage.from_asset(
                str(ROOT / "backend"), platform=ecr_assets.Platform.LINUX_AMD64
            ),
            command=["python", "bootstrap_iam.py"],
            logging=ecs.LogDrivers.aws_logs(
                stream_prefix="bootstrap",
                log_group=logs.LogGroup(
                    self,
                    "BootstrapLogs",
                    retention=logs.RetentionDays.ONE_WEEK,
                    removal_policy=cdk.RemovalPolicy.DESTROY,
                ),
            ),
            environment={
                "PGHOST": database.db_instance_endpoint_address,
                "PGPORT": database.db_instance_endpoint_port,
                "PGDATABASE": "lottery",
                "PGSSLROOTCERT": "/etc/ssl/certs/rds-global-bundle.pem",
            },
            secrets={
                "PGUSER": ecs.Secret.from_secrets_manager(database.secret, "username"),
                "PGPASSWORD": ecs.Secret.from_secrets_manager(
                    database.secret, "password"
                ),
            },
        )
        bootstrap_handler = lambda_.Function(
            self,
            "BootstrapHandler",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="db_iam_bootstrap.on_event",
            code=lambda_.Code.from_asset(str(ROOT / "infra")),
            timeout=Duration.seconds(30),
            log_group=logs.LogGroup(
                self,
                "BootstrapHandlerLogs",
                retention=logs.RetentionDays.ONE_WEEK,
                removal_policy=cdk.RemovalPolicy.DESTROY,
            ),
        )
        bootstrap_waiter = lambda_.Function(
            self,
            "BootstrapWaiter",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="db_iam_bootstrap.is_complete",
            code=lambda_.Code.from_asset(str(ROOT / "infra")),
            timeout=Duration.seconds(30),
            log_group=logs.LogGroup(
                self,
                "BootstrapWaiterLogs",
                retention=logs.RetentionDays.ONE_WEEK,
                removal_policy=cdk.RemovalPolicy.DESTROY,
            ),
        )
        bootstrap_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ecs:RunTask"], resources=[bootstrap_task.task_definition_arn]
            )
        )
        bootstrap_task.execution_role.grant_pass_role(bootstrap_handler)
        bootstrap_task.task_role.grant_pass_role(bootstrap_handler)
        bootstrap_waiter.add_to_role_policy(
            iam.PolicyStatement(actions=["ecs:DescribeTasks"], resources=["*"])
        )
        provider = cr.Provider(
            self,
            "BootstrapProvider",
            on_event_handler=bootstrap_handler,
            is_complete_handler=bootstrap_waiter,
            query_interval=Duration.seconds(20),
            total_timeout=Duration.minutes(20),
        )
        bootstrap_resource = CustomResource(
            self,
            "DatabaseIamUser",
            service_token=provider.service_token,
            properties={
                "ClusterArn": cluster.cluster_arn,
                "TaskDefinitionArn": bootstrap_task.task_definition_arn,
                "SubnetIds": [
                    subnet.subnet_id for subnet in vpc.select_subnets(
                        subnet_type=ec2.SubnetType.PUBLIC
                    ).subnets
                ],
                "SecurityGroupId": bootstrap_sg.security_group_id,
            },
        )
        bootstrap_resource.node.add_dependency(database)

        frontend_service = ecs.FargateService(
            self,
            "FrontendService",
            cluster=cluster,
            task_definition=frontend_task,
            security_groups=[frontend_sg],
            vpc_subnets=public_subnets,
            assign_public_ip=True,
            desired_count=1,
            circuit_breaker=ecs.DeploymentCircuitBreaker(rollback=True),
            min_healthy_percent=100,
            max_healthy_percent=200,
            health_check_grace_period=Duration.minutes(2),
        )
        backend_service = ecs.FargateService(
            self,
            "BackendService",
            cluster=cluster,
            task_definition=backend_task,
            security_groups=[backend_sg],
            vpc_subnets=public_subnets,
            assign_public_ip=True,
            desired_count=1,
            circuit_breaker=ecs.DeploymentCircuitBreaker(rollback=True),
            min_healthy_percent=100,
            max_healthy_percent=200,
            health_check_grace_period=Duration.minutes(3),
        )
        backend_service.node.add_dependency(bootstrap_resource)

        # Una sola URL pública: la ruta /api/* va directa al backend; el resto
        # lo sirve Nginx. No hace falta descubrir el backend desde el frontend.
        alb = elbv2.ApplicationLoadBalancer(
            self,
            "PublicAlb",
            vpc=vpc,
            internet_facing=True,
            vpc_subnets=public_subnets,
            security_group=alb_sg,
        )
        listener = alb.add_listener("Http", port=80, open=False)
        listener.add_targets(
            "Frontend",
            port=80,
            targets=[
                frontend_service.load_balancer_target(
                    container_name="frontend", container_port=80
                )
            ],
            health_check=elbv2.HealthCheck(path="/"),
        )
        listener.add_targets(
            "Api",
            port=8000,
            priority=10,
            conditions=[elbv2.ListenerCondition.path_patterns(["/api/*", "/health"])],
            targets=[
                backend_service.load_balancer_target(
                    container_name="backend", container_port=8000
                )
            ],
            health_check=elbv2.HealthCheck(path="/health"),
        )

        cdk.CfnOutput(self, "FrontendUrl", value=f"http://{alb.load_balancer_dns_name}")
        cdk.CfnOutput(
            self, "ApiUrl", value=f"http://{alb.load_balancer_dns_name}/api/state"
        )
        cdk.CfnOutput(self, "DatabaseSecretArn", value=database.secret.secret_arn)


if __name__ == "__main__":
    app = cdk.App()
    LotteryStack(app, "LotteryLab")
    app.synth()
