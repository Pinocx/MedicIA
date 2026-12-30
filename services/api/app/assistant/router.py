import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, field_validator

from ..cases.schema import DatosClinicos
from ..config import get_settings
from ..db import Conexion
from ..gateway.providers import ErrorProveedor, crear_proveedor
from ..gateway.service import EnvioBloqueado, RespuestaNoValida
from ..privacy.pii import detectar_en_datos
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
    excluir_caso: Annotated[str, StringConstraints(pattern=r"^CASO-SYN-\d{4,}$")] | None = None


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


@router.post("/differentials")
def differentials(consulta: ConsultaDiferenciales, conn: Conexion) -> Propuesta:
    """Diagnósticos diferenciales preliminares para que el médico los revise. Puede tardar varios minutos."""
    if consulta.datos.imagenes:
        raise HTTPException(422, "El análisis de imágenes aún no está disponible")
    _sin_datos_personales(consulta.datos)
    s = get_settings()
    try:
        return proponer(conn, s.ollama_url, crear_proveedor(s), consulta.datos, s.bibliography_processing,
                        consulta.excluir_caso)
    except EnvioBloqueado as exc:
        raise HTTPException(403, f"La política de datos bloqueó la consulta: {exc}") from None
    except RespuestaNoValida:
        raise HTTPException(502, "El modelo dio una respuesta que no cumple las reglas y se descartó") from None
    except ErrorProveedor as exc:  # su mensaje nunca incluye contenido enviado ni recibido
        raise HTTPException(503, f"El modelo local no pudo responder: {exc}") from None
    except (OSError, RuntimeError):
        raise HTTPException(503, "El modelo local no está disponible; comprueba Ollama") from None


@router.get("/differentials")
def differentials_history(conn: Conexion, limite: Annotated[int, Query(ge=1, le=200)] = 50) -> list[EnHistorial]:
    """Las propuestas guardadas, de la más reciente a la más antigua, con cuántas revisiones tiene cada una."""
    return historial(conn, limite)


@router.get("/differentials/status")
def differentials_status() -> dict[str, bool]:
    """Si la pantalla puede ofrecerlos. Están en borrador: ningún modelo evaluado es confiable."""
    return {"en_pantalla": get_settings().differentials_draft}


@router.get("/differentials/{run_id}")
def saved_differentials(run_id: uuid.UUID, conn: Conexion) -> PropuestaGuardada:
    """Una propuesta guardada, con sus argumentos y sus citas, para poder revisarla después."""
    try:
        return abrir_guardada(conn, run_id)
    except PropuestaNoEncontrada as exc:
        raise HTTPException(404, str(exc)) from None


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
