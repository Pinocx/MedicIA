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
    revisores, hojas = {}, []
    for id, nombre in almacen.revisores():
        grupos = [(c.sha, c.items)]
        for h in almacen.hojas(id):
            if h["bloque"]:
                grupos.append((h["id"], {i["id"]: i for i in h["bloque"]["items"]}))
                hojas.append({"id": h["id"], "revisor": f"{nombre} (#{id})", **{k: h["bloque"][k] for k in ("titulo", "modelo", "caso")}})
        lista = []
        for origen, items in grupos:
            vigentes = {i: r for i, r in almacen.vigentes(id, origen).items() if r["valor"] or r["comentario"]}
            for i in (x for x in items if x in vigentes):
                grupo = {"grupo": items[i]["grupo"]} if items[i].get("grupo") else {}
                lista.append({"item": i, "texto": items[i]["texto"], **grupo, **vigentes[i]})
        if lista:
            revisores[f"{nombre} (#{id})"] = lista
    return {"contenido_sha256": c.sha, "items": len(c.items), "revisores": revisores, "hojas": hojas}


def main() -> None:
    c = leer(Path(os.environ.get("REVISION_CONTENIDO", "/contenido/contenido.json")))
    datos = exportar(Almacen(Path(os.environ.get("REVISION_DATOS", "/datos")) / "revision.sqlite3"), c)
    for nombre, lista in datos["revisores"].items():
        print(f"{nombre}: {len(lista)} respuestas; {datos['items']} preguntas fijas", file=sys.stderr)
    print(json.dumps(datos, indent=1))  # solo ASCII: PowerShell no lo altera al redirigir


if __name__ == "__main__":
    main()
