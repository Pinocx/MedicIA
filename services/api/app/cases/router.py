from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ..config import get_settings
from ..db import Conexion
from ..embeddings import comprobar_modelo, embed_fragmentos
from ..privacy.pii import detectar_en_datos
from .compare import texto_clinico
from .schema import DatosClinicos
from .similar import CasoSimilar, buscar_similares

router = APIRouter(prefix="/cases", tags=["cases"])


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
