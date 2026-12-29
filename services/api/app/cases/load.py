"""Carga casos anteriores confirmados en clinical.cases (MIA-10).

Uso (dentro del contenedor):
    python -m app.cases.load --dry-run
    python -m app.cases.load
    python -m app.cases.load --update   # reemplaza casos ya cargados que cambiaron

Rechaza casos sin diagnostico confirmado, no sinteticos, con posibles datos
personales, duplicados o con imagenes. Termina con codigo 1 si rechazo alguno.
"""
import argparse
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from ..config import get_settings
from ..db import get_conn
from ..privacy.pii import detectar_en_datos
from .schema import CasoConfirmado


class CasoRechazado(ValueError):
    pass


def leer_caso(path: Path) -> CasoConfirmado:
    """Lee y valida un archivo. Los mensajes nunca incluyen los valores del caso."""
    try:
        caso = CasoConfirmado.model_validate_json(path.read_bytes())
    except ValidationError as exc:
        # 'loc' puede contener una clave desconocida, que tambien es contenido del archivo.
        detalle = "; ".join(
            "campo no admitido" if e["type"] == "extra_forbidden"
            else f"{'.'.join(map(str, e['loc'])) or 'archivo'}: {e['type']}"
            for e in exc.errors(include_input=False, include_url=False)
        )
        raise CasoRechazado(f"formato no valido ({detalle})") from None
    if caso.id != path.stem:
        raise CasoRechazado("el id no coincide con el nombre del archivo")
    if hallazgos := detectar_en_datos(caso.model_dump(mode="json")):
        raise CasoRechazado(f"posibles datos personales ({'; '.join(hallazgos)})")
    if caso.imagenes:
        # No hay control de formato ni de datos personales en imagenes (D-02, MIA-14).
        raise CasoRechazado("tiene imagenes y su carga aun no esta disponible")
    return caso


def guardar_caso(conn: psycopg.Connection, caso: CasoConfirmado, update: bool = False) -> str:
    """Devuelve 'nuevo', 'sin cambios' o 'actualizado'."""
    sha = caso.contenido_sha256()
    filas = dict(conn.execute(
        "SELECT external_id, content_sha256 FROM clinical.cases "
        "WHERE external_id = %s OR content_sha256 = %s", (caso.id, sha)).fetchall())
    if filas.get(caso.id) == sha:
        return "sin cambios"
    if otro := next((i for i, s in filas.items() if s == sha), None):
        raise CasoRechazado(f"mismo contenido que {otro}")
    if caso.id in filas and not update:
        raise CasoRechazado("ya existe con otro contenido; usa --update para reemplazarlo")
    conn.execute(
        """
        INSERT INTO clinical.cases
            (external_id, schema_version, is_synthetic, age_range, sex, confirmed_diagnosis,
             diagnosis_eye, confirmation_method, pii_status, content_sha256, data)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'clean', %s, %s)
        ON CONFLICT (external_id) DO UPDATE SET
            schema_version = EXCLUDED.schema_version, is_synthetic = EXCLUDED.is_synthetic,
            age_range = EXCLUDED.age_range, sex = EXCLUDED.sex,
            confirmed_diagnosis = EXCLUDED.confirmed_diagnosis,
            diagnosis_eye = EXCLUDED.diagnosis_eye,
            confirmation_method = EXCLUDED.confirmation_method,
            pii_status = EXCLUDED.pii_status, content_sha256 = EXCLUDED.content_sha256,
            data = EXCLUDED.data, updated_at = now()
        """,
        (caso.id, caso.version_esquema, caso.synthetic, caso.edad_rango, caso.sexo.value,
         caso.diagnostico_confirmado, caso.diagnostico_ojo, caso.forma_confirmacion, sha,
         Jsonb(caso.model_dump(mode="json"))),
    )
    return "actualizado" if caso.id in filas else "nuevo"


def cargar(conn: psycopg.Connection, root: Path, dry_run: bool = False,
           update: bool = False) -> dict[str, int]:
    """Cada caso va en su propia transaccion: un rechazo no impide cargar el resto."""
    total = {"nuevo": 0, "actualizado": 0, "sin cambios": 0, "rechazado": 0}
    conn.rollback()
    if dry_run:
        # Todo en una transaccion que se deshace: asi tambien detecta duplicados entre archivos.
        with conn.transaction(force_rollback=True):
            _recorrer(conn, root, update, total)
    else:
        _recorrer(conn, root, update, total)
    return total


def _recorrer(conn: psycopg.Connection, root: Path, update: bool, total: dict[str, int]) -> None:
    for path in sorted(root.glob("*.json")):
        try:
            caso = leer_caso(path)
            with conn.transaction():
                estado = guardar_caso(conn, caso, update)
            print(f"  {estado:<12} {path.name}")
        except CasoRechazado as exc:
            estado = "rechazado"
            print(f"  ! {estado:<10} {path.name}: {exc}")
        except psycopg.IntegrityError as exc:
            # El mensaje de PostgreSQL incluye la fila: se muestra solo la restriccion.
            estado = "rechazado"
            print(f"  ! {estado:<10} {path.name}: la base lo impide ({exc.diag.constraint_name})")
        total[estado] += 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/data/synthetic/casos")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--update", action="store_true")
    args = ap.parse_args()

    root = Path(args.root)
    if not any(root.glob("*.json")):
        raise SystemExit(f"No hay casos JSON en {root}")
    print(f"Casos en {root}{'  [DRY RUN]' if args.dry_run else ''}\n")
    with get_conn(get_settings()) as conn:
        total = cargar(conn, root, args.dry_run, args.update)
    print("\n" + "  ".join(f"{k.capitalize()}: {v}" for k, v in total.items()))
    if total["rechazado"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
