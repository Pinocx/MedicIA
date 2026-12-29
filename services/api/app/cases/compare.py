"""Similitud entre dos cuadros clinicos (MIA-11, ADR-0006 propuesto).

Solo recibe DatosClinicos: el diagnostico, el plan y el resultado no participan.
La puntuacion ordena casos; no es una probabilidad de enfermedad y no se muestra.
"""
import math
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field

from .schema import DatosClinicos

# Valores provisionales: falta el criterio de un oftalmologo (D-03).
PESO_TEXTO = 1.0
PESO_SI_NORMAL = 0.2  # que dos pacientes tengan un valor normal dice poco
COSENO_MIN, COSENO_MAX = 0.4, 0.8  # rango observado entre textos clinicos
UMBRAL = 0.6  # por debajo, el caso no se considera similar


def agudeza_logmar(texto: str | None) -> float | None:
    """logMAR (0 = 20/20; mas alto es peor). None si no se reconoce: nunca se adivina."""
    t = (texto or "").strip().lower()
    if m := re.match(r"(20|6)/(\d{1,4})(?!\d)", t):
        return math.log10(int(m[2]) / int(m[1])) if int(m[2]) else None
    if m := re.fullmatch(r"([01])[.,](\d{1,2})", t):
        v = float(f"{m[1]}.{m[2]}")
        return -math.log10(v) if v else None
    if re.match(r"(no percibe|no percepci[oó]n|sin percepci[oó]n)", t):
        return 3.0
    for clave, valor in (("dedos", 1.9), ("manos", 2.3), ("luz", 2.7)):
        if clave in t:
            return valor
    return None


def edad_media(rango: str) -> float:
    return 92.0 if rango == "90+" else sum(map(int, rango.split("-"))) / 2


def _peor_ojo(par, leer: Callable = lambda x: x) -> float | None:
    """El ojo mas afectado: asi no importa en que lado este la lesion."""
    valores = [leer(x) for x in (par.OD, par.OI)] if par else []
    return max((v for v in valores if v is not None), default=None)


@dataclass(frozen=True)
class Medida:
    nombre: str
    peso: float
    escala: float  # diferencia a partir de la cual no se parecen en nada
    alterada: Callable[[float], bool]
    valor: Callable[[DatosClinicos], float | None]
    original: Callable[[DatosClinicos], object]


MEDIDAS = (
    Medida("presión intraocular (mmHg)", 0.6, 10, lambda x: x > 21,
           lambda d: _peor_ojo(d.examen.presion_intraocular_mmHg), lambda d: d.examen.presion_intraocular_mmHg),
    Medida("excavación papilar", 0.6, 0.4, lambda x: x >= 0.6,
           lambda d: _peor_ojo(d.examen.excavacion_papilar), lambda d: d.examen.excavacion_papilar),
    Medida("agudeza visual", 0.4, 1.0, lambda x: x >= 0.3,  # 20/40 o peor
           lambda d: _peor_ojo(d.examen.agudeza_visual, agudeza_logmar), lambda d: d.examen.agudeza_visual),
)
PESO_EDAD, ESCALA_EDAD = 0.2, 40


def _parecido(a: float, b: float, escala: float) -> float:
    return max(0.0, 1 - abs(a - b) / escala)


def puntuar(coseno: float, a: DatosClinicos, b: DatosClinicos) -> float:
    """Media ponderada del texto y de las medidas que constan en los dos casos."""
    texto = min(1.0, max(0.0, (coseno - COSENO_MIN) / (COSENO_MAX - COSENO_MIN)))
    partes = [(PESO_TEXTO, texto),
              (PESO_EDAD, _parecido(edad_media(a.edad_rango), edad_media(b.edad_rango), ESCALA_EDAD))]
    for m in MEDIDAS:
        x, y = m.valor(a), m.valor(b)
        if x is not None and y is not None:
            peso = m.peso * (1 if m.alterada(x) or m.alterada(y) else PESO_SI_NORMAL)
            partes.append((peso, _parecido(x, y, m.escala)))
    return sum(p * s for p, s in partes) / sum(p for p, _ in partes)


def _ojos(par) -> str | None:
    partes = [f"{ojo}: {v}" for ojo in ("OD", "OI") if par and (v := getattr(par, ojo)) is not None]
    return "; ".join(partes) or None


def texto_clinico(d: DatosClinicos) -> str:
    """Texto para el modelo. Las medidas van aparte y no se repiten aqui."""
    e = d.examen
    lineas = [d.motivo_consulta, *d.sintomas, d.evolucion, *d.antecedentes,
              *(f"Antecedente familiar: {x}" for x in d.antecedentes_familiares), e.gonioscopia]
    for par in (e.segmento_anterior, e.fondo_de_ojo):
        lineas += [par.OD, par.OI] if par else []
    return "\n".join(dict.fromkeys(x for x in (*lineas, *d.estudios) if x))


@dataclass(frozen=True)
class Par:
    campo: str
    consulta: str | None  # None = no consta; no significa que este ausente
    caso: str | None


@dataclass
class Comparacion:
    coincidencias: list[Par] = field(default_factory=list)
    diferencias: list[Par] = field(default_factory=list)
    sin_datos: list[Par] = field(default_factory=list)    # medidas que faltan en alguno
    texto_libre: list[Par] = field(default_factory=list)  # el sistema no lo interpreta


VACIAS = {"de", "del", "la", "el", "en", "un", "una", "los", "las", "y", "con", "al", "a", "por"}
NEGACIONES = {"sin", "no", "niega", "ningun", "ninguna", "nunca", "descarta", "descartado", "ausencia"}


def _palabras(t: str) -> set[str]:
    plano = "".join(c for c in unicodedata.normalize("NFKD", t.casefold()) if not unicodedata.combining(c))
    return set(re.findall(r"\w+", plano)) - VACIAS


def mismo_dato(a: str, b: str) -> bool:
    """Prudente: ante la duda no hay coincidencia. 'sin X' nunca coincide con 'X'."""
    x, y = _palabras(a), _palabras(b)
    if x & NEGACIONES != y & NEGACIONES:
        return False
    return bool(x) and 2 * len(x & y) > max(len(x), len(y))


def comparar(a: DatosClinicos, b: DatosClinicos) -> Comparacion:
    r = Comparacion()
    cerca = abs(edad_media(a.edad_rango) - edad_media(b.edad_rango)) <= 10
    (r.coincidencias if cerca else r.diferencias).append(Par("edad", a.edad_rango, b.edad_rango))
    sexos = Par("sexo", a.sexo.value, b.sexo.value)
    if "desconocido" in (sexos.consulta, sexos.caso):
        r.sin_datos.append(sexos)
    else:
        (r.coincidencias if a.sexo == b.sexo else r.diferencias).append(sexos)

    for m in MEDIDAS:
        par = Par(m.nombre, _ojos(m.original(a)), _ojos(m.original(b)))
        x, y = m.valor(a), m.valor(b)
        if x is None or y is None:
            if par.consulta or par.caso:
                r.sin_datos.append(par)
        elif m.alterada(x) == m.alterada(y) and _parecido(x, y, m.escala) >= 0.6:
            r.coincidencias.append(par)
        else:
            r.diferencias.append(par)

    for nombre, la, lb in (("síntoma", a.sintomas, b.sintomas), ("antecedente", a.antecedentes, b.antecedentes),
                           ("antecedente familiar", a.antecedentes_familiares, b.antecedentes_familiares),
                           ("medicación", a.medicacion, b.medicacion)):
        quedan = list(lb)
        for x in la:
            igual = next((y for y in quedan if mismo_dato(x, y)), None)
            if igual is None:
                r.diferencias.append(Par(nombre, x, None))
            else:
                quedan.remove(igual)
                r.coincidencias.append(Par(nombre, x, igual))
        r.diferencias += [Par(nombre, None, y) for y in quedan]

    for nombre, leer in (("motivo de consulta", lambda d: d.motivo_consulta), ("evolución", lambda d: d.evolucion),
                         ("gonioscopia", lambda d: d.examen.gonioscopia),
                         ("segmento anterior", lambda d: _ojos(d.examen.segmento_anterior)),
                         ("fondo de ojo", lambda d: _ojos(d.examen.fondo_de_ojo)),
                         ("estudios", lambda d: "; ".join(d.estudios) or None)):
        x, y = leer(a), leer(b)
        if x or y:
            r.texto_libre.append(Par(nombre, x, y))
    return r
