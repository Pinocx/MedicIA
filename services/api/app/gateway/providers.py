"""Proveedores de modelos. Uno nuevo solo tiene que cumplir el contrato Proveedor (MIA-12)."""
from typing import Protocol

from ..config import Settings
from ..embeddings import _pedir, es_url_local

ESPERA = 1800  # segundos; un modelo grande sin GPU tarda minutos
CONTEXTO = 8192  # sin bibliografia, instrucciones, caso y casos similares usan menos de 4000; menos contexto, menos memoria
MAX_SALIDA = 3072  # cuatro hipotesis bien explicadas usaron unos 1400; con 2048 quedaba poco margen


class ErrorProveedor(RuntimeError):
    """Mensaje apto para el registro: sin contenido enviado ni recibido."""


class Proveedor(Protocol):
    nombre: str
    modelo: str
    es_local: bool

    def version(self) -> str: ...

    def generar(self, instrucciones: str, datos: str, esquema: dict) -> str:
        """Texto JSON que intenta cumplir el esquema."""
        ...


class OllamaLocal:
    nombre = "ollama"
    es_local = True

    def __init__(self, url: str, modelo: str):
        # Ollama tambien ofrece modelos remotos: entonces el texto saldria del equipo.
        if not es_url_local(url) or "cloud" in modelo.lower():
            raise ValueError("Ollama debe usar un modelo de este equipo (ADR-0002)")
        self.url, self.modelo = url, modelo

    def version(self) -> str:
        try:
            for m in _pedir(self.url, "/api/tags")["models"]:
                if m["name"] == self.modelo:
                    if m.get("remote_host") or m.get("remote_model"):
                        raise ErrorProveedor("el modelo no es local")
                    return m["digest"]
        except OSError as exc:
            raise ErrorProveedor("Ollama no responde") from exc
        raise ErrorProveedor("el modelo no está instalado")

    def generar(self, instrucciones: str, datos: str, esquema: dict) -> str:
        try:
            r = _pedir(self.url, "/api/chat", {
                "model": self.modelo, "stream": False, "think": False, "format": esquema, "keep_alive": "5m",
                "options": {"temperature": 0, "num_ctx": CONTEXTO, "num_predict": MAX_SALIDA},
                "messages": [{"role": "system", "content": instrucciones}, {"role": "user", "content": datos}],
            }, ESPERA)
        except OSError as exc:
            raise ErrorProveedor("Ollama no responde o rechazó la petición") from exc
        if r.get("done_reason") != "stop":
            raise ErrorProveedor("la respuesta era demasiado larga y quedó cortada")
        # Si el contexto se lleno, Ollama descarta el principio sin avisar.
        if r.get("prompt_eval_count", 0) + r.get("eval_count", 0) >= CONTEXTO:
            raise ErrorProveedor("el contexto no cabe en el modelo")
        return r["message"]["content"]


def crear_proveedor(s: Settings) -> Proveedor:
    if s.ai_provider == "ollama":
        return OllamaLocal(s.ollama_url, s.ai_model)
    from .external import EXTERNOS  # aqui, porque ese modulo usa ErrorProveedor

    if s.ai_provider not in EXTERNOS:
        raise ValueError("AI_PROVIDER no reconocido")
    if not s.ai_external_enabled:
        raise ErrorProveedor("los proveedores externos están apagados (AI_EXTERNAL_ENABLED)")
    clave = {"anthropic": s.anthropic_api_key, "openai": s.openai_api_key}[s.ai_provider]
    return EXTERNOS[s.ai_provider](clave.get_secret_value(), s.ai_model, s.ai_monthly_limit_usd)
