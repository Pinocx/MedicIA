"""Aplicacion web de la revision en linea (ADR-0011). Arranque: uvicorn --factory app.revision.main:crear_app"""
import os
from pathlib import Path
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..privacy.pii import detectar
from .almacen import DURACION_SESION, Almacen
from .contenido import admite, leer

ESTATICOS = Path(__file__).parent / "static"
MAX_CUERPO = 10_000  # bytes
MAX_HOJA = 2_000_000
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
        maximo = MAX_HOJA if request.url.path == "/api/hojas" else MAX_CUERPO
        if request.method == "POST" and not (largo.isdecimal() and int(largo) <= maximo):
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

    @app.get("/hoja-de-ejemplo.pdf")
    def ejemplo(quien: Revisor) -> FileResponse:
        return FileResponse(ESTATICOS / "hoja-de-ejemplo.pdf", filename="hoja-de-ejemplo.pdf")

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
        origen = contenido.sha
        if not contenido.admite(r.item, r.valor):
            # Las respuestas sobre una hoja van con su id: no dependen del contenido general.
            origen = next((h["id"] for h in almacen.hojas(quien[0]) if h["bloque"]
                           and admite({i["id"]: i for i in h["bloque"]["items"]}, r.item, r.valor)), None)
        if origen is None:
            raise HTTPException(422, "Esa pregunta o esa opción no existe")
        if tipos := detectar(r.comentario):
            raise HTTPException(422, f"El comentario no se guardó: puede tener datos personales ({', '.join(tipos)}). Quítelos, por favor.")
        almacen.responder(quien[0], origen, r.item, r.valor, r.comentario.strip())

    @app.get("/api/hojas")
    def hojas(quien: Revisor) -> list[dict]:
        return [h | {"respuestas": almacen.vigentes(quien[0], h["id"]) if h["bloque"] else {}} for h in almacen.hojas(quien[0])]

    @app.post("/api/hojas", status_code=201)
    async def cargar(request: Request, quien: Revisor, inventado: bool = False) -> dict:
        """Solo la guarda en la cola: aqui no se abre ningun PDF."""
        if not inventado:
            raise HTTPException(422, "Confirme que la hoja es de un caso inventado")
        pdf = await request.body()
        if request.headers.get("content-type") != "application/pdf" or not pdf.startswith(b"%PDF-"):
            raise HTTPException(415, "Solo se admiten archivos PDF")
        try:
            return {"id": await run_in_threadpool(almacen.cargar_hoja, quien[0], pdf)}
        except ValueError as exc:
            raise HTTPException(429, str(exc)) from None

    return app
