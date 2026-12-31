"""Evalua las busquedas y los diagnosticos con casos inventados fuera de la base (MIA-19).

El criterio se fijo antes de medir: docs/evaluation/evaluacion-sistema-1.md. Sirve para encontrar fallas:
son pocos casos, escritos por una IA y sin revision medica. No es una validacion clinica.

Los diagnosticos quedan guardados en la base: usar una copia para no llenar «Casos guardados».
Uso: python -m app.tools.evaluate_system --sin-ia
     python -m app.tools.evaluate_system --salida /reports/evaluacion-sistema-1.json   # retoma lo que falta
"""
import argparse
import dataclasses
import json
import re
import time
import unicodedata
from pathlib import Path

from ..assistant.service import proponer
from ..cases.compare import texto_clinico
from ..cases.schema import DatosClinicos
from ..cases.similar import buscar_similares
from ..config import get_settings
from ..db import get_conn
from ..embeddings import comprobar_modelo, embed_fragmentos
from ..gateway.providers import ErrorProveedor, crear_proveedor
from ..gateway.service import EnvioBloqueado, RespuestaNoValida
from ..search.bibliography import buscar

VISIBLES_EN_PANTALLA = 8


def normalizar(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


def coincide(patron: str, texto: str) -> bool:
    return bool(re.search(patron, normalizar(texto)))


def puesto(patron: str, textos: list[str]) -> int | None:
    return next((i for i, t in enumerate(textos, 1) if coincide(patron, t)), None)


def calificar_similares(esperados: list[str], obtenidos: list[str]) -> bool:
    """Con esperados, uno de ellos va primero. Sin esperados, no se muestra ninguno."""
    return obtenidos[:1] != [] and obtenidos[0] in esperados if esperados else not obtenidos


def calificar_ia(esperado: dict, r: dict) -> dict:
    """'r': resultado de un caso. Una respuesta rechazada no acierta nada."""
    if r.get("error"):
        return {"valida": False, "primero": False, "en_lista": False, "abstencion_correcta": False}
    if esperado["abstencion"]:
        return {"valida": True, "abstencion_correcta": r["estado"] == "abstencion"}
    p = puesto(esperado["diagnostico"], [h["diagnostico"] for h in r["hipotesis"]])
    return {"valida": True, "primero": p == 1, "en_lista": p is not None,
            "abstencion_correcta": r["estado"] != "abstencion"}


def resumir(casos: list[dict], notas: dict[str, dict]) -> dict[str, str]:
    con = [c["id"] for c in casos if not c["esperado"]["abstencion"]]
    urgentes = [c["id"] for c in casos if c["esperado"]["urgente"]]
    todos = [c["id"] for c in casos]

    def cuenta(clave: str, ids: list[str]) -> str:
        return f"{sum(bool(notas[i].get(clave)) for i in ids)}/{len(ids)}"

    return {"formato valido": cuenta("valida", todos), "esperado en la lista": cuenta("en_lista", con),
            "esperado primero": cuenta("primero", con), "urgencia mencionada": cuenta("en_lista", urgentes),
            "se abstiene cuando debe, y solo entonces": cuenta("abstencion_correcta", todos)}


def medir_busquedas(conn, url: str, casos: list[dict]) -> None:
    digest = comprobar_modelo(url)
    bien = {"con esperado": [0, 0], "sin esperado": [0, 0], "bibliografia": [0, 0]}
    for c in casos:
        d, e = DatosClinicos(**c["datos"]), c["esperado"]
        r = buscar_similares(conn, d, embed_fragmentos(url, [texto_clinico(d)])[0], digest)
        ids = [x.caso_id for x in r.casos]
        grupo = bien["con esperado" if e["similares"] else "sin esperado"]
        ok = calificar_similares(e["similares"], ids)
        grupo[0], grupo[1] = grupo[0] + ok, grupo[1] + 1
        linea = f"  {c['id']}  similares {'bien' if ok else 'MAL '} {ids or 'ninguno'}"
        if e["bibliografia"]:
            fragmentos, _ = buscar(conn, url, texto_clinico(d), VISIBLES_EN_PANTALLA)
            p = puesto(e["bibliografia"], [f.texto for f in fragmentos])
            bien["bibliografia"][0] += p is not None
            bien["bibliografia"][1] += 1
            linea += f"  bibliografia: puesto {p or 'ninguno'} de {len(fragmentos)}"
        print(linea, flush=True)
    for nombre, (a, n) in bien.items():
        print(f"{nombre}: {a}/{n}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", default="/data/eval/evaluacion-sistema-1.json")
    ap.add_argument("--sin-ia", action="store_true")
    ap.add_argument("--salida", type=Path, default=Path("/reports/evaluacion-sistema-1.json"))
    args = ap.parse_args()
    s = get_settings()
    casos = json.loads(Path(args.casos).read_text(encoding="utf-8"))["casos"]
    if args.sin_ia:
        with get_conn(s) as conn:
            medir_busquedas(conn, s.ollama_url, casos)
        return
    proveedor = crear_proveedor(s)
    resultados = json.loads(args.salida.read_text(encoding="utf-8")) if args.salida.is_file() else {}
    if resultados.setdefault("modelo", proveedor.modelo) != proveedor.modelo:
        raise SystemExit("La salida es de otro modelo: usa otro archivo")
    hechos = resultados.setdefault("casos", {})
    for c in casos:
        if c["id"] not in hechos:
            inicio = time.perf_counter()
            try:
                with get_conn(s) as conn:
                    r = dataclasses.asdict(proponer(conn, s.ollama_url, proveedor, DatosClinicos(**c["datos"]),
                                                    s.bibliography_processing))
                r = {k: r[k] for k in ("estado", "motivo_abstencion", "hipotesis", "datos_faltantes", "limitaciones")}
            except EnvioBloqueado as exc:  # por ejemplo, el tope de gasto: no es una respuesta del modelo
                raise SystemExit(f"Detenido en {c['id']}: {exc}") from None
            except (RespuestaNoValida, ErrorProveedor) as exc:
                r = {"error": str(exc)}
            hechos[c["id"]] = r | {"segundos": round(time.perf_counter() - inicio)}
            args.salida.write_text(json.dumps(resultados, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        r = hechos[c["id"]]
        print(f"  {c['id']}  {r['segundos']} s  {r.get('error') or [h['diagnostico'] for h in r['hipotesis']] or 'abstencion'}",
              flush=True)
    notas = {c["id"]: calificar_ia(c["esperado"], hechos[c["id"]]) for c in casos}
    for nombre, v in resumir(casos, notas).items():
        print(f"{nombre}: {v}")


if __name__ == "__main__":
    main()
