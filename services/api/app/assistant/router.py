from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from ..cases.schema import DatosClinicos
from ..config import get_settings
from ..db import Conexion
from ..gateway.providers import crear_proveedor
from ..gateway.service import EnvioBloqueado, RespuestaNoValida
from ..privacy.pii import detectar_en_datos
from .alarms import AVISO, VERSION, Alarma, detectar
from .service import Propuesta, proponer

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ConsultaAlarmas(BaseModel):
    model_config = ConfigDict(extra="forbid")

    synthetic: Literal[True]  # ADR-0002
    datos: DatosClinicos

    @field_validator("synthetic", mode="before")
    @classmethod
    def booleano_estricto(cls, v):
        if v is not True:
            raise ValueError("solo se admiten casos sinteticos (ADR-0002)")
        return v


class ConsultaDiferenciales(ConsultaAlarmas):
    excluir_caso: Annotated[str, StringConstraints(pattern=r"^CASO-SYN-\d{4,}$")] | None = None


class RespuestaAlarmas(BaseModel):
    alarmas: list[Alarma]
    aviso: str = AVISO
    version: str = VERSION


def _sin_datos_personales(datos: DatosClinicos) -> None:
    if hallazgos := detectar_en_datos(datos.model_dump(mode="json")):
        raise HTTPException(422, f"Posibles datos personales ({'; '.join(hallazgos)})")


@router.post("/alarms")
def alarms(consulta: ConsultaAlarmas) -> RespuestaAlarmas:
    """Signos de alarma por reglas fijas, al instante y sin IA. Una lista vacía no descarta una urgencia."""
    if not get_settings().alarms_draft:
        raise HTTPException(403, "Los signos de alarma están en borrador: falta la aprobación de un especialista")
    _sin_datos_personales(consulta.datos)
    return RespuestaAlarmas(alarmas=detectar(consulta.datos))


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
    except (OSError, RuntimeError):
        raise HTTPException(503, "El modelo local no está disponible; comprueba Ollama") from None
