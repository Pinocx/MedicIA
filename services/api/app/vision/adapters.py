"""Adaptadores de modelos de imagen: uno por modelo, cada uno con su propio preprocesamiento."""
import hashlib
from typing import Protocol

from .contract import Clase, Clasificacion, Imagen, Parecido, Similitud, Tarea, TipoSalida, Vector


class ErrorAdaptador(RuntimeError):
    """Su texto se guarda en el registro: no debe incluir contenido clinico."""


class AdaptadorImagen(Protocol):
    version_preproceso: str

    def motivo_no_disponible(self) -> str | None: ...
    def validar(self, imagen: Imagen, tarea: Tarea) -> None: ...
    def cargar(self) -> None: ...
    def ejecutar(self, imagen: Imagen, tarea: Tarea) -> Vector | Similitud | Clasificacion: ...
    def liberar(self) -> None: ...


class AdaptadorSimulado:
    """Numeros derivados del hash de la imagen. Sirve para probar el circuito: no mira la imagen."""
    version_preproceso = "simulado-1"

    def motivo_no_disponible(self) -> str | None:
        return None

    def validar(self, imagen: Imagen, tarea: Tarea) -> None:
        if not imagen.contenido.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
            raise ErrorAdaptador("el archivo no es PNG ni JPEG")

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


ADAPTADORES: dict[str, type[AdaptadorImagen]] = {"simulado": AdaptadorSimulado}
