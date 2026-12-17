"""
Lambda Stack - Lambda Functions
Crea las funciones Lambda para upload y query
"""

import aws_cdk as cdk
from aws_cdk import (
    aws_lambda as lambda_,
    aws_s3 as s3,
    aws_dynamodb as dynamodb,
    aws_iam as iam,
    Duration,
)
from constructs import Construct
import os


class LambdaStack(cdk.Stack):
    """Stack para Lambda Functions"""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        lab_name: str,
        documents_bucket: s3.Bucket,
        documents_table: dynamodb.Table,
        queries_table: dynamodb.Table,
        knowledge_base_id: str,
        data_source_id: str,
        knowledge_base_arn: str,
        data_source_arn: str,
        demo_expires_at: int | None = None,
        **kwargs
    ):
        super().__init__(scope, construct_id, **kwargs)

        self.lab_name = lab_name
        demo_env = ({"DEMO_EXPIRES_AT": str(demo_expires_at)}
                    if demo_expires_at is not None else {})

        # ==================== IAM ROLE PARA LAMBDAS ====================
        lambda_role = iam.Role(
            self,
            "LambdaExecutionRole",
            role_name=f"{lab_name}-lambda-role",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSLambdaBasicExecutionRole"
                )
            ],
        )

        # Permisos S3
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["s3:GetObject", "s3:PutObject", "s3:ListBucket"],
                resources=[
                    documents_bucket.bucket_arn,
                    documents_bucket.arn_for_objects("*"),
                ],
            )
        )

        # Permisos DynamoDB
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "dynamodb:PutItem",
                    "dynamodb:GetItem",
                    "dynamodb:Query",
                    "dynamodb:Scan",
                ],
                resources=[
                    documents_table.table_arn,
                    queries_table.table_arn,
                ],
            )
        )

        lambda_role.add_to_policy(iam.PolicyStatement(actions=["dynamodb:UpdateItem"], resources=[documents_table.table_arn]))

        # Retrieve admite el ARN de la base; RetrieveAndGenerate no admite
        # permisos IAM a nivel de recurso. La Lambda fija la KB por entorno.
        lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["bedrock:Retrieve"], resources=[knowledge_base_arn],
        ))
        lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["bedrock:RetrieveAndGenerate"], resources=["*"],
            conditions={"StringEquals": {"aws:RequestedRegion": self.region}},
        ))
        generation_profile = f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/eu.amazon.nova-2-lite-v1:0"
        generation_models = [
            f"arn:aws:bedrock:{region}::foundation-model/amazon.nova-2-lite-v1:0"
            for region in ("eu-north-1", "eu-west-3", "eu-south-1", "eu-south-2", "eu-west-1", "eu-central-1")
        ]
        lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["bedrock:GetInferenceProfile"], resources=[generation_profile],
        ))
        lambda_role.add_to_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel"], resources=[generation_profile, *generation_models],
        ))

        # Permisos Bedrock Agent: iniciar sincronizacion del data source
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "bedrock:StartIngestionJob",
                    "bedrock:ListIngestionJobs",
                    "bedrock:GetIngestionJob",
                ],
                resources=[data_source_arn, knowledge_base_arn],
            )
        )

        # ==================== LAMBDA: UPLOAD HANDLER ====================
        self.upload_function = lambda_.Function(
            self,
            "UploadFunction",
            function_name=f"{lab_name}-upload",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="index.lambda_handler",
            role=lambda_role,
            timeout=Duration.seconds(60),
            memory_size=512,
            environment={
                **demo_env,
                "DOCUMENTS_BUCKET": documents_bucket.bucket_name,
                "DOCUMENTS_TABLE": documents_table.table_name,
                "KNOWLEDGE_BASE_ID": knowledge_base_id,
                "DATA_SOURCE_ID": data_source_id,
            },
            code=lambda_.Code.from_asset(
                os.path.join(os.path.dirname(__file__), "../lambdas"),
                exclude=["*.pyc", "__pycache__"],
            ),
        )

        # ==================== LAMBDA: QUERY HANDLER ====================
        self.query_function = lambda_.Function(
            self,
            "QueryFunction",
            function_name=f"{lab_name}-query",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="index.lambda_handler",
            role=lambda_role,
            timeout=Duration.seconds(60),
            memory_size=512,
            environment={
                **demo_env,
                "DOCUMENTS_TABLE": documents_table.table_name,
                "QUERIES_TABLE": queries_table.table_name,
                "BEDROCK_GENERATION_PROFILE_ARN": generation_profile,
                "KNOWLEDGE_BASE_ID": knowledge_base_id,
            },
            code=lambda_.Code.from_asset(
                os.path.join(os.path.dirname(__file__), "../lambdas"),
                exclude=["*.pyc", "__pycache__"],
            ),
        )
        
        # ==================== OUTPUTS ====================
        cdk.CfnOutput(
            self,
            "UploadFunctionArn",
            value=self.upload_function.function_arn,
            export_name=f"{lab_name}-upload-function-arn",
        )
        
        cdk.CfnOutput(
            self,
            "QueryFunctionArn",
            value=self.query_function.function_arn,
            export_name=f"{lab_name}-query-function-arn",
        )
