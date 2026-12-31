"""Lee y comprueba el archivo que se muestra. Lo genera app.tools.review_sheet; aqui no se arma nada."""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


def admite(items: dict[str, dict], item: str, valor: str | None) -> bool:
    return item in items and (valor is None or valor in [v for v, _ in items[item]["opciones"]])


@dataclass(frozen=True)
class Contenido:
    datos: dict
    sha: str
    items: dict[str, dict]  # id -> item

    def admite(self, item: str, valor: str | None) -> bool:
        return admite(self.items, item, valor)


def leer(ruta: Path) -> Contenido:
    try:
        crudo = ruta.read_bytes()
    except FileNotFoundError:
        raise RuntimeError(f"falta {ruta}: se genera con app/tools/review_sheet.py") from None
    datos = json.loads(crudo)
    if datos.get("sintetico") is not True:
        raise RuntimeError("el contenido debe declarar que todos sus casos son inventados (ADR-0002)")
    lista = [i for p in datos["partes"] for b in p["bloques"] for i in b["items"]]
    items = {i["id"]: i for i in lista}
    if not lista or len(items) != len(lista):
        raise RuntimeError("el contenido esta vacio o repite un identificador")
    return Contenido(datos, hashlib.sha256(crudo).hexdigest(), items)
