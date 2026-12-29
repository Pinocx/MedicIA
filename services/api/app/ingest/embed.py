"""Etapa 01 / paso 6: vectores de los fragmentos con un modelo local (MIA-06).

Guarda por lotes: si se interrumpe, al repetirlo sigue donde quedo. Un documento
pasa a 'indexed' cuando todos sus fragmentos tienen vector del modelo vigente.

Uso (dentro del contenedor, con Ollama abierto en el equipo):
    python -m app.ingest.embed --dry-run
    python -m app.ingest.embed
"""
import argparse
import time

import psycopg

from ..config import get_settings
from ..db import get_conn
from ..embeddings import MODELO, a_pgvector, comprobar_modelo, embed_fragmentos
from .extract import DERECHOS_CONFIRMADOS

LOTE = 16

_FALTAN = """
    FROM ingest.chunks c JOIN ingest.documents d ON d.id = c.document_id
    LEFT JOIN ingest.chunk_embeddings e ON e.chunk_id = c.id AND e.model_digest = %(digest)s
    WHERE e.chunk_id IS NULL AND d.pii_status = 'clean' AND d.stage IN ('normalized', 'indexed')
      AND d.rights_status = ANY(%(derechos)s)
      AND NOT EXISTS (SELECT 1 FROM unnest(%(omitir)s::text[]) o WHERE starts_with(d.source_path, o))
"""


def pendientes(conn: psycopg.Connection, derechos: list[str], digest: str, omitir: list[str] = []) -> list[tuple]:
    filas = conn.execute("SELECT d.id, d.source_path, count(*)" + _FALTAN + "GROUP BY d.id ORDER BY d.source_path",
                         {"digest": digest, "derechos": derechos, "omitir": omitir}).fetchall()
    conn.commit()
    return filas


def _marcar_indexados(conn: psycopg.Connection, digest: str) -> None:
    """Ajusta 'stage' en los dos sentidos segun los vectores del modelo vigente."""
    completo = ("(EXISTS (SELECT 1 FROM ingest.chunks c WHERE c.document_id = d.id) AND NOT EXISTS ("
                "SELECT 1 FROM ingest.chunks c LEFT JOIN ingest.chunk_embeddings e "
                "ON e.chunk_id = c.id AND e.model_digest = %s WHERE c.document_id = d.id AND e.chunk_id IS NULL))")
    conn.execute(f"UPDATE ingest.documents d SET stage = 'indexed', updated_at = now() "
                 f"WHERE stage = 'normalized' AND pii_status = 'clean' AND {completo}", (digest,))
    conn.execute(f"UPDATE ingest.documents d SET stage = 'normalized', updated_at = now() "
                 f"WHERE stage = 'indexed' AND NOT {completo}", (digest,))
    conn.commit()


def procesar(conn: psycopg.Connection, url: str, derechos: list[str], digest: str, omitir: list[str] = []) -> int:
    total = 0
    _marcar_indexados(conn, digest)
    for document_id, ruta, _ in pendientes(conn, derechos, digest, omitir):
        inicio, hechos = time.perf_counter(), 0
        filas = conn.execute("SELECT c.id, c.text" + _FALTAN + "AND d.id = %(doc)s ORDER BY c.ordinal",
                             {"digest": digest, "derechos": derechos, "omitir": omitir, "doc": document_id}).fetchall()
        conn.commit()  # sin transaccion abierta mientras trabaja el modelo
        for i in range(0, len(filas), LOTE):
            lote = filas[i:i + LOTE]
            vectores = embed_fragmentos(url, [t for _, t in lote])
            with conn.transaction():
                for (chunk_id, _), v in zip(lote, vectores):
                    # Si el fragmento se borro o dejo de estar limpio entretanto, no se guarda.
                    hechos += conn.execute(
                        "INSERT INTO ingest.chunk_embeddings (chunk_id, model, model_digest, embedding) "
                        "SELECT c.id, %s, %s, %s::vector FROM ingest.chunks c "
                        "JOIN ingest.documents d ON d.id = c.document_id "
                        "WHERE c.id = %s AND d.pii_status = 'clean' FOR SHARE OF c, d "
                        "ON CONFLICT (chunk_id) DO UPDATE SET model = EXCLUDED.model, "
                        "model_digest = EXCLUDED.model_digest, embedding = EXCLUDED.embedding, created_at = now()",
                        (MODELO, digest, a_pgvector(v), chunk_id)).rowcount
        _marcar_indexados(conn, digest)
        total += hechos
        print(f"  + {hechos:>5} vectores  {time.perf_counter() - inicio:6.0f} s  {ruta}", flush=True)
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--include-personal-use", action="store_true",
                    help="incluye fuentes 'personal_use'; confirma antes sus derechos")
    ap.add_argument("--omitir", action="append", default=[], help="inicio de la ruta de un documento que no se indexa")
    args = ap.parse_args()

    s = get_settings()
    derechos = DERECHOS_CONFIRMADOS + (["personal_use"] if args.include_personal_use else [])
    digest = comprobar_modelo(s.ollama_url)
    with get_conn(s) as conn:
        docs = pendientes(conn, derechos, digest, args.omitir)
        print(f"{MODELO}: {len(docs)} documentos, {sum(n for *_, n in docs)} fragmentos por procesar"
              f"{'  [DRY RUN]' if args.dry_run else ''}\n")
        if not args.dry_run:
            print(f"\nVectores guardados: {procesar(conn, s.ollama_url, derechos, digest, args.omitir)}")


if __name__ == "__main__":
    main()
