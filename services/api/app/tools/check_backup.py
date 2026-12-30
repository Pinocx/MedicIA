"""Comprueba una copia de seguridad ya restaurada en una base temporal, y despues borra esa base.

Compara todas las tablas con la base en uso y verifica los archivos copiados contra MinIO y su SHA-256.
Solo lee la base en uso. Se ejecuta con: docker compose --profile backup run --rm backup-check
"""
import hashlib
from pathlib import Path

import psycopg
from psycopg import sql

from ..config import get_settings
from ..db import get_conn
from ..storage import get_client

TEMPORAL = "medic_ia_restore_check"  # la crea el servicio restore-check; es la unica que se borra
ARCHIVOS = Path("/backups/files")


def contar_tablas(conn: psycopg.Connection) -> dict[str, int]:
    tablas = conn.execute("SELECT table_schema, table_name FROM information_schema.tables WHERE table_type = 'BASE TABLE' "
                          "AND table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY 1, 2").fetchall()
    return {f"{e}.{t}": conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(e, t))).fetchone()[0]
            for e, t in tablas}


def sumas_citadas(conn: psycopg.Connection) -> dict[str, str]:
    """SHA-256 de cada archivo que cita la base. Una copia anterior a una tabla no la tiene."""
    citas = (("ingest", "documents", "original_object_key"), ("clinical", "case_images", "object_key"),
             ("clinical", "consultation_images", "object_key"))
    return {clave: sha for e, t, columna in citas
            if conn.execute("SELECT to_regclass(%s)", (f"{e}.{t}",)).fetchone()[0]
            for clave, sha in conn.execute(sql.SQL("SELECT {}, sha256 FROM {}").format(
                sql.Identifier(columna), sql.Identifier(e, t)))}


def comparar_tablas(en_uso: dict[str, int], copia: dict[str, int]) -> list[str]:
    return [f"{t}: {en_uso.get(t, 'no existe')} en uso, {copia.get(t, 'no existe')} en la copia"
            for t in sorted(en_uso.keys() | copia.keys()) if en_uso.get(t) != copia.get(t)]


def comprobar_archivos(carpeta: Path, objetos: dict[str, dict[str, int]], sumas: dict[str, str], bucket: str) -> list[str]:
    """'objetos': tamano de cada archivo por bucket. 'sumas': SHA-256 esperado de cada original."""
    fallos = []
    for b, lista in objetos.items():
        for clave, tamano in lista.items():
            p = carpeta / b / clave
            if not p.is_file():
                fallos.append(f"{b}/{clave}: falta")
            elif p.stat().st_size != tamano:
                fallos.append(f"{b}/{clave}: otro tamano")
    for clave, sha in sumas.items():
        p = carpeta / bucket / clave
        if not p.is_file():
            fallos.append(f"{bucket}/{clave}: la base lo cita y no esta")
            continue
        with p.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                fallos.append(f"{bucket}/{clave}: SHA-256 distinto")
    return sorted(set(fallos))


def main() -> None:
    s = get_settings()
    cliente = get_client(s, fast=False)
    objetos = {b: {o.object_name: o.size for o in cliente.list_objects(b, recursive=True)}
               for b in (s.minio_bucket_originals, s.minio_bucket_normalized)}
    try:
        with get_conn(s) as uso, get_conn(s.model_copy(update={"postgres_db": TEMPORAL})) as copia:
            en_uso = contar_tablas(uso)
            fallos = comparar_tablas(en_uso, contar_tablas(copia))
            sumas = sumas_citadas(copia)
    finally:
        with get_conn(s) as admin:
            admin.autocommit = True
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(TEMPORAL)))
    fallos += comprobar_archivos(ARCHIVOS, objetos, sumas, s.minio_bucket_originals)
    print(f"Tablas: {len(en_uso)}  Filas: {sum(en_uso.values())}  Archivos: {sum(map(len, objetos.values()))}  "
          f"Originales con SHA-256 comprobado: {len(sumas)}")
    if fallos:
        print("\n".join(f"  ! {f}" for f in fallos))
        raise SystemExit("La copia no coincide. Si se cargaron datos despues de hacerla, hace falta otra copia.")
    print("La copia se restauro y coincide con lo que esta en uso.")


if __name__ == "__main__":
    main()
