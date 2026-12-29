import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql


@pytest.fixture(scope="session")
def synthetic_dir() -> Path:
    default = Path(__file__).resolve().parents[2].parent / "data" / "synthetic"
    return Path(os.environ.get("TEST_DATA_DIR", default))


@pytest.fixture
def empty_db():
    """Base temporal y vacia. Se omite si no se indico un Postgres de pruebas."""
    host = os.environ.get("TEST_POSTGRES_HOST")
    if not host:
        pytest.skip("sin TEST_POSTGRES_HOST")
    params = {
        "host": host,
        "port": os.environ.get("TEST_POSTGRES_PORT", "5432"),
        "user": os.environ["TEST_POSTGRES_USER"],
        "password": os.environ["TEST_POSTGRES_PASSWORD"],
    }
    name = f"medic_ia_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(**params, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with psycopg.connect(**params, dbname=name) as conn:
                yield conn
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
