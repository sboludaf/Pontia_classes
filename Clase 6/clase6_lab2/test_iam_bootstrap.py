import unittest
from unittest.mock import patch

from infra import db_iam_bootstrap


class BootstrapProviderTests(unittest.TestCase):
    def test_create_starts_one_public_fargate_task(self):
        event = {
            "RequestType": "Create",
            "ResourceProperties": {
                "ClusterArn": "cluster",
                "TaskDefinitionArn": "task-definition",
                "SubnetIds": ["public-a", "public-b"],
                "SecurityGroupId": "bootstrap-sg",
            },
        }
        with patch("infra.db_iam_bootstrap.ecs_client") as client:
            client.return_value.run_task.return_value = {
                "tasks": [{"taskArn": "bootstrap-task"}],
                "failures": [],
            }
            result = db_iam_bootstrap.on_event(event, None)
            configuration = client.return_value.run_task.call_args.kwargs[
                "networkConfiguration"
            ]["awsvpcConfiguration"]
        self.assertEqual(result["Data"]["TaskArn"], "bootstrap-task")
        self.assertEqual(configuration["assignPublicIp"], "ENABLED")
        self.assertEqual(configuration["securityGroups"], ["bootstrap-sg"])

    def test_waiter_does_not_approve_failed_sql_migration(self):
        event = {
            "RequestType": "Create",
            "Data": {"ClusterArn": "cluster", "TaskArn": "bootstrap-task"},
        }
        with patch("infra.db_iam_bootstrap.ecs_client") as client:
            client.return_value.describe_tasks.return_value = {
                "tasks": [
                    {
                        "lastStatus": "STOPPED",
                        "stoppedReason": "Essential container in task exited",
                        "containers": [{"exitCode": 1}],
                    }
                ],
                "failures": [],
            }
            with self.assertRaisesRegex(RuntimeError, "bootstrap SQL"):
                db_iam_bootstrap.is_complete(event, None)


if __name__ == "__main__":
    unittest.main()
