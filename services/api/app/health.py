from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .config import get_settings
from .db import check_db
from .storage import check_storage

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict:
    """Liveness: el proceso responde. No toca dependencias."""
    return {"status": "ok"}


@router.get("/ready")
def ready() -> JSONResponse:
    """Readiness: Postgres+pgvector y MinIO (con buckets) disponibles."""
    s = get_settings()
    components: dict = {}
    ok = True

    try:
        info = check_db(s)
        components["postgres"] = {"status": "ok", **info}
        if info["pgvector"] is None:
            components["postgres"]["status"] = "degraded"
            ok = False
    except Exception as exc:  # noqa: BLE001
        components["postgres"] = {"status": "error", "detail": type(exc).__name__}
        ok = False

    try:
        buckets = check_storage(s)
        components["minio"] = {"status": "ok", "buckets": buckets}
        if not all(buckets.values()):
            components["minio"]["status"] = "degraded"
            ok = False
    except Exception as exc:  # noqa: BLE001
        components["minio"] = {"status": "error", "detail": type(exc).__name__}
        ok = False

    body = {
        "status": "ok" if ok else "unavailable",
        "clinical_data_mode": s.clinical_data_mode,
        "bibliography_processing": s.bibliography_processing,
        "components": components,
    }
    return JSONResponse(body, status_code=200 if ok else 503)