import uuid
from typing import Annotated

import pypdfium2 as pdfium
import urllib3
from fastapi import APIRouter, HTTPException, Response
from minio.error import MinioException
from pydantic import BaseModel, Field, StringConstraints

from ..config import get_settings
from ..db import Conexion
from ..storage import get_client
from .bibliography import VISIBLES, abrir, buscar
from .pages import OriginalAlterado, dibujar_pagina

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


@router.get("/chunks/{chunk_id}/pages/{pagina}", response_class=Response)
def page(chunk_id: uuid.UUID, pagina: int, conn: Conexion) -> Response:
    """Imagen de una página citada. Solo las del fragmento, no el libro entero."""
    fila = conn.execute(f"SELECT d.original_object_key, d.sha256 FROM {VISIBLES} WHERE c.id = %s "
                        "AND %s::bigint BETWEEN c.page_start AND c.page_end", (chunk_id, pagina)).fetchone()
    conn.commit()  # sin transaccion abierta mientras se copia el PDF
    if fila is None:
        raise HTTPException(404, "Esa página no corresponde a la cita")
    s = get_settings()
    try:
        jpeg = dibujar_pagina(get_client(s, fast=False), s.minio_bucket_originals, *fila, pagina)
    except OriginalAlterado:
        raise HTTPException(500, "El PDF guardado no coincide con el original y no se muestra") from None
    except (MinioException, urllib3.exceptions.HTTPError, OSError):
        raise HTTPException(503, "No se pudo leer el PDF original") from None
    except (pdfium.PdfiumError, IndexError):
        raise HTTPException(500, "No se pudo dibujar la página") from None
    # no-store: son paginas de libros con derechos; no deben quedar en el navegador.
    return Response(jpeg, media_type="image/jpeg",
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
