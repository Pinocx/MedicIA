"""Politica de datos del gateway (MIA-13). Lo que no se permite expresamente, se bloquea."""
from enum import Enum


class TipoDato(str, Enum):
    CASO_SINTETICO = "caso_sintetico"
    CASO_REAL = "caso_real"
    IMAGEN_SINTETICA = "imagen_sintetica"
    IMAGEN_REAL = "imagen_real"
    BIBLIOGRAFIA_SINTETICA = "bibliografia_sintetica"
    BIBLIOGRAFIA_REAL = "bibliografia_real"


_SIEMPRE = {TipoDato.CASO_SINTETICO, TipoDato.IMAGEN_SINTETICA, TipoDato.BIBLIOGRAFIA_SINTETICA}


def motivo_de_bloqueo(tipos: set[TipoDato], es_local: bool, bibliography_processing: str) -> str | None:
    """None si el envio esta permitido. Basta un dato no permitido para bloquearlo entero."""
    for tipo in sorted(tipos, key=str):
        if tipo in _SIEMPRE:
            continue
        if tipo is TipoDato.BIBLIOGRAFIA_REAL:
            if es_local or bibliography_processing == "external_allowed":
                continue
            return "bibliografia_real no puede salir del equipo (ADR-0002)"
        if tipo in {TipoDato.CASO_REAL, TipoDato.IMAGEN_REAL}:
            return f"{tipo.value} no esta permitido (ADR-0002)"
        return "tipo de dato no reconocido"
    return None
