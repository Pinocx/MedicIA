from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from ..cases.schema import DatosClinicos
from ..config import get_settings
from ..db import Conexion
from ..gateway.providers import crear_proveedor
from ..gateway.service import EnvioBloqueado, RespuestaNoValida
from ..privacy.pii import detectar_en_datos
from .service import Propuesta, proponer

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ConsultaDiferenciales(BaseModel):
    model_config = ConfigDict(extra="forbid")

    synthetic: Literal[True]  # ADR-0002
    datos: DatosClinicos
    excluir_caso: Annotated[str, StringConstraints(pattern=r"^CASO-SYN-\d{4,}$")] | None = None

    @field_validator("synthetic", mode="before")
    @classmethod
    def booleano_estricto(cls, v):
        if v is not True:
            raise ValueError("solo se admiten casos sinteticos (ADR-0002)")
        return v


@router.post("/differentials")
def differentials(consulta: ConsultaDiferenciales, conn: Conexion) -> Propuesta:
    """Diagnósticos diferenciales preliminares para que el médico los revise. Puede tardar varios minutos."""
    if consulta.datos.imagenes:
        raise HTTPException(422, "El análisis de imágenes aún no está disponible")
    if hallazgos := detectar_en_datos(consulta.datos.model_dump(mode="json")):
        raise HTTPException(422, f"Posibles datos personales ({'; '.join(hallazgos)})")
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
