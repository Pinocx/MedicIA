"""Revision humana de las paginas marcadas por posibles datos de un paciente (MIA-04).

Una pagina se admite o se excluye. Cuando no queda ninguna sin decidir, el documento pasa a 'clean' y
se puede dividir e indexar; las excluidas nunca llegan a la busqueda.
"""
import uuid
from typing import Literal

import psycopg
from pydantic import BaseModel

Decision = Literal["no_es_paciente", "excluir"]


class SinMarcar(LookupError):
    pass


class PaginaMarcada(BaseModel):
    pagina: int
    tipos: list[str]
    decision: Decision | None


class DocumentoMarcado(BaseModel):
    id: uuid.UUID
    archivo: str
    total_paginas: int
    pendientes: int
    paginas: list[PaginaMarcada]


def decisiones(conn: psycopg.Connection, document_id: uuid.UUID) -> dict[int, tuple[str, list[str]]]:
    return {n: (d, tipos) for n, d, tipos in conn.execute(
        "SELECT page_number, decision, kinds FROM ingest.page_decisions WHERE document_id = %s", (document_id,))}


def excluidas(conn: psycopg.Connection, document_id: uuid.UUID) -> set[int]:
    return {n for n, (d, _) in decisiones(conn, document_id).items() if d == "excluir"}


def sin_decidir(hallazgos: list[tuple[int, str]], tomadas: dict[int, tuple[str, list[str]]]) -> list[tuple[int, str]]:
    """Admitir una pagina vale solo para lo que se vio marcado: un tipo nuevo se vuelve a revisar."""
    def resuelto(n: int, tipo: str) -> bool:
        decision, tipos = tomadas.get(n, (None, []))
        return decision == "excluir" or (decision == "no_es_paciente" and tipo in tipos)

    return [(n, t) for n, t in hallazgos if not resuelto(n, t)]


def _hallazgos(conn: psycopg.Connection, document_id: uuid.UUID) -> list[tuple[int, str]]:
    return conn.execute("SELECT page_number, kind FROM ingest.pii_findings WHERE document_id = %s "
                        "ORDER BY page_number, kind", (document_id,)).fetchall()


def marcados(conn: psycopg.Connection) -> list[DocumentoMarcado]:
    salida = []
    for id, ruta, total in conn.execute(
            "SELECT id, source_path, (SELECT count(*) FROM ingest.pages p WHERE p.document_id = d.id) "
            "FROM ingest.documents d WHERE EXISTS (SELECT 1 FROM ingest.pii_findings f WHERE f.document_id = d.id) "
            "ORDER BY pii_status <> 'flagged', source_path").fetchall():
        tomadas, hallazgos = decisiones(conn, id), _hallazgos(conn, id)
        faltan = {n for n, _ in sin_decidir(hallazgos, tomadas)}
        paginas = [PaginaMarcada(pagina=n, tipos=[t for m, t in hallazgos if m == n],
                                 decision=None if n in faltan else tomadas[n][0])
                   for n in dict.fromkeys(n for n, _ in hallazgos)]
        salida.append(DocumentoMarcado(id=id, archivo=ruta, total_paginas=total, pendientes=len(faltan), paginas=paginas))
    return salida


def original(conn: psycopg.Connection, document_id: uuid.UUID, pagina: int) -> tuple[str, str]:
    """Clave y SHA-256 del PDF, solo si esa pagina esta marcada."""
    fila = conn.execute(
        "SELECT original_object_key, sha256 FROM ingest.documents d WHERE id = %s AND EXISTS (SELECT 1 FROM "
        "ingest.pii_findings f WHERE f.document_id = d.id AND f.page_number = %s::bigint)", (document_id, pagina)).fetchone()
    if fila is None:
        raise SinMarcar("esa página no está marcada")
    return fila


def decidir(conn: psycopg.Connection, document_id: uuid.UUID, pagina: int, decision: Decision) -> None:
    with conn.transaction():
        conn.execute("SELECT 1 FROM ingest.documents WHERE id = %s FOR UPDATE", (document_id,))
        hallazgos = _hallazgos(conn, document_id)
        tipos = [t for n, t in hallazgos if n == pagina]
        if not tipos:
            raise SinMarcar("esa página no está marcada")
        conn.execute(
            "INSERT INTO ingest.pii_reviews (document_id, page_number, text_sha256, kinds, decision) "
            "SELECT document_id, page_number, encode(sha256(convert_to(text, 'UTF8')), 'hex'), %s, %s "
            "FROM ingest.pages WHERE document_id = %s AND page_number = %s", (tipos, decision, document_id, pagina))
        limpio = not sin_decidir(hallazgos, decisiones(conn, document_id))
        # Los fragmentos que hubiera se hicieron con otra decision.
        conn.execute("UPDATE ingest.documents SET pii_status = %s, stage = CASE WHEN stage = 'indexed' THEN 'normalized' "
                     "ELSE stage END, updated_at = now() WHERE id = %s", ("clean" if limpio else "flagged", document_id))
        conn.execute("DELETE FROM ingest.sections WHERE document_id = %s", (document_id,))
    conn.commit()
