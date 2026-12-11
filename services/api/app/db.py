import psycopg

from .config import Settings


def check_db(s: Settings) -> dict:
    """Conecta a Postgres y verifica que pgvector este instalado."""
    with psycopg.connect(
        host=s.postgres_host,
        port=s.postgres_port,
        dbname=s.postgres_db,
        user=s.postgres_user,
        password=s.postgres_password,
        connect_timeout=3,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            row = cur.fetchone()
    return {"pgvector": row[0] if row else None}