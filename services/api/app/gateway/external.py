"""ChatGPT (OpenAI) y Claude (Anthropic) por su API de pago (ADR-0012). Apagados por defecto.

Sin reintentos ni herramientas: un envio es una sola peticion, y su costo maximo se conoce antes de hacerla.
"""
import copy
import http.client
import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import ROUND_UP, Decimal
from typing import ClassVar

from .providers import ErrorProveedor

ESPERA_EXTERNA = 600  # segundos
MAX_SALIDA_EXTERNA = 16000  # incluye lo que el modelo piensa, que tambien se cobra
MAX_ENTRADA_BYTES = 100_000  # una consulta usa unos 15.000; por encima cambian las tarifas de algunos modelos
MARGEN_ENTRADA = 2000  # tokens que agrega el proveedor, por ejemplo para explicar el formato
# Rechazos previos a generar: no se cobran.
SIN_COSTO = {400, 401, 403, 404, 413, 422, 429}
MOTIVOS = {400: "rechazó la petición", 401: "rechazó la clave", 403: "no autorizó la petición",
           404: "no encontró el modelo", 429: "alcanzó un límite de uso o la cuenta no tiene saldo"}


@dataclass(frozen=True)
class Uso:
    entrada: int
    salida: int


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # la clave y el caso no deben seguir a otra direccion


def _abrir(peticion: urllib.request.Request):
    """Sin proxy: una variable HTTP_PROXY llevaria el caso a otro equipo."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _SinRedirecciones).open(
        peticion, timeout=ESPERA_EXTERNA)


class ProveedorExterno:
    """Contrato Proveedor mas el costo. 'uso' queda en None si no se sabe cuanto se consumio."""
    nombre: ClassVar[str]
    url: ClassVar[str]
    precios: ClassVar[dict[str, tuple[str, str]]]  # USD por millon de tokens: entrada, salida
    recargo_entrada: ClassVar[Decimal] = Decimal(1)
    es_local = False

    def __init__(self, clave: str, modelo: str, limite_mensual: Decimal):
        if modelo not in self.precios:
            raise ErrorProveedor(f"AI_MODEL no tiene precio registrado para {self.nombre}; "
                                 f"admitidos: {', '.join(self.precios)}")
        if not clave.strip():
            raise ErrorProveedor(f"falta la clave de {self.nombre} en .env")
        self._clave, self.modelo, self.limite_mensual = clave.strip(), modelo, limite_mensual
        self.uso: Uso | None = None

    def version(self) -> str:
        return self.modelo  # el proveedor no publica una huella, y puede cambiarlo sin avisar

    def costo(self, uso: Uso) -> Decimal:
        entrada, salida = (Decimal(p) for p in self.precios[self.modelo])
        return ((uso.entrada * entrada * self.recargo_entrada + uso.salida * salida) / 1_000_000).quantize(
            Decimal("0.000001"), ROUND_UP)

    def costo_maximo(self, instrucciones: str, datos: str, esquema: dict) -> Decimal:
        """Un token ocupa al menos un byte: contar bytes nunca queda corto."""
        n = len(self._codificar(instrucciones, datos, esquema))
        if n > MAX_ENTRADA_BYTES:
            raise ErrorProveedor("la consulta es demasiado larga para un proveedor externo")
        return self.costo(Uso(n + MARGEN_ENTRADA, MAX_SALIDA_EXTERNA))

    def _codificar(self, instrucciones: str, datos: str, esquema: dict) -> bytes:
        return json.dumps(self._cuerpo(instrucciones, datos, esquema), ensure_ascii=False).encode()

    def generar(self, instrucciones: str, datos: str, esquema: dict) -> str:
        self.uso = None
        peticion = urllib.request.Request(self.url, self._codificar(instrucciones, datos, esquema),
                                          {"Content-Type": "application/json", **self._cabeceras()})
        try:
            with _abrir(peticion) as r:
                respuesta = json.load(r)
        except urllib.error.HTTPError as exc:
            # El cuerpo del error puede repetir parte de lo enviado: no se lee.
            if exc.code in SIN_COSTO:
                self.uso = Uso(0, 0)
            raise ErrorProveedor(f"{self.nombre} {MOTIVOS.get(exc.code, 'falló')} (código {exc.code})") from None
        except (OSError, http.client.HTTPException, ValueError) as exc:
            if isinstance(getattr(exc, "reason", None), (socket.gaierror, ConnectionRefusedError)):
                self.uso = Uso(0, 0)  # no llego a conectarse
            raise ErrorProveedor(f"{self.nombre} no respondió bien o se cortó la conexión") from None
        try:
            self.uso = self._leer_uso(respuesta["usage"])
            return self._leer_texto(respuesta)
        except (KeyError, TypeError, IndexError, AttributeError):
            raise ErrorProveedor(f"{self.nombre} respondió con un formato desconocido") from None

    def _cabeceras(self) -> dict[str, str]:
        raise NotImplementedError

    def _cuerpo(self, instrucciones: str, datos: str, esquema: dict) -> dict:
        raise NotImplementedError

    def _leer_uso(self, uso: dict) -> Uso:
        raise NotImplementedError

    def _leer_texto(self, respuesta: dict) -> str:
        raise NotImplementedError


def _recorrer(nodo, cambiar) -> None:
    if isinstance(nodo, dict):
        cambiar(nodo)
        for v in nodo.values():
            _recorrer(v, cambiar)
    elif isinstance(nodo, list):
        for v in nodo:
            _recorrer(v, cambiar)


def esquema_para_anthropic(esquema: dict) -> dict:
    """Su API rechaza los limites de cantidad de una lista: pasan a la descripcion y los comprueba el gateway."""
    def cambiar(n: dict) -> None:
        if n.get("type") != "array":
            return
        limites = []
        if (minimo := n.get("minItems", 0)) > 1:
            limites.append(f"al menos {n.pop('minItems')} elementos")
        if (maximo := n.pop("maxItems", None)) is not None:
            limites.append(f"como máximo {maximo} elementos" if maximo else "siempre vacía")
        if limites:
            n["description"] = " ".join([*filter(None, [n.get("description")]), f"Lista: {', '.join(limites)}."])

    copia = copy.deepcopy(esquema)
    _recorrer(copia, cambiar)
    return copia


class Anthropic(ProveedorExterno):
    nombre = "anthropic"
    url = "https://api.anthropic.com/v1/messages"
    # https://platform.claude.com/docs/en/about-claude/pricing, consultado el 2026-12-31
    precios = {"claude-opus-5-6": ("4", "20"), "claude-sonnet-5-6": ("2", "10"), "claude-haiku-5-5": ("0.10", "0.50")}

    def _cabeceras(self) -> dict[str, str]:
        return {"x-api-key": self._clave, "anthropic-version": "2026-10-21"}

    def _cuerpo(self, instrucciones: str, datos: str, esquema: dict) -> dict:
        return {"model": self.modelo, "max_tokens": MAX_SALIDA_EXTERNA, "system": instrucciones,
                "messages": [{"role": "user", "content": datos}],
                "output_config": {"effort": "medium",
                                  "format": {"type": "json_schema", "schema": esquema_para_anthropic(esquema)}}}

    def _leer_uso(self, uso: dict) -> Uso:
        return Uso(uso["input_tokens"], uso["output_tokens"])  # no se pide cache

    def _leer_texto(self, respuesta: dict) -> str:
        fin = respuesta["stop_reason"]
        if fin == "max_tokens":
            raise ErrorProveedor("la respuesta era demasiado larga y quedó cortada")
        if fin == "refusal":
            raise ErrorProveedor("anthropic se negó a responder esta consulta")
        if fin != "end_turn":
            raise ErrorProveedor("anthropic no completó la respuesta")
        return [b["text"] for b in respuesta["content"] if b["type"] == "text"][-1]


class OpenAI(ProveedorExterno):
    nombre = "openai"
    url = "https://api.openai.com/v1/responses"
    # https://developers.openai.com/api/docs/pricing, consultado el 2026-12-31
    precios = {"gpt-6.3-astra": ("8", "40"), "gpt-6.2-sol": ("2", "10"), "gpt-6.1-terra": ("1", "5"),
               "gpt-6-luna": ("0.10", "0.50")}
    # Puede guardar la entrada en su cache y cobrarla 1,25 veces: se cuenta siempre asi, para no quedar corto.
    recargo_entrada = Decimal("1.25")

    def _cabeceras(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._clave}"}

    def _cuerpo(self, instrucciones: str, datos: str, esquema: dict) -> dict:
        return {"model": self.modelo, "max_output_tokens": MAX_SALIDA_EXTERNA, "reasoning": {"effort": "medium"},
                "store": False,  # que no quede guardada para consultarla despues
                "input": [{"role": "system", "content": instrucciones}, {"role": "user", "content": datos}],
                "text": {"format": {"type": "json_schema", "name": "respuesta", "strict": True,
                                    "schema": esquema}}}

    def _leer_uso(self, uso: dict) -> Uso:
        return Uso(uso["input_tokens"], uso["output_tokens"])

    def _leer_texto(self, respuesta: dict) -> str:
        if respuesta["status"] == "incomplete":
            raise ErrorProveedor("la respuesta quedó incompleta")
        if respuesta["status"] != "completed":
            raise ErrorProveedor("openai no completó la respuesta")
        partes = [p for x in respuesta["output"] if x["type"] == "message" for p in x["content"]]
        if any(p["type"] == "refusal" for p in partes):
            raise ErrorProveedor("openai se negó a responder esta consulta")
        return [p["text"] for p in partes if p["type"] == "output_text"][-1]


EXTERNOS: dict[str, type[ProveedorExterno]] = {c.nombre: c for c in (Anthropic, OpenAI)}
