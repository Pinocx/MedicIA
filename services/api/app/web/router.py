"""Interfaz del medico (MIA-17, ADR-0010): archivos fijos, sin recursos de internet."""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

CARPETA = Path(__file__).parent / "static"
CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}

router = APIRouter(prefix="/ui", include_in_schema=False)


@router.get("")
def pagina() -> FileResponse:
    return FileResponse(CARPETA / "index.html", headers=CABECERAS)


@router.get("/revision")
def revision() -> FileResponse:
    return FileResponse(CARPETA / "revision.html", headers=CABECERAS)


@router.get("/revision.js")
def codigo_revision() -> FileResponse:
    return FileResponse(CARPETA / "revision.js", media_type="text/javascript", headers=CABECERAS)


@router.get("/app.js")
def codigo() -> FileResponse:
    return FileResponse(CARPETA / "app.js", media_type="text/javascript", headers=CABECERAS)


@router.get("/estilo.css")
def estilo() -> FileResponse:
    return FileResponse(CARPETA / "estilo.css", headers=CABECERAS)
