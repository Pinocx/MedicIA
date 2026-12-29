import uuid
from collections.abc import Iterator
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from ..config import get_settings
from ..db import get_conn
from .bibliography import abrir, buscar

router = APIRouter(prefix="/bibliography", tags=["bibliography"])


def conexion() -> Iterator[psycopg.Connection]:
    with get_conn(get_settings()) as conn:
        yield conn


Conexion = Annotated[psycopg.Connection, Depends(conexion)]


class Consulta(BaseModel):
    pregunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]
    limite: int = Field(5, ge=1, le=20)


class Fragmento(BaseModel):
    chunk_id: uuid.UUID
    documento: str
    archivo: str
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
    """Fragmentos relevantes, en orden. El orden no expresa probabilidad de enfermedad."""
    resultados, aviso = buscar(conn, get_settings().ollama_url, consulta.pregunta, consulta.limite)
    return Respuesta(resultados=[Encontrado(**vars(r)) for r in resultados], aviso=aviso)


@router.get("/chunks/{chunk_id}")
def chunk(chunk_id: uuid.UUID, conn: Conexion) -> Fragmento:
    """Abre una cita. 404 si no corresponde a un fragmento indexado."""
    datos = abrir(conn, [chunk_id]).get(chunk_id)
    if datos is None:
        raise HTTPException(404, "La cita no corresponde a un fragmento indexado")
    return Fragmento(chunk_id=chunk_id, **datos)
