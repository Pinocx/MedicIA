import uuid
from decimal import Decimal
from typing import Annotated, Literal

import urllib3
from fastapi import APIRouter, HTTPException, Query, Response
from minio.error import MinioException
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, field_validator

from ..cases.images import CASOS, ImagenControlada, ImagenRechazada, leer_dibujo
from ..cases.load import crear_subida
from ..cases.router import servir_original
from ..cases.schema import DatosClinicos, Ojo
from ..config import get_settings
from ..db import Conexion
from ..gateway.budget import gasto_del_mes
from ..gateway.external import EXTERNOS
from ..gateway.providers import ErrorProveedor, crear_proveedor
from ..gateway.service import EnvioBloqueado, RespuestaNoValida, TopeDeGasto
from ..privacy.pii import detectar_en_datos
from ..storage import get_client
from .alarms import AVISO, PREGUNTAS, VERSION, Alarma, con_respuestas, detectar
from .reviews import (EnHistorial, PropuestaGuardada, PropuestaNoEncontrada, PropuestaRevisada, Revision,
                      RevisionNoValida, abrir_guardada, historial, revisar, ver)
from .service import Propuesta, proponer

router = APIRouter(prefix="/assistant", tags=["assistant"])


class _Consulta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    synthetic: Literal[True]  # ADR-0002
    datos: DatosClinicos

    @field_validator("synthetic", mode="before")
    @classmethod
    def booleano_estricto(cls, v):
        if v is not True:
            raise ValueError("solo se admiten casos sinteticos (ADR-0002)")
        return v


class Pregunta(BaseModel):
    id: str
    pregunta: str


class ConsultaAlarmas(_Consulta):
    respuestas: dict[str, StrictBool] = {}  # lo que falta queda sin responder; nunca equivale a "no"

    @field_validator("respuestas")
    @classmethod
    def preguntas_conocidas(cls, v):
        if not set(v) <= set(PREGUNTAS):
            raise ValueError("hay una respuesta a una pregunta que no existe")
        return v


class ConsultaDiferenciales(_Consulta):
    # SHA-256 del dibujo de cada ojo, ya comprobado con /cases/image. Se guarda con el caso; la IA no lo recibe.
    imagenes: dict[Ojo, Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]] = {}
    excluir_caso: Annotated[str, StringConstraints(pattern=r"^CASO-SYN-\d{4,}$")] | None = None


class EstadoDiferenciales(BaseModel):
    en_pantalla: bool
    modelo: str
    externo: str | None  # proveedor al que saldria el caso; None si el modelo esta en este equipo


class Gasto(BaseModel):
    mes_usd: Decimal
    limite_usd: Decimal


class RespuestaAlarmas(BaseModel):
    alarmas: list[Alarma]
    sin_responder: list[str]
    aviso: str = AVISO
    version: str = VERSION


def _sin_datos_personales(datos: BaseModel) -> None:
    if hallazgos := detectar_en_datos(datos.model_dump(mode="json")):
        raise HTTPException(422, f"Posibles datos personales ({'; '.join(hallazgos)})")


def _comprobar_alarmas() -> None:
    if not get_settings().alarms_draft:
        raise HTTPException(403, "Los signos de alarma están en borrador: falta la aprobación de un especialista")


@router.get("/alarms/questions")
def alarm_questions() -> list[Pregunta]:
    """Preguntas de sí o no que responde el médico."""
    _comprobar_alarmas()
    return [Pregunta(id=p["id"], pregunta=p["pregunta"]) for p in PREGUNTAS.values()]


@router.post("/alarms")
def alarms(consulta: ConsultaAlarmas) -> RespuestaAlarmas:
    """Signos de alarma por reglas fijas, al instante y sin IA. Una lista vacía no descarta una urgencia."""
    _comprobar_alarmas()
    _sin_datos_personales(consulta.datos)
    return RespuestaAlarmas(
        alarmas=con_respuestas(detectar(consulta.datos), consulta.respuestas),
        sin_responder=[p["pregunta"] for id, p in PREGUNTAS.items() if id not in consulta.respuestas])


def _guardar_imagenes(consulta: ConsultaDiferenciales) -> list[ImagenControlada]:
    """Antes de llamar al modelo: un fallo despues haria perder una propuesta de varios minutos."""
    if not consulta.imagenes:
        return []
    s = get_settings()
    try:
        imagenes = [leer_dibujo(CASOS, sha, ojo) for ojo, sha in consulta.imagenes.items()]
        subir = crear_subida(get_client(s), s.minio_bucket_originals)
        for i in imagenes:
            subir(i)
    except ImagenRechazada as exc:
        raise HTTPException(422, str(exc)) from None
    except (MinioException, urllib3.exceptions.HTTPError, RuntimeError):
        raise HTTPException(503, "No se pudo guardar la imagen") from None
    return imagenes


@router.post("/differentials")
def differentials(consulta: ConsultaDiferenciales, conn: Conexion) -> Propuesta:
    """Diagnósticos diferenciales preliminares para que el médico los revise. Puede tardar varios minutos."""
    if consulta.datos.imagenes:
        raise HTTPException(422, "El análisis de imágenes aún no está disponible")
    _sin_datos_personales(consulta.datos)
    imagenes = _guardar_imagenes(consulta)
    s = get_settings()
    try:
        return proponer(conn, s.ollama_url, crear_proveedor(s), consulta.datos, s.bibliography_processing,
                        consulta.excluir_caso, imagenes)
    except TopeDeGasto as exc:
        raise HTTPException(403, f"No se envió: {exc}") from None
    except EnvioBloqueado as exc:
        raise HTTPException(403, f"La política de datos bloqueó la consulta: {exc}") from None
    except RespuestaNoValida:
        raise HTTPException(502, "El modelo dio una respuesta que no cumple las reglas y se descartó") from None
    except ErrorProveedor as exc:  # su mensaje nunca incluye contenido enviado ni recibido
        raise HTTPException(503, f"El modelo no pudo responder: {exc}") from None
    except (OSError, RuntimeError):
        raise HTTPException(503, "El modelo local no está disponible; comprueba Ollama") from None


@router.get("/differentials")
def differentials_history(conn: Conexion, limite: Annotated[int, Query(ge=1, le=200)] = 50) -> list[EnHistorial]:
    """Las propuestas guardadas, de la más reciente a la más antigua, con cuántas revisiones tiene cada una."""
    return historial(conn, limite)


@router.get("/differentials/status")
def differentials_status() -> EstadoDiferenciales:
    """Si la pantalla puede ofrecerlos. Están en borrador: ningún modelo evaluado es confiable."""
    s = get_settings()
    return EstadoDiferenciales(en_pantalla=s.differentials_draft, modelo=s.ai_model,
                               externo=s.ai_provider if s.ai_provider in EXTERNOS else None)


@router.get("/spending")
def spending(conn: Conexion) -> Gasto:
    """Gasto del mes en proveedores externos, según el cálculo propio, y su tope."""
    return Gasto(mes_usd=gasto_del_mes(conn), limite_usd=get_settings().ai_monthly_limit_usd)


@router.get("/differentials/{run_id}")
def saved_differentials(run_id: uuid.UUID, conn: Conexion) -> PropuestaGuardada:
    """Una propuesta guardada, con sus argumentos y sus citas, para poder revisarla después."""
    try:
        return abrir_guardada(conn, run_id)
    except PropuestaNoEncontrada as exc:
        raise HTTPException(404, str(exc)) from None


@router.get("/differentials/{run_id}/images/{ojo}", response_class=Response)
def consultation_image(run_id: uuid.UUID, ojo: Ojo, conn: Conexion) -> Response:
    """Imagen que acompañaba al caso guardado, comprobada contra su SHA-256."""
    fila = conn.execute(
        "SELECT i.object_key, i.sha256, i.media_type FROM clinical.consultation_images i "
        "JOIN clinical.consultations c ON c.id = i.consultation_id "
        "WHERE c.run_id = %s AND i.eye = %s AND i.modality = 'fondo_de_ojo'", (run_id, ojo)).fetchone()
    if fila is None:
        raise HTTPException(404, "Ese caso no tiene una imagen de ese ojo")
    return servir_original(*fila)


@router.post("/differentials/{run_id}/reviews", status_code=201)
def review(run_id: uuid.UUID, revision: Revision, conn: Conexion) -> PropuestaRevisada:
    """Guarda la decisión del médico sobre cada hipótesis, sin cambiar la propuesta. Para corregirse, se envía otra."""
    _sin_datos_personales(revision)
    try:
        revisar(conn, run_id, revision)
        return ver(conn, run_id)
    except PropuestaNoEncontrada as exc:
        raise HTTPException(404, str(exc)) from None
    except RevisionNoValida as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/differentials/{run_id}/reviews")
def reviews(run_id: uuid.UUID, conn: Conexion) -> PropuestaRevisada:
    """La propuesta original y todas sus revisiones, en orden. La última es la vigente."""
    try:
        return ver(conn, run_id)
    except PropuestaNoEncontrada as exc:
        raise HTTPException(404, str(exc)) from None
