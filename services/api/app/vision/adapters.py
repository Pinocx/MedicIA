"""Adaptadores de modelos de imagen: uno por modelo, cada uno con su propio preprocesamiento."""
import base64
import hashlib
import json
import urllib.error
import urllib.request
from typing import Protocol

from pydantic import ValidationError

from .contract import Clase, Clasificacion, Imagen, Parecido, Similitud, Tarea, TipoSalida, Vector

MAX_BYTES = 30_000_000


class ErrorAdaptador(RuntimeError):
    """Su texto se guarda en el registro: no debe incluir contenido clinico."""


class AdaptadorImagen(Protocol):
    version_preproceso: str

    def motivo_no_disponible(self) -> str | None: ...
    def validar(self, imagen: Imagen, tarea: Tarea) -> None: ...
    def cargar(self) -> None: ...
    def ejecutar(self, imagen: Imagen, tarea: Tarea) -> Vector | Similitud | Clasificacion: ...
    def liberar(self) -> None: ...


def _exigir_png_o_jpeg(imagen: Imagen) -> None:
    if not imagen.contenido.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ErrorAdaptador("el archivo no es PNG ni JPEG")


class AdaptadorSimulado:
    """Numeros derivados del hash de la imagen. Sirve para probar el circuito: no mira la imagen."""
    version_preproceso = "simulado-1"

    def motivo_no_disponible(self) -> str | None:
        return None

    def validar(self, imagen: Imagen, tarea: Tarea) -> None:
        _exigir_png_o_jpeg(imagen)

    def cargar(self) -> None:
        pass

    def liberar(self) -> None:
        pass

    def ejecutar(self, imagen: Imagen, tarea: Tarea) -> Vector | Similitud | Clasificacion:
        def numero(clave: str) -> float:  # entre 0 y 1, siempre el mismo
            return hashlib.sha256(f"{imagen.sha256}:{clave}".encode()).digest()[0] / 255

        if tarea.tipo is TipoSalida.CARACTERISTICAS:
            return Vector(valores=tuple(numero(str(i)) for i in range(8)))
        if tarea.tipo is TipoSalida.SIMILITUD:
            return Similitud(valores=tuple(Parecido(texto=t, coseno=2 * numero(t) - 1) for t in tarea.textos))
        p = numero(tarea.objetivo)
        return Clasificacion(objetivo=tarea.objetivo, calibrada=False,
                             clases=(Clase(nombre="a", probabilidad=p), Clase(nombre="b", probabilidad=1 - p)))


class AdaptadorServicio:
    """Modelo real, en el servicio local 'vision' (services/vision). El administra la memoria: guarda un solo modelo."""

    def __init__(self, url: str, modelo: str, version_preproceso: str, checkpoint_sha256: str | None):
        self.url, self.modelo, self.sha256 = url.rstrip("/"), modelo, checkpoint_sha256
        self.version_preproceso = version_preproceso

    def _pedir(self, ruta: str, cuerpo: dict | None = None, espera: int = 180) -> dict:
        req = urllib.request.Request(self.url + ruta, None if cuerpo is None else json.dumps(cuerpo).encode(),
                                     {"Content-Type": "application/json"})
        # Sin proxy: una variable HTTP_PROXY sacaria la imagen del equipo.
        abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        try:
            with abrir(req, timeout=espera) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            try:
                detalle = json.load(exc)["detail"]
            except (ValueError, KeyError, TypeError):
                detalle = None
            # Una lista es un error de validacion y repite lo enviado: no se guarda.
            raise ErrorAdaptador(detalle if isinstance(detalle, str) else f"el servicio respondio {exc.code}") from exc
        except (OSError, ValueError) as exc:
            raise ErrorAdaptador("el servicio de imagen no responde") from exc

    def motivo_no_disponible(self) -> str | None:
        if not self.sha256:
            return "falta el SHA-256 de sus pesos en el registro"
        try:
            estado = self._pedir("/models", espera=5).get(self.modelo)
        except ErrorAdaptador as exc:
            return str(exc)
        if estado is None:
            return "el servicio de imagen no lo conoce"
        if estado["version_preproceso"] != self.version_preproceso:
            return "el servicio de imagen usa otra version de preprocesamiento"
        return f"faltan archivos: {', '.join(estado['faltan'])}" if estado["faltan"] else None

    def validar(self, imagen: Imagen, tarea: Tarea) -> None:
        _exigir_png_o_jpeg(imagen)
        if len(imagen.contenido) > MAX_BYTES:
            raise ErrorAdaptador("la imagen es demasiado grande")

    def cargar(self) -> None:
        pass

    def liberar(self) -> None:
        pass

    def ejecutar(self, imagen: Imagen, tarea: Tarea) -> Vector | Similitud | Clasificacion:
        if tarea.tipo is TipoSalida.CLASIFICACION:
            raise ErrorAdaptador("el servicio de imagen no clasifica")
        r = self._pedir("/infer", {
            "modelo": self.modelo, "checkpoint_sha256": self.sha256, "tipo": tarea.tipo.value,
            "textos": list(tarea.textos), "imagen": base64.b64encode(imagen.contenido).decode()})
        try:
            if r["version_preproceso"] != self.version_preproceso:
                raise ValueError
            if tarea.tipo is TipoSalida.CARACTERISTICAS:
                return Vector(valores=tuple(r["valores"]))
            return Similitud(valores=tuple(Parecido(texto=t, coseno=c)
                                           for t, c in zip(tarea.textos, r["valores"], strict=True)))
        except (KeyError, TypeError, ValueError, ValidationError) as exc:
            raise ErrorAdaptador("respuesta no valida del servicio de imagen") from exc


# Modelo del registro -> version de preprocesamiento que se espera del servicio.
EN_SERVICIO = {"flair": "flair-1", "retfound-cfp": "retfound-1", "retfound-oct": "retfound-1",
               "visionfm-fundus": "visionfm-1", "visionfm-oct": "visionfm-1"}


def crear_adaptadores(url: str, sumas: dict[str, str | None]) -> dict[str, AdaptadorImagen]:
    """'sumas': SHA-256 de los pesos de cada modelo, segun el registro."""
    return {"simulado": AdaptadorSimulado()} | {
        m: AdaptadorServicio(url, m, version, sumas.get(m)) for m, version in EN_SERVICIO.items()}
