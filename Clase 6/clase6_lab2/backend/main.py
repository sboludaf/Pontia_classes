import os
import secrets
from contextlib import asynccontextmanager
from decimal import Decimal
from functools import lru_cache

import boto3
import psycopg
from fastapi import FastAPI, HTTPException
from psycopg.rows import dict_row
from pydantic import BaseModel, Field


YEAR = 2026
PRIZES = (
    ("gordo", "El Gordo", 400_000, 1),
    ("segundo", "Segundo premio", 125_000, 1),
    ("tercero", "Tercer premio", 50_000, 1),
    ("cuarto", "Cuarto premio", 20_000, 2),
    ("quinto", "Quinto premio", 6_000, 8),
)


@lru_cache
def rds_client(region):
    return boto3.client("rds", region_name=region)


def connection():
    host = os.environ["PGHOST"]
    port = int(os.getenv("PGPORT", "5432"))
    user = os.environ["PGUSER"]
    auth_mode = os.getenv("PG_AUTH_MODE", "password")
    if auth_mode == "iam":
        region = os.environ["AWS_REGION"]
        # Cada conexión nueva firma un token; no se almacena ninguna contraseña.
        password = rds_client(region).generate_db_auth_token(
            DBHostname=host, Port=port, DBUsername=user, Region=region
        )
    elif auth_mode == "password":
        password = os.environ["PGPASSWORD"]
    else:
        raise ValueError(f"PG_AUTH_MODE no soportado: {auth_mode}")

    return psycopg.connect(
        host=host,
        port=port,
        dbname=os.environ["PGDATABASE"],
        user=user,
        password=password,
        **(
            {
                "sslmode": "verify-full",
                "sslrootcert": os.environ["PGSSLROOTCERT"],
            }
            if auth_mode == "iam"
            else {}
        ),
        row_factory=dict_row,
    )


def generate_draw():
    numbers = iter(f"{n:05d}" for n in secrets.SystemRandom().sample(range(100_000), 13))
    return {code: list(next(numbers) for _ in range(count)) for code, _, _, count in PRIZES}


def calculate_prize(number: str, stake_cents: int, draw: dict | None):
    if draw is None:
        return 0, None
    for code, label, per_decimo_eur, _ in PRIZES:
        if number in draw[code]:
            return stake_cents * per_decimo_eur // 20, label
    if number[-1] == draw["gordo"][0][-1]:
        return stake_cents, "Reintegro"
    return 0, None


def get_state(db):
    tickets = db.execute(
        "SELECT id, number, stake_cents FROM tickets ORDER BY id DESC"
    ).fetchall()
    row = db.execute("SELECT results FROM draws WHERE year = %s", (YEAR,)).fetchone()
    draw = row["results"] if row else None
    decorated = []
    for ticket in tickets:
        prize_cents, prize_name = calculate_prize(
            ticket["number"], ticket["stake_cents"], draw
        )
        decorated.append({**ticket, "prize_cents": prize_cents, "prize_name": prize_name})
    return {
        "year": YEAR,
        "draw": draw,
        "tickets": decorated,
        "total_stake_cents": sum(t["stake_cents"] for t in decorated),
        "total_prize_cents": sum(t["prize_cents"] for t in decorated),
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    with connection() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                number CHAR(5) NOT NULL CHECK (number ~ '^[0-9]{5}$'),
                stake_cents INTEGER NOT NULL CHECK (stake_cents BETWEEN 1 AND 2000)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS draws (
                year INTEGER PRIMARY KEY,
                results JSONB NOT NULL
            )
        """)
    yield


app = FastAPI(title="Mis décimos 2026", lifespan=lifespan)


class TicketIn(BaseModel):
    number: str = Field(pattern=r"^[0-9]{5}$")
    stake_eur: Decimal = Field(gt=0, le=20, decimal_places=2)


class DrawIn(BaseModel):
    replace: bool = False


@app.get("/health")
def health():
    with connection() as db:
        db.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/api/state")
def state():
    with connection() as db:
        return get_state(db)


@app.post("/api/tickets", status_code=201)
def add_ticket(ticket: TicketIn):
    with connection() as db:
        db.execute(
            "INSERT INTO tickets (number, stake_cents) VALUES (%s, %s)",
            (ticket.number, int(ticket.stake_eur * 100)),
        )
        return get_state(db)


@app.delete("/api/tickets/{ticket_id}")
def delete_ticket(ticket_id: int):
    with connection() as db:
        deleted = db.execute(
            "DELETE FROM tickets WHERE id = %s RETURNING id", (ticket_id,)
        ).fetchone()
        if not deleted:
            raise HTTPException(status_code=404, detail="Décimo no encontrado")
        return get_state(db)


@app.post("/api/draw")
def run_draw(request: DrawIn):
    with connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(%s)", (YEAR,))
        exists = db.execute(
            "SELECT 1 FROM draws WHERE year = %s", (YEAR,)
        ).fetchone()
        if not exists or request.replace:
            from psycopg.types.json import Jsonb

            db.execute(
                """INSERT INTO draws (year, results) VALUES (%s, %s)
                   ON CONFLICT (year) DO UPDATE SET results = EXCLUDED.results""",
                (YEAR, Jsonb(generate_draw())),
            )
        return get_state(db)
