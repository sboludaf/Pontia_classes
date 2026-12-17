import os

import psycopg
from psycopg import sql


APP_USER = "lottery_app"


def bootstrap():
    with psycopg.connect(
        host=os.environ["PGHOST"],
        port=int(os.getenv("PGPORT", "5432")),
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
        sslmode="verify-full",
        sslrootcert=os.environ["PGSSLROOTCERT"],
    ) as db:
        # El secreto maestro solo llega a esta tarea efímera de aprovisionamiento.
        if db.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_USER,)
        ).fetchone() is None:
            db.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(APP_USER)))
        db.execute(sql.SQL("GRANT rds_iam TO {}").format(sql.Identifier(APP_USER)))
        db.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(os.environ["PGDATABASE"]), sql.Identifier(APP_USER)
            )
        )
        db.execute(
            sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(
                sql.Identifier(APP_USER)
            )
        )
        db.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}"
            ).format(sql.Identifier(APP_USER))
        )
        db.execute(
            sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(
                sql.Identifier(APP_USER)
            )
        )
        db.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
            ).format(sql.Identifier(os.environ["PGUSER"]), sql.Identifier(APP_USER))
        )


if __name__ == "__main__":
    bootstrap()
