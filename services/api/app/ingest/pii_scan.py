"""Etapa 01 / paso 4: busca datos de pacientes en el texto extraido (MIA-04).

Marca cada documento 'clean' o 'flagged'. La base impide indexar lo que no sea
'clean'. Solo muestra y guarda pagina y tipo, nunca el texto encontrado.

Uso (dentro del contenedor):
    python -m app.ingest.pii_scan --dry-run
    python -m app.ingest.pii_scan
    python -m app.ingest.pii_scan --force   # repite los ya revisados
"""
import argparse

import psycopg

from ..config import get_settings
from ..db import get_conn
from ..privacy.pii import detectar_en_bibliografia
from .extract import DERECHOS_CONFIRMADOS
from .review import decisiones, sin_decidir


def revisar(conn: psycopg.Connection, derechos: list[str], force: bool = False,
            dry_run: bool = False) -> dict[str, int]:
    total = {"clean": 0, "flagged": 0}
    docs = conn.execute(
        "SELECT id, source_path FROM ingest.documents WHERE stage IN ('normalized', 'indexed') "
        "AND rights_status = ANY(%s) AND (%s OR pii_status = 'pending') ORDER BY source_path",
        (derechos, force)).fetchall()
    conn.commit()
    for document_id, ruta in docs:
        with conn.transaction():
            # Bloquea el documento por si se vuelve a extraer a la vez.
            conn.execute("SELECT 1 FROM ingest.documents WHERE id = %s FOR UPDATE", (document_id,))
            paginas = conn.execute("SELECT page_number, text FROM ingest.pages WHERE document_id = %s "
                                   "ORDER BY page_number", (document_id,)).fetchall()
            if not any(t for _, t in paginas):
                print(f"  - sin texto, sigue pendiente  {ruta}")
                continue
            hallazgos = [(n, tipo) for n, t in paginas for tipo in detectar_en_bibliografia(t)]
            pendientes = sin_decidir(hallazgos, decisiones(conn, document_id))  # respeta lo que decidio una persona
            estado = "flagged" if pendientes else "clean"
            if not dry_run:
                conn.execute("DELETE FROM ingest.pii_findings WHERE document_id = %s", (document_id,))
                with conn.cursor() as cur:
                    cur.executemany("INSERT INTO ingest.pii_findings (document_id, page_number, kind) "
                                    "VALUES (%s, %s, %s)", [(document_id, n, k) for n, k in hallazgos])
                conn.execute("UPDATE ingest.documents SET pii_status = %s, "
                             "stage = CASE WHEN %s THEN 'normalized' ELSE stage END, updated_at = now() WHERE id = %s",
                             (estado, bool(pendientes), document_id))
                if pendientes:
                    # Fragmentos y vectores se borran en cascada: no deben quedar listos para indexar.
                    conn.execute("DELETE FROM ingest.sections WHERE document_id = %s", (document_id,))
        total[estado] += 1
        detalle = ", ".join(f"pag. {n} {k}" for n, k in pendientes)
        print(f"  {'!' if pendientes else '+'} {estado:<8} {ruta}{f'  [{detalle}]' if detalle else ''}")
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="repite los documentos ya revisados")
    ap.add_argument("--include-personal-use", action="store_true",
                    help="incluye fuentes 'personal_use'; confirma antes sus derechos")
    args = ap.parse_args()

    derechos = DERECHOS_CONFIRMADOS + (["personal_use"] if args.include_personal_use else [])
    with get_conn(get_settings()) as conn:
        total = revisar(conn, derechos, args.force, args.dry_run)
    print(f"\nLimpios: {total['clean']}  Marcados: {total['flagged']}{'  [DRY RUN]' if args.dry_run else ''}")


if __name__ == "__main__":
    main()
