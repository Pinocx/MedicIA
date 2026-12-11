import os

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_live():
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_sin_dependencias_devuelve_503():
    r = client.get("/health/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["clinical_data_mode"] == "synthetic"
    assert body["bibliography_processing"] == "local"