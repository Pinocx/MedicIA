import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from ..config import get_settings
from ..db import Conexion
from .bibliography import abrir, buscar

router = APIRouter(prefix="/bibliography", tags=["bibliography"])


class Consulta(BaseModel):
    pregunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]
    limite: int = Field(5, ge=1, le=20)


class Fragmento(BaseModel):
    chunk_id: uuid.UUID
    documento: str
    archivo: str
    tipo: str = Field(description="'case_report' es un caso suelto publicado; el resto, libros, guias y similares")
    seccion: list[str]
    pagina_inicio: int = Field(description="Posición en el PDF, no el número impreso")
    pagina_fin: int
    texto: str


class Encontrado(Fragmento):
    encontrado_por: list[str]


class Respuesta(BaseModel):
    resultados: list[Encontrado]
    aviso: str | None = None


# POST y no GET: la pregunta puede llevar datos del caso y una URL queda en los registros.
@router.post("/search")
def search(consulta: Consulta, conn: Conexion) -> Respuesta:
    """Fragmentos relevantes: primero libros y guias, despues reportes de casos, cada grupo en orden. El orden no expresa probabilidad de enfermedad."""
    resultados, aviso = buscar(conn, get_settings().ollama_url, consulta.pregunta, consulta.limite)
    return Respuesta(resultados=[Encontrado(**vars(r)) for r in resultados], aviso=aviso)


@router.get("/chunks/{chunk_id}")
def chunk(chunk_id: uuid.UUID, conn: Conexion) -> Fragmento:
    """Abre una cita. 404 si no corresponde a un fragmento indexado."""
    datos = abrir(conn, [chunk_id]).get(chunk_id)
    if datos is None:
        raise HTTPException(404, "La cita no corresponde a un fragmento indexado")
    return Fragmento(chunk_id=chunk_id, **datos)
