"""Deteccion local de posibles datos personales mediante reglas.

Es conservadora: ante la duda, avisa. No reconoce un nombre suelto sin una pista
('Paciente:', 'Sr.', ...), por lo que no sirve para certificar una anonimizacion.
Los resultados indican solo el tipo, nunca el texto encontrado.

Hay dos criterios. `detectar` es para casos: marca cualquier dato personal.
`detectar_en_bibliografia` es para fuentes publicadas: admite los datos de autores
y editoriales, y marca solo los que parecen referirse a un paciente.
"""
import re
import unicodedata
from collections.abc import Iterator

_I = re.IGNORECASE
_NOMBRE = r"[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+"
_MES = r"(?:ene|jan|feb|mar|abr|apr|may|jun|jul|ago|aug|sep|set|oct|nov|dic|dec)[a-z]*"
_FECHA_TEXTO = [
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:de\s+|of\s+)?{_MES}\.?,?\s+(?:del?\s+)?\d{{4}}\b", _I),
    re.compile(rf"\b{_MES}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b", _I),
]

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
        *_FECHA_TEXTO,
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


def _limpiar(texto: str) -> str:
    limpio = unicodedata.normalize("NFKC", texto)
    # Los caracteres invisibles podrian ocultar un dato a las reglas.
    return "".join(c for c in limpio if unicodedata.category(c) != "Cf")


def detectar(texto: str) -> list[str]:
    """Tipos de posibles datos personales presentes en el texto de un caso."""
    limpio = _limpiar(texto)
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


# --- Bibliografia -----------------------------------------------------------

_ID_PACIENTE = (r"(?:dni|nie|pasaporte|passport|c[eé]dula|documento de identidad|"
                r"(?:n[uú]mero de )?historia cl[ií]nica|nhc|mrn|"
                r"(?:medical record|hospital|patient) (?:number|no\.?|id))")

# Delatan por si solos un dato de paciente.
PATRONES_PACIENTE: dict[str, list[re.Pattern]] = {
    "documento": [re.compile(rf"\b{_ID_PACIENTE}\s*(?:n?[.º°#:]*\s*){{0,3}}[A-Z]{{0,3}}-?\d{{3,}}", _I)],
    "fecha": [re.compile(
        r"\b(?:fecha de nacimiento|date of birth|dob)\s*[:.]?\s*\d", _I),
        re.compile(rf"\b(?:nacid[oa] el|born on)\s+(?:\d|{_MES}\s+\d)", _I)],
    "nombre": [
        # Dos palabras con mayuscula: 'Paciente: Varon de 60 anos' no es un nombre.
        re.compile(rf"\b(?:[Pp]aciente|[Pp]atient(?:\s+[Nn]ame)?|[Nn]ombres?|[Aa]pellidos?)"
                   rf"\s*:\s*{_NOMBRE}\s+{_NOMBRE}"),
        re.compile(rf"\b(?:[Pp]aciente\s+(?:llamad[oa]|de nombre)|[Pp]atient,?\s+(?:named|called))\s+{_NOMBRE}"),
        re.compile(r"\b(?:[Pp]aciente|[Pp]atient),?\s+\(?[A-Z]\.\s?[A-Z]\."),
    ],
    "direccion": [re.compile(
        r"\b(?:vive|reside|domiciliad[oa]|lives|resides|residing)\s+(?:en|at|in)\s+(?:la\s+)?"
        r"(?:(?:calle|avenida|av\.|jir[oó]n|jr\.|pasaje)\s|\d+\s+\w+\s+(?:street|st\.|avenue|ave\.|road|rd\.))", _I)],
}

# Solo cuentan justo despues de mencionar al paciente: casi siempre son del autor.
_CONTACTO = [PATRONES["correo"][0], re.compile(r"\b(?:tel[eé]fono|telephone|phone|m[oó]vil)\b\D{0,12}\d(?:[ ().-]{0,2}\d){6,}", _I)]
_TRAS_PACIENTE = re.compile(r"\b(?:patient|paciente)\b[^\n.]{0,80}$", _I)
# Solo cuentan en una frase clinica: fuera de ella suelen ser editoriales.
_FECHAS = [
    *_FECHA_TEXTO,
    re.compile(r"\b(?:0?[1-9]|[12]\d|3[01])([/.-])(?:0?[1-9]|[12]\d|3[01])\1(?:19|20)\d{2}\b"),
    re.compile(r"\b(?:19|20)\d{2}([/.-])(?:0?[1-9]|1[0-2])\1(?:0?[1-9]|[12]\d|3[01])\b"),
]
_TRATAMIENTO = [re.compile(rf"\b(?:Mr|Mrs|Ms|Miss|Sr|Sra|Srta)\b\.?\s*{_NOMBRE}")]
_EN_FRASE_CLINICA = {"fecha": _FECHAS, "nombre": _TRATAMIENTO}

# En singular: 'patients' suele hablar de un grupo.
_CLINICA = re.compile(
    r"\b(?:patient|paciente|he|she|presented|admitted|underwent|discharged|hospitali[sz]ed|"
    r"taken on|tomad[oa] el|"
    r"acudi[oó]|ingres[oó]|consult[oó]|fue (?:operad|intervenid|dad)[oa])\b", _I)
_EDITORIAL = re.compile(
    r"\b(?:received|revised|accepted|published|available|accessed|cited|review (?:began|ended)|"
    r"recibido|aceptado|publicado|consultado|correspond\w*|e-?mail)\b[^.;]{0,30}$"
    r"|\b(?:how to cite|c[oó]mo citar)\b.{0,300}$", _I | re.DOTALL)
_FIN_DE_FRASE = re.compile(
    r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSr\.)(?<!\bSra\.)(?<!\bSrta\.)(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ])")


def detectar_en_bibliografia(texto: str) -> list[str]:
    """Tipos de datos que parecen de un paciente en una pagina publicada."""
    limpio = _limpiar(texto)
    tipos = {t for t, ps in PATRONES_PACIENTE.items() if any(p.search(limpio) for p in ps)}
    if any(_TRAS_PACIENTE.search(limpio[:m.start()]) for p in _CONTACTO for m in p.finditer(limpio)):
        tipos.add("contacto")
    for frase in _FIN_DE_FRASE.split(limpio):
        if not _CLINICA.search(frase):
            continue
        for tipo, patrones in _EN_FRASE_CLINICA.items():
            if any(not _EDITORIAL.search(frase[:m.start()]) for p in patrones for m in p.finditer(frase)):
                tipos.add(tipo)
    return sorted(tipos)
