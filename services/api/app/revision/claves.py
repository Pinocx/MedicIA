"""Crea o revoca la clave de quien revisa. La clave se muestra una sola vez y solo se guarda su huella.

Uso: docker compose exec revision python -m app.revision.claves crear oftalmologo 1
     docker compose exec revision python -m app.revision.claves revocar oftalmologo 1
"""
import argparse
import os
from pathlib import Path

from .almacen import ROLES, Almacen


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("accion", choices=("crear", "revocar"))
    p.add_argument("rol", choices=ROLES)
    p.add_argument("numero", type=int, help="de 1 a 99")
    a = p.parse_args()
    almacen = Almacen(Path(os.environ.get("REVISION_DATOS", "/datos")) / "revision.sqlite3")
    if a.accion == "revocar":
        print("Clave revocada." if almacen.revocar(a.rol, a.numero) else "No había una clave vigente.")
        return
    try:
        print(f"Clave de {a.rol} {a.numero}: {almacen.crear_clave(a.rol, a.numero)}\nGuardala ahora: no se vuelve a mostrar.")
    except ValueError as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
