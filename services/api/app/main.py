from fastapi import FastAPI

from .assistant.router import router as assistant_router
from .cases.router import router as cases_router
from .config import get_settings
from .health import router as health_router
from .search.router import router as search_router
from .web.router import router as web_router

settings = get_settings()  # falla al arrancar si DATA_MODE != synthetic

app = FastAPI(
    title="Medic IA API",
    version="0.0.1",
    description="Apoyo al diagnostico oftalmologico. Solo datos sinteticos (Fase 0).",
)

app.include_router(health_router)
app.include_router(search_router)
app.include_router(cases_router)
app.include_router(assistant_router)
app.include_router(web_router)


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"service": settings.app_name, "env": settings.app_env, "docs": "/docs", "ui": "/ui"}