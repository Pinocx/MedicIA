"""Aplica las migraciones SQL pendientes, en orden y una sola vez.

Uso (el servicio 'migrate' de Compose lo ejecuta en cada arranque):
    python -m app.migrate
"""
import hashlib
from pathlib import Path

import psycopg

from .config import get_settings
from .db import get_conn

MIGRATIONS_DIR = Path(__file__).with_name("migrations")
LOCK_ID = 7203001  # evita dos migraciones simultaneas


def _read(path: Path) -> tuple[str, str]:
    # Los saltos CRLF de Windows no deben cambiar la suma de control.
    sql = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return sql, hashlib.sha256(sql.encode("utf-8")).hexdigest()


def apply_migrations(conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Devuelve los nombres aplicados. Cada archivo va en su propia transaccion."""
    applied: list[str] = []
    conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
    conn.commit()
    try:
        with conn.transaction():
            conn.execute(
                "CREATE TABLE IF NOT EXISTS public.schema_migrations ("
                "version text PRIMARY KEY, sha256 text NOT NULL, "
                "applied_at timestamptz NOT NULL DEFAULT now())"
            )
        done = dict(conn.execute("SELECT version, sha256 FROM public.schema_migrations").fetchall())
        conn.commit()
        for path in sorted(directory.glob("*.sql")):
            sql, digest = _read(path)
            if path.stem in done:
                if done[path.stem] != digest:
                    raise RuntimeError(
                        f"La migracion {path.name} ya se aplico y fue modificada. "
                        "Crea una migracion nueva en su lugar."
                    )
                continue
            with conn.transaction():
                conn.execute(sql)
                conn.execute(
                    "INSERT INTO public.schema_migrations (version, sha256) VALUES (%s, %s)",
                    (path.stem, digest),
                )
            applied.append(path.stem)
    finally:
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
        conn.commit()
    return applied


def main() -> None:
    with get_conn(get_settings()) as conn:
        applied = apply_migrations(conn)
    print("Migraciones aplicadas: " + (", ".join(applied) if applied else "ninguna pendiente"))


if __name__ == "__main__":
    main()
