"""Deteccion local de posibles datos personales mediante reglas.

Es conservadora: ante la duda, avisa. No reconoce un nombre suelto sin una pista
('Paciente:', 'Sr.', ...), por lo que no sirve para certificar una anonimizacion.
Los resultados indican solo el tipo, nunca el texto encontrado.
"""
import re
import unicodedata
from collections.abc import Iterator

_I = re.IGNORECASE
_NOMBRE = r"[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+"
_MES = r"(?:ene|feb|mar|abr|may|jun|jul|ago|sep|set|oct|nov|dic)[a-z]*"

PATRONES: dict[str, list[re.Pattern]] = {
    "correo": [re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")],
    "url": [re.compile(r"\b(?:https?://|www\.)\S+", _I)],
    # Siete o mas digitos, con separadores: telefonos y documentos.
    "numero_largo": [re.compile(r"\d(?:[ ().-]{0,2}\d){6,}")],
    "documento": [re.compile(
        r"\b(?:dni|nie|pasaporte|c[eé]dula|documento de identidad|historia cl[ií]nica|n?hc)\b"
        r"[^\d\n]{0,15}\d{3,}", _I)],
    "fecha": [
        re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-](?:\d{4}|\d{2})\b"),
        re.compile(r"\b\d{4}[/.-]\d{1,2}[/.-]\d{1,2}\b"),
        re.compile(rf"\b\d{{1,2}}\s+(?:de\s+)?{_MES}\.?\s+(?:del?\s+)?\d{{4}}\b", _I),
        re.compile(r"\b(?:fecha de nacimiento|nacid[oa] el)\b", _I),
    ],
    "direccion": [
        re.compile(r"\b(?:direcci[oó]n|domicilio)\s*:\s*\S", _I),
        re.compile(r"\b(?:calle|avenida|jir[oó]n|pasaje)\s+[^\n,;]{0,40}?\d", _I),
        # Con mayuscula inicial, para no confundir 'AV.' (agudeza visual) con 'Av.'.
        re.compile(rf"\b(?:Av|Jr|Urb)\.\s*{_NOMBRE}"),
    ],
    "nombre": [
        re.compile(r"\b(?:paciente|nombres?|apellidos?)\s*:\s*\S", _I),
        re.compile(rf"\b(?:[Pp]aciente|[Ll]lamad[oa])\s+{_NOMBRE}"),
        re.compile(rf"\b(?:Sr|Sra|Srta|Dr|Dra)\b\.?\s*{_NOMBRE}"),
        re.compile(rf"\b(?:[Dd]on|[Dd]oña)\s+{_NOMBRE}"),
    ],
}


def detectar(texto: str) -> list[str]:
    """Tipos de posibles datos personales presentes en el texto."""
    limpio = unicodedata.normalize("NFKC", texto)
    # Los caracteres invisibles podrian ocultar un dato a las reglas.
    limpio = "".join(c for c in limpio if unicodedata.category(c) != "Cf")
    return sorted(t for t, ps in PATRONES.items() if any(p.search(limpio) for p in ps))


def _textos(valor, ruta: str) -> Iterator[tuple[str, str]]:
    if isinstance(valor, str):
        yield ruta, valor
    elif isinstance(valor, dict):
        for k, v in valor.items():
            yield from _textos(v, f"{ruta}.{k}" if ruta else str(k))
    elif isinstance(valor, list):
        for i, v in enumerate(valor):
            yield from _textos(v, f"{ruta}[{i}]")


def detectar_en_datos(datos: dict) -> list[str]:
    """Recorre todos los textos y devuelve 'campo: tipos', sin mostrar el contenido."""
    return [f"{ruta}: {', '.join(tipos)}"
            for ruta, texto in _textos(datos, "") if (tipos := detectar(texto))]
