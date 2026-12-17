import os
import unittest
from unittest.mock import patch

import main


class DatabaseAuthTests(unittest.TestCase):
    def test_iam_generates_fresh_token_using_task_role(self):
        environment = {
            "PGHOST": "db.example.eu-west-1.rds.amazonaws.com",
            "PGPORT": "5432",
            "PGDATABASE": "lottery",
            "PGUSER": "lottery_app",
            "PG_AUTH_MODE": "iam",
            "PGSSLROOTCERT": "/etc/ssl/certs/rds-global-bundle.pem",
            "AWS_REGION": "eu-west-1",
        }
        with (
            patch.dict(os.environ, environment, clear=True),
            patch("main.rds_client") as client,
            patch("main.psycopg.connect") as connect,
        ):
            client.return_value.generate_db_auth_token.return_value = "temporary-token"
            main.connection()
            main.connection()

        self.assertEqual(client.return_value.generate_db_auth_token.call_count, 2)
        self.assertEqual(
            client.return_value.generate_db_auth_token.call_args.kwargs["DBUsername"],
            "lottery_app",
        )
        self.assertEqual(connect.call_args.kwargs["password"], "temporary-token")
        self.assertEqual(connect.call_args.kwargs["sslmode"], "verify-full")
        self.assertNotIn("PGPASSWORD", environment)

    def test_local_compose_keeps_password_mode(self):
        with (
            patch.dict(
                os.environ,
                {
                    "PGHOST": "db",
                    "PGDATABASE": "lottery",
                    "PGUSER": "lottery",
                    "PGPASSWORD": "local-only",
                },
                clear=True,
            ),
            patch("main.psycopg.connect") as connect,
        ):
            main.connection()
        self.assertEqual(connect.call_args.kwargs["password"], "local-only")
        self.assertNotIn("sslrootcert", connect.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
