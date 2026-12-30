"""Servicio local de modelos de imagen. Sin red externa, sin base de datos y sin guardar nada.

No decide que modelo se puede usar: licencias, politica de datos y registro estan en la API.
"""
import base64
import gc
import os
import threading
from pathlib import Path
from typing import Literal

import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .models import MODELOS, ErrorModelo, abrir_imagen, sha256

CARPETA = Path(os.environ.get("MODELS_DIR", "/models"))
MAX_BASE64 = 40_000_000  # unos 30 MB de imagen
torch.set_num_threads(int(os.environ.get("VISION_THREADS", "4")))

app = FastAPI(title="Medic IA - modelos de imagen")
_uno_por_vez = threading.Lock()  # de a un modelo en memoria


class Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modelo: str
    checkpoint_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    tipo: Literal["caracteristicas", "similitud"]
    textos: list[str] = Field(default=[], max_length=50)
    imagen: str = Field(max_length=MAX_BASE64)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/models")
def modelos() -> dict:
    return {m: {"faltan": c.faltan(CARPETA), "version_preproceso": c.version_preproceso}
            for m, c in MODELOS.items()}


@app.post("/infer")
def inferir(p: Pedido) -> dict:
    clase = MODELOS.get(p.modelo)
    if clase is None:
        raise HTTPException(404, "modelo desconocido")
    if p.tipo not in clase.tareas or (p.tipo == "similitud") != bool(p.textos):
        raise HTTPException(422, "el modelo no realiza esa tarea")
    if faltan := clase.faltan(CARPETA):
        raise HTTPException(409, f"faltan archivos: {', '.join(faltan)}")
    modelo = None
    with _uno_por_vez:
        try:
            img = abrir_imagen(base64.b64decode(p.imagen, validate=True))
            if sha256(CARPETA / clase.archivo) != p.checkpoint_sha256:
                raise ErrorModelo("los pesos no son los del registro: el SHA-256 no coincide")
            modelo = clase(CARPETA)
            modelo.cargar()
            valores = modelo.caracteristicas(img) if p.tipo == "caracteristicas" else modelo.similitud(img, p.textos)
        except ErrorModelo as exc:
            raise HTTPException(422, str(exc)) from exc
        except ValueError as exc:  # base64 no valido
            raise HTTPException(422, "el pedido no es valido") from exc
        except Exception as exc:  # sin detalles: podrian incluir datos
            raise HTTPException(500, f"error inesperado: {type(exc).__name__}") from exc
        finally:
            modelo = None
            gc.collect()
    return {"valores": valores, "version_preproceso": clase.version_preproceso}
