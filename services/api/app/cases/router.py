import hashlib
from pathlib import Path as Ruta
from typing import Annotated, Literal

import urllib3
from fastapi import APIRouter, HTTPException, Path, Request, Response
from fastapi.concurrency import run_in_threadpool
from minio.error import MinioException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ..config import get_settings
from ..db import Conexion
from ..embeddings import comprobar_modelo, embed_fragmentos
from ..privacy.pii import detectar_en_datos
from ..storage import get_client
from ..vision.contract import Modalidad
from ..vision.quality import motivo_de_rechazo
from .compare import texto_clinico
from .images import MAX_BYTES as MAX_BYTES_IMAGEN
from .images import ImagenRechazada, controlar, sumas_admitidas
from .schema import DatosClinicos, Ojo
from .sheet import MAX_BYTES, Hoja, HojaNoLegible, leer_hoja
from .similar import CasoSimilar, buscar_similares

router = APIRouter(prefix="/cases", tags=["cases"])
CASOS = Ruta("/data/synthetic/casos")
EXTENSIONES = {"image/png": ".png", "image/jpeg": ".jpg"}


def _tipo(request: Request) -> str:
    return request.headers.get("content-type", "").split(";")[0].strip().lower()


async def _leer_cuerpo(request: Request, maximo: int, nombre: str) -> bytes:
    contenido = bytearray()
    async for parte in request.stream():
        contenido += parte
        if len(contenido) > maximo:
            raise HTTPException(413, f"{nombre} pesa más de {maximo // 1_000_000} MB")
    return bytes(contenido)


class ConsultaCaso(BaseModel):
    model_config = ConfigDict(extra="forbid")

    synthetic: Literal[True]  # ADR-0002: tampoco se consultan casos reales
    datos: DatosClinicos
    excluir_caso: Annotated[str, StringConstraints(pattern=r"^CASO-SYN-\d{4,}$")] | None = None
    limite: int = Field(3, ge=1, le=10)

    @field_validator("synthetic", mode="before")
    @classmethod
    def booleano_estricto(cls, v):
        if v is not True:
            raise ValueError("solo se admiten casos sinteticos (ADR-0002)")
        return v


class RespuestaCasos(BaseModel):
    casos: list[CasoSimilar]
    casos_consultados: int
    avisos: list[str]


@router.post("/similar")
def similar(consulta: ConsultaCaso, conn: Conexion) -> RespuestaCasos:
    """Casos anteriores parecidos. El orden no expresa probabilidad de enfermedad."""
    if consulta.datos.imagenes:
        raise HTTPException(422, "La búsqueda con imágenes aún no está disponible")
    if hallazgos := detectar_en_datos(consulta.datos.model_dump(mode="json")):
        raise HTTPException(422, f"Posibles datos personales ({'; '.join(hallazgos)})")
    url = get_settings().ollama_url
    try:
        digest = comprobar_modelo(url)
        vector = embed_fragmentos(url, [texto_clinico(consulta.datos)])[0]
    except (OSError, RuntimeError):
        # Solo con edad y medidas el resultado seria enganoso: mejor no responder.
        raise HTTPException(503, "El modelo local no está disponible; comprueba Ollama") from None
    r = buscar_similares(conn, consulta.datos, vector, digest, consulta.limite, consulta.excluir_caso)
    avisos = []
    if not r.casos:
        avisos.append("No hay casos suficientemente similares.")
    if r.sin_vector:
        avisos.append(f"{r.sin_vector} casos no se compararon porque falta su vector.")
    return RespuestaCasos(casos=r.casos, casos_consultados=r.consultados, avisos=avisos)


@router.post("/sheet", openapi_extra={"requestBody": {"required": True, "content": {
    "application/pdf": {"schema": {"type": "string", "format": "binary"}}}}})
async def sheet(request: Request) -> Hoja:
    """Lee una hoja clínica inventada, en PDF con texto, y propone los valores del formulario. No guarda nada."""
    if _tipo(request) != "application/pdf":
        raise HTTPException(415, "Solo se admiten archivos PDF")
    contenido = await _leer_cuerpo(request, MAX_BYTES, "El PDF")
    try:
        return await run_in_threadpool(leer_hoja, contenido)
    except HojaNoLegible as exc:
        raise HTTPException(422, str(exc)) from None


class ImagenAdmitida(BaseModel):
    sha256: str
    ojo: Ojo
    aviso: str


def _comprobar_imagen(contenido: bytes, extension: str, ojo: str) -> ImagenAdmitida:
    # Primero la lista: una foto ajena, que podria ser de un paciente, ni siquiera se abre.
    sha = hashlib.sha256(contenido).hexdigest()
    nombre = sumas_admitidas(CASOS).get(sha)
    if nombre is None:
        raise ImagenRechazada("No es uno de los dibujos sintéticos del proyecto. Las fotos de pacientes no se admiten")
    del_nombre = Ruta(nombre).stem[-2:]
    if del_nombre in ("OD", "OI") and del_nombre != ojo:
        raise ImagenRechazada(f"Ese dibujo es del otro ojo ({del_nombre})")
    controlar(contenido, extension)
    if motivo := motivo_de_rechazo(contenido, Modalidad.FONDO_DE_OJO):
        raise ImagenRechazada(motivo)
    return ImagenAdmitida(sha256=sha, ojo=ojo, aviso="Solo para mirarla: no se usa en los resultados.")


@router.post("/image", openapi_extra={"requestBody": {"required": True, "content": {
    t: {"schema": {"type": "string", "format": "binary"}} for t in EXTENSIONES}}})
async def image(request: Request, ojo: Ojo) -> ImagenAdmitida:
    """Comprueba una imagen de fondo de ojo. Solo admite los dibujos sintéticos del proyecto. No guarda nada."""
    extension = EXTENSIONES.get(_tipo(request))
    if extension is None:
        raise HTTPException(415, "Solo se admiten imágenes PNG o JPEG")
    contenido = await _leer_cuerpo(request, MAX_BYTES_IMAGEN, "La imagen")
    try:
        return await run_in_threadpool(_comprobar_imagen, contenido, extension, ojo)
    except ImagenRechazada as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/{caso_id}/images/{sha256}", response_class=Response)
def imagen(caso_id: Annotated[str, Path(pattern=r"^CASO-SYN-\d{4,}$")],
           sha256: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")], conn: Conexion) -> Response:
    """Original de una imagen de un caso anterior, comprobado contra su SHA-256."""
    fila = conn.execute(
        "SELECT i.object_key, i.media_type FROM clinical.case_images i JOIN clinical.cases c ON c.id = i.case_id "
        "WHERE c.external_id = %s AND i.sha256 = %s AND c.is_synthetic AND c.pii_status = 'clean'",
        (caso_id, sha256)).fetchone()
    if fila is None:
        raise HTTPException(404, "Ese caso no tiene esa imagen")
    s = get_settings()
    try:
        r = get_client(s).get_object(s.minio_bucket_originals, fila[0])
        try:
            contenido = r.read()
        finally:
            r.close()
            r.release_conn()
    except (MinioException, urllib3.exceptions.HTTPError):
        raise HTTPException(503, "No se pudo leer la imagen") from None
    if hashlib.sha256(contenido).hexdigest() != sha256:
        raise HTTPException(500, "La imagen guardada no coincide con el original y no se muestra")
    return Response(contenido, media_type=fila[1],
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-cache"})
