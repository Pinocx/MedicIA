"""Embeddings locales con Ollama (ADR-0005). Nada sale del equipo."""
import json
import math
import urllib.parse
import urllib.request

MODELO = "qwen3-embedding:0.6b"
MODELO_ID = "ac6da0dfba84"  # version evaluada en el ADR-0005
DIMENSION = 1024
TAREA = "Given a clinical question, retrieve ophthalmology passages that answer it"
FORMATO_CONSULTA = f"Instruct: {TAREA}\nQuery:{{}}"  # los fragmentos van sin instruccion

HOSTS_LOCALES = {"localhost", "127.0.0.1", "host.docker.internal"}


def es_url_local(url: str) -> bool:
    partes = urllib.parse.urlsplit(url)
    return partes.scheme == "http" and partes.hostname in HOSTS_LOCALES


def _pedir(url: str, ruta: str, cuerpo: dict | None = None, espera: int = 600) -> dict:
    if not es_url_local(url):
        raise ValueError("Ollama debe estar en este equipo (ADR-0002)")
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url.rstrip("/") + ruta, datos, {"Content-Type": "application/json"})
    # Sin proxy: una variable HTTP_PROXY sacaria el texto del equipo.
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
    with abrir(req, timeout=espera) as r:
        return json.load(r)


def normalizar(v: list[float]) -> list[float]:
    norma = math.sqrt(sum(x * x for x in v))
    if not norma or not math.isfinite(norma):
        raise ValueError("vector no valido")
    return [x / norma for x in v]


def embed(url: str, modelo: str, textos: list[str]) -> list[list[float]]:
    # truncate=False: un texto que no cabe debe dar error, no recortarse en silencio.
    vectores = _pedir(url, "/api/embed", {"model": modelo, "input": textos, "truncate": False,
                                          "keep_alive": "2m"})["embeddings"]
    if len(vectores) != len(textos):
        raise RuntimeError("respuesta incompleta de Ollama")
    return [normalizar(v) for v in vectores]


def comprobar_modelo(url: str) -> str:
    """Identificador completo del modelo; falla si no es el que se evaluo."""
    instalados = {m["name"]: m["digest"].removeprefix("sha256:") for m in _pedir(url, "/api/tags")["models"]}
    digest = instalados.get(MODELO)
    if digest is None:
        raise RuntimeError(f"Falta el modelo: ollama pull {MODELO}")
    if not digest.startswith(MODELO_ID):
        raise RuntimeError(f"{MODELO} no es la version del ADR-0005 ({MODELO_ID}); repite la comparacion")
    return digest


def _con_dimension(vectores: list[list[float]]) -> list[list[float]]:
    if any(len(v) != DIMENSION for v in vectores):
        raise RuntimeError(f"se esperaban {DIMENSION} dimensiones")
    return vectores


def embed_fragmentos(url: str, textos: list[str]) -> list[list[float]]:
    return _con_dimension(embed(url, MODELO, textos))


def embed_consulta(url: str, pregunta: str) -> list[float]:
    return _con_dimension(embed(url, MODELO, [FORMATO_CONSULTA.format(pregunta)]))[0]


def a_pgvector(v: list[float]) -> str:
    return "[" + ",".join(map(repr, v)) + "]"
