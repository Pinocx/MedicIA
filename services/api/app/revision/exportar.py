"""Las respuestas vigentes de cada revisor, junto al texto que corrigieron, en JSON por la salida estandar.

Uso: docker compose exec -T revision python -m app.revision.exportar > reports/revision/respuestas.json
"""
import json
import os
import sys
from pathlib import Path

from .almacen import Almacen
from .contenido import Contenido, leer


def exportar(almacen: Almacen, c: Contenido) -> dict:
    revisores = {}
    for id, nombre in almacen.revisores():
        vigentes = {i: r for i, r in almacen.vigentes(id, c.sha).items() if r["valor"] or r["comentario"]}
        if vigentes:
            revisores[f"{nombre} (#{id})"] = [{"item": i, "texto": c.items[i]["texto"], **vigentes[i]} for i in c.items if i in vigentes]
    return {"contenido_sha256": c.sha, "items": len(c.items), "revisores": revisores}


def main() -> None:
    c = leer(Path(os.environ.get("REVISION_CONTENIDO", "/contenido/contenido.json")))
    datos = exportar(Almacen(Path(os.environ.get("REVISION_DATOS", "/datos")) / "revision.sqlite3"), c)
    for nombre, lista in datos["revisores"].items():
        print(f"{nombre}: {len(lista)} de {datos['items']} respondidas", file=sys.stderr)
    print(json.dumps(datos, indent=1))  # solo ASCII: PowerShell no lo altera al redirigir


if __name__ == "__main__":
    main()
