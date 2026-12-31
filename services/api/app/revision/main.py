"""Aplicacion web de la revision en linea (ADR-0011). Arranque: uvicorn --factory app.revision.main:crear_app"""
import os
from pathlib import Path
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..privacy.pii import detectar
from .almacen import DURACION_SESION, Almacen
from .contenido import leer

ESTATICOS = Path(__file__).parent / "static"
MAX_CUERPO = 10_000  # bytes
CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow",
    "Strict-Transport-Security": "max-age=31536000",  # el navegador lo ignora sin https
}


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clave: str = Field(min_length=1, max_length=100)


class Respuesta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item: str = Field(max_length=100)
    valor: str | None = Field(max_length=20)
    comentario: str = Field(max_length=1000)


def crear_app() -> FastAPI:
    contenido = leer(Path(os.environ.get("REVISION_CONTENIDO", "/contenido/contenido.json")))
    almacen = Almacen(Path(os.environ.get("REVISION_DATOS", "/datos")) / "revision.sqlite3")
    app = FastAPI(title="Medic IA: revision", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def limites(request: Request, call_next):
        largo = request.headers.get("content-length", "")
        if request.method == "POST" and not (largo.isdecimal() and int(largo) <= MAX_CUERPO):
            respuesta: Response = JSONResponse({"detail": "Envío demasiado grande"}, 413)
        else:
            respuesta = await call_next(request)
        respuesta.headers.update(CABECERAS)
        return respuesta

    def revisor(sesion: Annotated[str | None, Cookie()] = None) -> tuple[int, str]:
        if (r := almacen.quien(sesion)) is None:
            raise HTTPException(401, "Hace falta la clave de acceso")
        return r

    Revisor = Annotated[tuple[int, str], Depends(revisor)]

    @app.get("/")
    def pagina() -> FileResponse:
        return FileResponse(ESTATICOS / "index.html")

    @app.get("/app.js")
    def codigo() -> FileResponse:
        return FileResponse(ESTATICOS / "app.js", media_type="text/javascript")

    @app.get("/estilo.css")
    def estilo() -> FileResponse:
        return FileResponse(ESTATICOS / "estilo.css")

    @app.get("/salud")
    def salud() -> dict:
        return {"ok": True}

    @app.post("/api/entrar", status_code=204)
    def entrar(entrada: Entrada, response: Response) -> None:
        if (sesion := almacen.entrar(entrada.clave)) is None:
            raise HTTPException(401, "La clave no es correcta o ya no está vigente")
        # Secure siempre: sin https la sesion no funciona, salvo en localhost.
        response.set_cookie("sesion", sesion, max_age=DURACION_SESION, httponly=True, secure=True, samesite="strict")

    @app.post("/api/salir", status_code=204)
    def salir(response: Response, sesion: Annotated[str | None, Cookie()] = None) -> None:
        if sesion:
            almacen.salir(sesion)
        response.delete_cookie("sesion", httponly=True, secure=True, samesite="strict")

    @app.get("/api/contenido")
    def ver(quien: Revisor) -> dict:
        return {"revisor": quien[1], "contenido": contenido.datos, "respuestas": almacen.vigentes(quien[0], contenido.sha)}

    @app.post("/api/respuestas", status_code=204)
    def responder(r: Respuesta, quien: Revisor) -> None:
        if not contenido.admite(r.item, r.valor):
            raise HTTPException(422, "Esa pregunta o esa opción no existe")
        if tipos := detectar(r.comentario):
            raise HTTPException(422, f"El comentario no se guardó: puede tener datos personales ({', '.join(tipos)}). Quítelos, por favor.")
        almacen.responder(quien[0], contenido.sha, r.item, r.valor, r.comentario.strip())

    return app
