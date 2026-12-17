import unittest

import aws_cdk as cdk
from aws_cdk.assertions import Template

from cdk_app import LotteryStack


class LotteryInfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = LotteryStack(cdk.App(), "LotteryLabTest")
        cls.resources = Template.from_stack(stack).to_json()["Resources"]

    @classmethod
    def resources_of_type(cls, resource_type):
        return {
            key: value
            for key, value in cls.resources.items()
            if value["Type"] == resource_type
        }

    def test_rds_is_private_and_uses_only_isolated_subnets(self):
        subnets = self.resources_of_type("AWS::EC2::Subnet")
        isolated = {
            key
            for key, value in subnets.items()
            if not value["Properties"]["MapPublicIpOnLaunch"]
        }
        self.assertEqual(len(isolated), 2)

        subnet_group = next(
            iter(self.resources_of_type("AWS::RDS::DBSubnetGroup").values())
        )
        self.assertEqual(
            {subnet["Ref"] for subnet in subnet_group["Properties"]["SubnetIds"]},
            isolated,
        )
        database = next(iter(self.resources_of_type("AWS::RDS::DBInstance").values()))
        self.assertFalse(database["Properties"]["PubliclyAccessible"])
        self.assertEqual(database["DeletionPolicy"], "Snapshot")

    def test_postgres_accepts_connections_only_from_backend_and_bootstrap(self):
        rules = [
            value["Properties"]
            for value in self.resources_of_type("AWS::EC2::SecurityGroupIngress").values()
            if value["Properties"]["FromPort"] == 5432
        ]
        self.assertEqual(len(rules), 2)
        self.assertEqual(
            {
                next(
                    key
                    for key in ("BackendSecurityGroup", "BootstrapSecurityGroup")
                    if key in str(rule["SourceSecurityGroupId"])
                )
                for rule in rules
            },
            {"BackendSecurityGroup", "BootstrapSecurityGroup"},
        )
        self.assertTrue(all("CidrIp" not in rule for rule in rules))

    def test_api_is_public_via_alb_but_tasks_only_allow_alb(self):
        rule = next(
            iter(
                self.resources_of_type(
                    "AWS::ElasticLoadBalancingV2::ListenerRule"
                ).values()
            )
        )
        self.assertEqual(
            rule["Properties"]["Conditions"][0]["PathPatternConfig"]["Values"],
            ["/api/*", "/health"],
        )

        services = self.resources_of_type("AWS::ECS::Service")
        self.assertEqual(len(services), 2)
        for service in services.values():
            self.assertEqual(
                service["Properties"]["NetworkConfiguration"]["AwsvpcConfiguration"][
                    "AssignPublicIp"
                ],
                "ENABLED",
            )
        rules = self.resources_of_type("AWS::EC2::SecurityGroupIngress").values()
        for port in (80, 8000):
            source = next(
                rule["Properties"]["SourceSecurityGroupId"]
                for rule in rules
                if rule["Properties"]["FromPort"] == port
            )
            self.assertIn("AlbSecurityGroup", str(source))

    def test_backend_uses_task_role_not_a_database_password(self):
        task = next(
            value
            for key, value in self.resources_of_type("AWS::ECS::TaskDefinition").items()
            if "BackendTask" in key
        )
        container = task["Properties"]["ContainerDefinitions"][0]
        environment = {
            item["Name"]: item["Value"] for item in container["Environment"]
        }
        self.assertEqual(environment["PGDATABASE"], "lottery")
        self.assertEqual(environment["PGSSLMODE"], "verify-full")
        self.assertEqual(environment["PG_AUTH_MODE"], "iam")
        self.assertEqual(environment["PGUSER"], "lottery_app")
        self.assertEqual(environment["PGSSLROOTCERT"], "/etc/ssl/certs/rds-global-bundle.pem")
        self.assertIn("PGHOST", environment)
        self.assertIn("PGPORT", environment)
        self.assertNotIn("PGPASSWORD", environment)
        self.assertNotIn("Secrets", container)
        database = next(iter(self.resources_of_type("AWS::RDS::DBInstance").values()))
        self.assertTrue(database["Properties"]["EnableIAMDatabaseAuthentication"])
        policies = self.resources_of_type("AWS::IAM::Policy").values()
        self.assertTrue(
            any(
                "rds-db:connect" in str(policy["Properties"]["PolicyDocument"])
                and "/lottery_app" in str(policy["Properties"]["PolicyDocument"])
                for policy in policies
            )
        )

    def test_bootstrap_task_alone_receives_master_secret_before_api_update(self):
        task = next(
            value
            for key, value in self.resources_of_type("AWS::ECS::TaskDefinition").items()
            if "BootstrapTask" in key
        )
        container = task["Properties"]["ContainerDefinitions"][0]
        self.assertEqual(container["Command"], ["python", "bootstrap_iam.py"])
        self.assertEqual(
            {secret["Name"] for secret in container["Secrets"]},
            {"PGUSER", "PGPASSWORD"},
        )
        bootstrap = next(
            key
            for key in self.resources_of_type("AWS::CloudFormation::CustomResource")
            if "DatabaseIamUser" in key
        )
        backend = next(
            value
            for key, value in self.resources_of_type("AWS::ECS::Service").items()
            if "BackendService" in key
        )
        self.assertIn(bootstrap, backend["DependsOn"])


if __name__ == "__main__":
    unittest.main()
