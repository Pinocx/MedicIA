from collections.abc import Iterator
from typing import Annotated

import psycopg
from fastapi import Depends

from .config import Settings, get_settings


def get_conn(s: Settings, timeout: int = 5) -> psycopg.Connection:
    return psycopg.connect(
        host=s.postgres_host,
        port=s.postgres_port,
        dbname=s.postgres_db,
        user=s.postgres_user,
        password=s.postgres_password,
        connect_timeout=timeout,
    )


def conexion() -> Iterator[psycopg.Connection]:
    """Dependencia de FastAPI: una conexion por peticion."""
    with get_conn(get_settings()) as conn:
        yield conn


Conexion = Annotated[psycopg.Connection, Depends(conexion)]


def check_db(s: Settings) -> dict:
    """Conecta a Postgres y verifica que pgvector este instalado."""
    with get_conn(s, timeout=3) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            row = cur.fetchone()
    return {"pgvector": row[0] if row else None}