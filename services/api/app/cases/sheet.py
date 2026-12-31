"""Lee una hoja clinica en PDF y propone los valores del formulario. Sin IA y sin guardar nada.

Reconoce rotulos ('Motivo de consulta:', 'PIO OD:'). No adivina: lo que no reconoce, o no dice de que
ojo es, se devuelve aparte para que el medico lo vea. El diagnostico y el plan no se cargan.
"""
import re
import unicodedata

import pypdfium2 as pdfium
from pydantic import BaseModel, ValidationError

from ..privacy.pii import detectar
from ..search.pages import _turno
from .schema import DatosClinicos

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGINAS = 5
MAX_LETRAS = 20_000
RENGLON_LARGO = 60  # desde aqui, el renglon siguiente puede ser su continuacion

ROTULOS = {
    "edad": ["edad"],
    "sexo": ["sexo", "genero"],
    "motivo_consulta": ["motivo de consulta", "motivo de la consulta", "motivo", "mc"],
    "sintomas": ["sintomas", "sintoma"],
    "evolucion": ["evolucion", "enfermedad actual", "historia de la enfermedad"],
    "antecedentes": ["antecedentes personales", "antecedentes patologicos", "antecedentes"],
    "antecedentes_familiares": ["antecedentes familiares"],
    "alergias": ["alergias", "alergia"],
    "medicacion": ["medicacion actual", "medicacion", "medicamentos", "tratamiento actual"],
    "agudeza_visual": ["agudeza visual", "av"],
    "presion_intraocular_mmHg": ["presion intraocular", "tension ocular", "presion ocular", "presion", "pio"],
    "excavacion_papilar": ["excavacion papilar", "excavacion", "relacion copa/disco", "relacion copa disco", "c/d"],
    "segmento_anterior": ["segmento anterior", "biomicroscopia", "bmc"],
    "fondo_de_ojo": ["fondo de ojo", "fondo", "fo"],
    "gonioscopia": ["gonioscopia"],
    "estudios": ["estudios complementarios", "examenes complementarios", "pruebas complementarias", "estudios"],
    "excluido": ["diagnostico confirmado", "diagnostico presuntivo", "diagnostico diferencial", "diagnosticos",
                 "diagnostico", "impresion diagnostica", "juicio clinico", "dx", "plan de tratamiento", "plan",
                 "tratamiento", "conducta"],
}
A_LA_VISTA = {"edad": "Edad", "edad_rango": "Edad", "sexo": "Sexo", "agudeza_visual": "Agudeza visual",
              "presion_intraocular_mmHg": "Presión intraocular", "excavacion_papilar": "Excavación papilar",
              "segmento_anterior": "Segmento anterior", "fondo_de_ojo": "Fondo de ojo"}
CAMPO = {r: c for c, rs in ROTULOS.items() for r in rs}
LISTAS = {"sintomas", "antecedentes", "antecedentes_familiares", "alergias", "medicacion", "estudios"}
POR_OJO = {"agudeza_visual", "presion_intraocular_mmHg", "excavacion_papilar", "segmento_anterior", "fondo_de_ojo"}
MAXIMO = {"presion_intraocular_mmHg": 100, "excavacion_papilar": 1}
OJOS = {"od": ("OD",), "ojo derecho": ("OD",), "oi": ("OI",), "ojo izquierdo": ("OI",),
        "ao": ("OD", "OI"), "ambos ojos": ("OD", "OI")}

_OJO = r"(?:ojo derecho|ojo izquierdo|ambos ojos|od|oi|ao)"
_NOMBRES = "|".join(re.escape(r) for r in sorted(CAMPO, key=len, reverse=True))
_NOTA = r"(?:\s*\((?!od\)|oi\)|ao\))[^)]*\))?"  # '(mmHg)'
_ROTULO = re.compile(rf"\s*({_NOMBRES}){_NOTA}(?:\s*\(?({_OJO})\b\)?)?{_NOTA}\s*(?::|$)")
_SIN_DOS_PUNTOS = re.compile(rf"\s*({'|'.join(re.escape(r) for r in sorted(CAMPO, key=len, reverse=True) if CAMPO[r] in POR_OJO)})"
                             rf"\s+({_OJO})\b\s*[:=]?")
# Fila de una tabla: 'Agudeza visual 20/40 20/30'.
_FILA = re.compile(rf"\s*({'|'.join(re.escape(r) for r in sorted(CAMPO, key=len, reverse=True) if CAMPO[r] in POR_OJO)})\b{_NOTA}\s+")
_CABECERA = re.compile(r"[\s|]*(?:ojo\s+)?(derecho|izquierdo|od|oi)\b[\s|()]*(?:od|oi)?[\s|()]*(?:ojo\s+)?(derecho|izquierdo|od|oi)\b[\s|()]*(?:od|oi)?[\s|()]*")
_VALOR_DE_TABLA = r"\d{1,3}(?:[.,/]\d+)?"
_EN_LA_LINEA = re.compile(r"(?<=\S)\s+(?=(?:edad|sexo|genero)\s*:)")
_OTRO_ROTULO = re.compile(r"\s*[^\W\d][\w /.()-]{1,40}:")
_EMPIEZA_CON_OJO = re.compile(rf"\s*{_OJO}\b")
# En un texto, 'mayor que en OI' no abre otro ojo: solo al empezar, tras ';' o salto de linea, o con ':'.
_OJO_EN_TEXTO = re.compile(rf"(?:(?:^|[;\n])\s*[-•*]?\s*({_OJO})\b\s*[:=]?|\b({_OJO})\s*[:=])")
_OJO_EN_MEDIDA = re.compile(rf"\b({_OJO})\b\s*[:=]?")
_VINETA = re.compile(r"^\s*[-•*·]\s+")
_TITULO = re.compile(r"\s*(?:hoja clinica.*|examen(?: oftalmologico)?:?|datos del caso|pagina \d+(?: de \d+)?|caso inventado.*)\s*")


class HojaNoLegible(ValueError):
    pass


class Hoja(BaseModel):
    campos: dict[str, str]  # nombre del campo del formulario y su texto
    no_cargado: list[str]   # lo que hay que revisar a mano
    avisos: list[str]


def _simple(texto: str) -> str:
    """Minusculas sin tildes, con el mismo largo: las posiciones sirven en el original."""
    return "".join((unicodedata.normalize("NFD", c)[0].lower() or c)[0] for c in texto)


def extraer_texto(pdf: bytes) -> tuple[str, bool]:
    """Texto del PDF y si tiene campos rellenables, cuyo contenido no se lee."""
    with _turno:
        try:
            doc = pdfium.PdfDocument(pdf)
        except pdfium.PdfiumError:
            raise HojaNoLegible("El archivo no es un PDF válido o tiene contraseña") from None
        try:
            if len(doc) > MAX_PAGINAS:
                raise HojaNoLegible(f"La hoja tiene más de {MAX_PAGINAS} páginas")
            texto = "\n".join(p.get_textpage().get_text_range() for p in doc)
            rellenable = bool(doc.get_formtype())
        except pdfium.PdfiumError:
            raise HojaNoLegible("No se pudo leer el PDF") from None
        finally:
            doc.close()
    texto = unicodedata.normalize("NFC", texto.replace("\r\n", "\n").replace("\r", "\n"))
    if len(texto) > MAX_LETRAS:
        raise HojaNoLegible("La hoja tiene demasiado texto")
    if not texto.strip():
        raise HojaNoLegible("El PDF no tiene texto: puede ser una foto o un escaneo, y esos no se leen todavía")
    return texto, rellenable


def _partir(texto: str) -> list[str]:
    """Lineas, separando 'Edad: 67 Sexo: F' en dos."""
    lineas = []
    for linea in texto.split("\n"):
        cortes = [m.end() for m in _EN_LA_LINEA.finditer(_simple(linea))]
        lineas += [linea[a:b].strip() for a, b in zip([0, *cortes], [*cortes, len(linea)])]
    return lineas


def _cabecera(simple: str) -> tuple[str, str] | None:
    """Orden de los ojos en las columnas, si la linea es el encabezado de una tabla."""
    m = _CABECERA.fullmatch(simple)
    if not m:
        return None
    a, b = ("OD" if x in {"derecho", "od"} else "OI" for x in m.groups())
    return (a, b) if a != b else None


def _entradas(texto: str) -> tuple[list[tuple[str, str | None, list[str], tuple[str, str] | None]], list[str]]:
    """Reparte las lineas bajo su rotulo: (campo, ojo del rotulo, lineas, columnas de la tabla)."""
    entradas: list[tuple[str, str | None, list[str], tuple[str, str] | None]] = []
    columnas: tuple[str, str] | None = None
    sueltas: list[str] = []
    actual: list[str] | None = None
    campo = ""
    for linea in _partir(texto):
        s = _simple(linea)
        if not s.strip() or _TITULO.fullmatch(s):
            continue
        if c := _cabecera(s):
            columnas, actual = c, None
            continue
        if m := _ROTULO.match(s) or _SIN_DOS_PUNTOS.match(s) or (
                _FILA.match(s) if columnas or linea.lstrip()[:1].isupper() else None):
            campo, actual = CAMPO[m[1]], [linea[m.end():].strip()]
            entradas.append((campo, m[2] if m.re is not _FILA else None, actual, columnas))
            if campo not in POR_OJO:
                columnas = None  # la tabla termino
        elif actual is not None and (campo in {"estudios", "excluido"} or not _OTRO_ROTULO.match(s)
                                     or (campo in POR_OJO and _EMPIEZA_CON_OJO.match(s))):
            actual.append(linea.strip())
        else:
            actual = None  # un rotulo desconocido: lo que sigue tampoco es del campo anterior
            sueltas.append(linea.strip())
    return entradas, sueltas


def _lista(lineas: list[str]) -> list[str]:
    if any(_VINETA.match(x) for x in lineas) or any(";" in x for x in lineas):
        texto = "\n".join(lineas)
        partes = re.split(r";|\n(?=\s*[-•*·]\s)|^(?=\s*[-•*·]\s)", texto)
        lineas = [" ".join(p.split("\n")) for p in partes]
    else:
        unidas: list[str] = []
        for i, x in enumerate(lineas):
            if i and len(lineas[i - 1]) >= RENGLON_LARGO and x[:1].islower():
                unidas[-1] += f" {x}"
            else:
                unidas.append(x)
        lineas = unidas
    return [x for y in lineas if (x := _VINETA.sub("", y).strip(" .;"))]


def _edad(texto: str) -> str | None:
    if re.match(r"\s*90\s*\+", texto):
        return "90+"
    m = re.fullmatch(r"\s*(\d{1,3})(?:\s*(?:-|a)\s*(\d{1,3}))?\s*(?:anos)?[\s.]*", _simple(texto))
    if not m or int(m[1]) > 120 or (m[2] and int(m[2]) // 10 != int(m[1]) // 10):
        return None
    d = int(m[1]) // 10 * 10
    return "90+" if d >= 90 else f"{d}-{d + 9}"  # nunca la edad exacta


def _sexo(texto: str) -> str | None:
    s = _simple(texto).strip(" .")
    for valor, nombres in {"F": ("f", "femenino", "mujer"), "M": ("m", "masculino", "varon", "hombre"),
                           "otro": ("otro",), "desconocido": ("no consta", "desconocido")}.items():
        if s in nombres:
            return valor
    return None


def _medida(texto: str, maximo: float) -> str | None:
    """Solo un numero exacto: '<21' o '18-20' no se interpretan."""
    m = re.fullmatch(r"(\d{1,3}(?:[.,]\d+)?)\s*(?:mm\s*(?:de\s*)?hg)?", _simple(texto).strip(" .,;/|"))
    if not m or float(m[1].replace(",", ".")) > maximo:
        return None
    return m[1].replace(",", ".")


def _por_ojo(campo: str, texto: str) -> list[tuple[str, str]] | None:
    """Pares (ojo, texto), o None si alguna parte no dice de que ojo es."""
    patron = _OJO_EN_TEXTO if campo in {"segmento_anterior", "fondo_de_ojo"} else _OJO_EN_MEDIDA
    marcas = list(patron.finditer(_simple(texto)))
    if not marcas or texto[:marcas[0].start()].strip(" .,;/|\n"):
        return None
    pares = []
    for m, fin in zip(marcas, [*(x.start() for x in marcas[1:]), len(texto)]):
        nombre = next(g for g in m.groups() if g)
        valor = " ".join(texto[m.end():fin].split()).strip(" ,;/|")
        pares += [(ojo, valor) for ojo in OJOS[nombre] if valor]
    return pares


def _ojo_dudoso(ojo: str | None, lineas: list[str]) -> bool:
    """Un renglon que empieza con 'OI' puede cambiar de ojo o ser la continuacion de 'mayor que en'."""
    for anterior, x in zip(lineas, lineas[1:]):
        if _EMPIEZA_CON_OJO.match(_simple(x)) and (
                ojo or (len(anterior) >= RENGLON_LARGO and not re.match(rf"\s*{_OJO}\s*[:=]", _simple(x)))):
            return True
    return False


def interpretar(texto: str) -> Hoja:
    entradas, no_cargado = _entradas(texto)
    valores: dict[str, list[str]] = {}
    avisos: list[str] = []
    for campo, ojo, lineas, columnas in entradas:
        entero = "\n".join(lineas).strip()
        plano = " ".join(entero.split())
        nombre = A_LA_VISTA.get(campo, campo)
        if not plano:
            continue
        if campo == "excluido":
            aviso = "La hoja traía un diagnóstico o un plan. No se cargó, para no influir en la consulta."
            if aviso not in avisos:
                avisos.append(aviso)
        elif campo in POR_OJO:
            if _ojo_dudoso(ojo, lineas):
                pares = None
            else:
                pares = [(o, plano) for o in OJOS[ojo]] if ojo else _por_ojo(campo, entero)
            if pares is None and columnas and campo in {*MAXIMO, "agudeza_visual"} and (
                    m := re.fullmatch(rf"({_VALOR_DE_TABLA})\s+({_VALOR_DE_TABLA})", plano)):
                pares = list(zip(columnas, m.groups()))
            if pares is None:
                no_cargado.append(f"{nombre}: {plano} (no queda claro de qué ojo es)")
            for o, v in pares or []:
                if campo in MAXIMO and (numero := _medida(v, MAXIMO[campo])) is None:
                    no_cargado.append(f"{nombre} {o}: {v} (no es un número admitido)")
                else:
                    valores.setdefault(f"{campo}.{o}", []).append(numero if campo in MAXIMO else v)
        elif campo in LISTAS:
            prefijo = {"antecedentes_familiares": "Familiar: ", "alergias": "Alergia: "}.get(campo, "")
            destino = "antecedentes" if prefijo else campo
            valores.setdefault(destino, []).extend(prefijo + x for x in _lista(lineas))
        elif campo in {"edad", "sexo"}:
            if v := (_edad if campo == "edad" else _sexo)(plano):
                valores.setdefault("edad_rango" if campo == "edad" else campo, []).append(v)
            else:
                no_cargado.append(f"{nombre}: {plano}")
        else:
            valores.setdefault(campo, []).append(plano)

    campos = {}
    for k, v in valores.items():
        base = k.split(".")[0]
        if base in LISTAS:
            campos[k] = "\n".join(v)
        elif len(set(v)) > 1 and (base in MAXIMO or base in {"edad_rango", "sexo", "agudeza_visual"}):
            no_cargado.append(f"{' '.join([A_LA_VISTA[base], *k.split('.')[1:]])}: la hoja da valores distintos ({' y '.join(v)})")
        else:
            campos[k] = " ".join(dict.fromkeys(v))
    return Hoja(campos=campos, no_cargado=no_cargado, avisos=avisos)


def leer_hoja(pdf: bytes) -> Hoja:
    """Lanza HojaNoLegible; su mensaje nunca incluye el contenido de la hoja."""
    texto, rellenable = extraer_texto(pdf)
    if tipos := detectar(texto):
        raise HojaNoLegible(f"La hoja tiene posibles datos personales ({', '.join(t.replace('_', ' ') for t in tipos)}). "
                            "No se cargó nada: solo se admiten casos inventados")
    hoja = interpretar(texto)
    if rellenable:
        hoja.avisos.append("El PDF tiene campos rellenables y su contenido no se lee. Imprimilo a PDF y volvé a cargarlo.")
    if not hoja.campos:
        hoja.avisos.append("No se reconoció ningún dato: revisá que la hoja use rótulos como «Motivo de consulta:».")
    return hoja


def datos_de_hoja(hoja: Hoja) -> DatosClinicos:
    """Para usar la hoja sin pasar por el formulario. No completa lo que falta."""
    if faltan := [n for c, n in (("edad_rango", "la edad"), ("motivo_consulta", "el motivo de consulta")) if c not in hoja.campos]:
        raise HojaNoLegible(f"No se encontró en la hoja: {' ni '.join(faltan)}")
    datos: dict = {"sexo": "desconocido", "examen": {}}
    for campo, v in hoja.campos.items():
        base, _, ojo = campo.partition(".")
        if ojo:
            datos["examen"].setdefault(base, {})[ojo] = float(v) if base in MAXIMO else v
        elif base == "gonioscopia":
            datos["examen"][base] = v
        else:
            datos[base] = v.split("\n") if base in LISTAS else v
    try:
        return DatosClinicos(**datos)
    except ValidationError:
        raise HojaNoLegible("La hoja tiene un dato fuera de los límites admitidos") from None
