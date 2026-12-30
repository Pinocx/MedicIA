"""Etapa 01 / paso 5: divide el texto en secciones y fragmentos (MIA-05).

Las secciones salen de los marcadores del PDF o, si no sirven, de encabezados
habituales en articulos ('Introduction', 'Discusion'...). Lo que no tiene una
seccion reconocida queda en la raiz, que es el propio documento: no se inventa.

Solo procesa documentos sin posibles datos de pacientes (pii_status = 'clean').

Uso (dentro del contenedor):
    python -m app.ingest.chunk --dry-run
    python -m app.ingest.chunk
    python -m app.ingest.chunk --force
"""
import argparse
import re
import tempfile
import unicodedata
import uuid
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import psycopg
from pypdf import PdfReader

from ..config import get_settings
from ..db import get_conn
from ..storage import get_client
from .extract import DERECHOS_CONFIRMADOS, limpiar
from .review import excluidas

MAX_CARACTERES = 1200
MAX_SOLAPE = 200  # la ultima frase se repite en el fragmento siguiente si es corta

ENCABEZADOS = {
    "abstract", "summary", "introduction", "background", "casereport", "casepresentation",
    "casedescription", "methods", "materialsandmethods", "results", "discussion", "conclusion",
    "conclusions", "discussionandconclusions", "discussionandconclusion", "references",
    "acknowledgements", "acknowledgments", "additionalinformation", "disclosures",
    "resumen", "introduccion", "antecedentes", "casoclinico", "presentaciondelcaso", "metodos",
    "materialesymetodos", "resultados", "discusion", "conclusiones", "referencias", "bibliografia",
}


@dataclass(frozen=True)
class Titulo:
    nivel: int  # desde 1
    texto: str
    pagina: int


@dataclass(frozen=True)
class Seccion:
    nivel: int
    titulo: str
    pagina: int
    origen: str
    padre: int | None  # posicion en la lista
    inicio: int        # primera linea del cuerpo
    fin: int


@dataclass(frozen=True)
class Fragmento:
    seccion: int
    pagina_inicio: int
    pagina_fin: int
    texto: str


def clave(texto: str) -> str:
    """Solo letras y cifras, sin acentos: para comparar titulos pese al formato."""
    plano = unicodedata.normalize("NFKD", texto).casefold()
    return "".join(c for c in plano if c.isalnum())


def _sin_numero(k: str) -> str:
    return k.lstrip("0123456789")


# --- Titulos ---------------------------------------------------------------

def filtrar_marcadores(titulos: list[Titulo]) -> list[Titulo]:
    """Descarta marcadores sin informacion: numeros de pagina o nombres de archivo."""
    utiles = [t for t in titulos
              if sum(c.isalpha() for c in t.texto) >= 3
              and not re.search(r"\.(?:pdf|jpe?g|png|tiff?|gif|bmp)$", t.texto, re.I)]
    return utiles if len(utiles) >= 2 else []


def leer_marcadores(path: Path) -> list[Titulo]:
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        reader.decrypt("")
    titulos: list[Titulo] = []
    rotos: list[str] = []

    def recorrer(items, nivel: int) -> None:
        for item in items:
            if isinstance(item, list):
                recorrer(item, nivel + 1)
                continue
            numero = reader.get_destination_page_number(item)
            texto = " ".join(limpiar(str(item.title or "")).split())
            if numero is None or numero < 0:
                rotos.append(texto)
            elif texto:
                titulos.append(Titulo(nivel, texto, numero + 1))

    try:
        recorrer(reader.outline, 1)
    except Exception:  # noqa: BLE001  marcadores danados: se usan los encabezados
        return []
    # Si parte de los destinos esta rota, el resto tampoco es fiable.
    return [] if rotos else filtrar_marcadores(titulos)


# --- Secciones -------------------------------------------------------------

def _buscar(lineas: list[tuple[int, str]], titulo: Titulo, desde: int) -> tuple[int, int] | None:
    """Primera linea del titulo y del cuerpo, dentro de su pagina.

    El titulo puede partirse en varias lineas o ir pegado al texto ('Background: ...');
    en ese caso la linea entera forma parte del cuerpo.
    """
    buscado = clave(titulo.texto)
    if not buscado:
        return None
    for i in range(desde, len(lineas)):
        if lineas[i][0] < titulo.pagina:
            continue
        if lineas[i][0] > titulo.pagina:
            break
        antes, dos_puntos, despues = lineas[i][1].partition(":")
        if dos_puntos and despues.strip() and clave(antes) == buscado:
            return i, i
        acumulado = ""
        for j in range(i, min(i + 6, len(lineas))):
            acumulado += clave(lineas[j][1])
            if acumulado and (acumulado == buscado or
                              (_sin_numero(acumulado) and _sin_numero(acumulado) == _sin_numero(buscado))):
                return i, j + 1
            if not (buscado.startswith(acumulado) or _sin_numero(buscado).startswith(_sin_numero(acumulado))):
                break
    return None


def _encabezados(lineas: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """(linea, clave) de los encabezados conocidos, sin los que se repiten en cada pagina."""
    hallados = [(i, _sin_numero(clave(linea))) for i, (_, linea) in enumerate(lineas) if len(linea) <= 60]
    hallados = [(i, k) for i, k in hallados if k in ENCABEZADOS]
    paginas: dict[str, set[int]] = {}
    for i, k in hallados:
        paginas.setdefault(k, set()).add(lineas[i][0])
    return [(i, k) for i, k in hallados if len(paginas[k]) < 3]


def _completar(cortes: list[tuple], lineas: list[tuple[int, str]]) -> list[tuple]:
    """Anade los encabezados que faltan en los marcadores, si aparecen una sola vez.

    'Case report' no se anade: suele ser la etiqueta de la revista.
    """
    encabezados = _encabezados(lineas)
    veces = [k for _, k in encabezados]
    conocidas = {_sin_numero(clave(c[3])) for c in cortes}
    niveles = [c[2] for c in cortes if _sin_numero(clave(c[3])) in ENCABEZADOS]
    ocupadas = {n for c in cortes for n in range(c[0], c[1])}
    nuevos = []
    for i, k in encabezados:
        if k in conocidas or k == "casereport" or veces.count(k) > 1 or i in ocupadas:
            continue
        previos = [c[2] for c in cortes if c[0] <= i]
        nivel = min(niveles) if niveles else (previos[-1] + 1 if previos else 1)
        nuevos.append((i, i + 1, nivel, lineas[i][1].strip(), lineas[i][0], "encabezado"))
    return sorted([*cortes, *nuevos], key=lambda c: c[0])


def secciones(lineas: list[tuple[int, str]], marcadores: list[Titulo], nombre: str) -> list[Seccion]:
    """La primera es la raiz. Cada linea pertenece a una sola seccion, en orden."""
    cortes: list[tuple[int, int, int, str, int, str]] = []  # inicio, cuerpo, nivel, titulo, pagina, origen
    cursor = 0
    if marcadores:
        paginas = [p for p, _ in lineas]
        for t in sorted(marcadores, key=lambda t: t.pagina):
            if hallado := _buscar(lineas, t, cursor):
                inicio, cuerpo = hallado
            else:
                # El titulo no aparece como texto: la seccion empieza con su pagina. Si esa
                # pagina ya tiene otra seccion, se omite: no se sabe donde empieza.
                inicio = cuerpo = bisect_right(paginas, t.pagina - 1)
                if inicio < cursor or (cortes and cortes[-1][0] >= inicio):
                    continue
            cortes.append((inicio, cuerpo, t.nivel, t.texto, t.pagina, "marcador"))
            cursor = max(cuerpo, inicio + 1)
        cortes = _completar(cortes, lineas)
    else:
        for i, _ in _encabezados(lineas):
            cortes.append((i, i + 1, 1, lineas[i][1].strip(), lineas[i][0], "encabezado"))

    primera = lineas[0][0] if lineas else 1
    resultado = [Seccion(0, nombre, primera, "documento", None, 0, cortes[0][0] if cortes else len(lineas))]
    pila = [(0, 0)]  # (nivel, posicion)
    for n, (_, cuerpo, nivel, titulo, pagina, origen) in enumerate(cortes):
        while pila[-1][0] >= nivel:
            pila.pop()
        padre_nivel, padre = pila[-1]
        fin = cortes[n + 1][0] if n + 1 < len(cortes) else len(lineas)
        # Un salto de nivel en los marcadores no debe dejar huecos en la jerarquia.
        resultado.append(Seccion(padre_nivel + 1, titulo, pagina, origen, padre, cuerpo, max(cuerpo, fin)))
        pila.append((nivel, len(resultado) - 1))
    return resultado


# --- Fragmentos ------------------------------------------------------------

def _unir(lineas: list[tuple[int, str]]) -> tuple[str, list[int], list[int]]:
    """Texto corrido y, para cada linea, su posicion inicial y su pagina."""
    texto, posiciones, paginas = "", [], []
    for pagina, linea in lineas:
        linea = " ".join(linea.split())
        if not linea:
            continue
        # Solo el final: recorrer todo el texto en cada linea hacia lentisimos los libros.
        if re.search(r"[^\W\d_]-$", texto[-2:]) and linea[0].islower():
            texto = texto[:-1]  # palabra partida al final de la linea
        elif texto:
            texto += " "
        posiciones.append(len(texto))
        paginas.append(pagina)
        texto += linea
    return texto, posiciones, paginas


def _frases(texto: str) -> list[tuple[int, int]]:
    """Intervalos de frases; las que superan el maximo se cortan en un espacio."""
    limites = [0, *(m.end() for m in re.finditer(r"[.!?]\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", texto)), len(texto)]
    tramos = []
    for a, b in zip(limites, limites[1:]):
        while b - a > MAX_CARACTERES:
            corte = texto.rfind(" ", a + 1, a + MAX_CARACTERES) + 1 or a + MAX_CARACTERES
            tramos.append((a, corte))
            a = corte
        if b > a:
            tramos.append((a, b))
    return tramos


def fragmentar(lineas: list[tuple[int, str]], secs: list[Seccion]) -> list[Fragmento]:
    """Fragmentos de hasta MAX_CARACTERES que nunca mezclan dos secciones."""
    salida: list[Fragmento] = []
    for n, s in enumerate(secs):
        texto, posiciones, paginas = _unir(lineas[s.inicio:s.fin])

        def guardar(a: int, b: int) -> None:
            cuerpo = texto[a:b].strip()
            if any(c.isalnum() for c in cuerpo):
                ultimo = a + len(texto[a:b].rstrip()) - 1
                salida.append(Fragmento(n, paginas[bisect_right(posiciones, a) - 1],
                                        paginas[bisect_right(posiciones, ultimo) - 1], cuerpo))

        inicio = fin = None
        anterior = (0, 0)
        for a, b in _frases(texto):
            if inicio is None:
                inicio = a
            elif b - inicio > MAX_CARACTERES:
                guardar(inicio, fin)
                pa, pb = anterior
                inicio = pa if pb - pa <= MAX_SOLAPE and b - pa <= MAX_CARACTERES else a
            fin, anterior = b, (a, b)
        if inicio is not None:
            guardar(inicio, fin)
    return salida


# --- Base de datos ---------------------------------------------------------

def guardar(conn: psycopg.Connection, document_id, secs: list[Seccion], frags: list[Fragmento]) -> None:
    ids = [uuid.uuid4() for _ in secs]
    with conn.transaction(), conn.cursor() as cur:
        # Si dejo de estar limpio mientras se dividia, no se guarda.
        if not cur.execute("SELECT 1 FROM ingest.documents WHERE id = %s AND pii_status = 'clean' FOR UPDATE",
                           (document_id,)).fetchone():
            raise RuntimeError("el documento ya no esta limpio")
        # Los fragmentos nuevos aun no tienen vectores.
        cur.execute("DELETE FROM ingest.sections WHERE document_id = %s", (document_id,))
        cur.execute("UPDATE ingest.documents SET stage = 'normalized', updated_at = now() WHERE id = %s",
                    (document_id,))
        cur.executemany(
            "INSERT INTO ingest.sections (id, document_id, ordinal, parent_id, level, title, page_number, origin) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [(ids[i], document_id, i, None if s.padre is None else ids[s.padre], s.nivel, s.titulo,
              s.pagina, s.origen) for i, s in enumerate(secs)])
        cur.executemany(
            "INSERT INTO ingest.chunks (document_id, section_id, ordinal, page_start, page_end, text) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [(document_id, ids[f.seccion], i, f.pagina_inicio, f.pagina_fin, f.texto)
             for i, f in enumerate(frags, 1)])


def procesar(conn: psycopg.Connection, client, s, derechos: list[str], force: bool = False,
             dry_run: bool = False) -> dict[str, int]:
    total = {"documentos": 0, "fragmentos": 0, "con error": 0}
    docs = conn.execute(
        "SELECT id, sha256, original_object_key, source_path FROM ingest.documents d "
        "WHERE stage IN ('normalized', 'indexed') AND pii_status = 'clean' AND rights_status = ANY(%s) "
        "AND (%s OR NOT EXISTS (SELECT 1 FROM ingest.chunks c WHERE c.document_id = d.id)) "
        "ORDER BY source_path", (derechos, force)).fetchall()
    conn.commit()
    for document_id, sha, original_key, ruta in docs:
        try:
            filas = conn.execute("SELECT page_number, text, text_source FROM ingest.pages "
                                 "WHERE document_id = %s ORDER BY page_number", (document_id,)).fetchall()
            omitir = excluidas(conn, document_id)
            conn.commit()
            # El mismo archivo del que salio el texto.
            bucket, key = ((s.minio_bucket_normalized, f"{sha}/ocr.pdf") if filas[0][2] == "ocr"
                           else (s.minio_bucket_originals, original_key))
            with tempfile.TemporaryDirectory() as tmp:
                local = Path(tmp) / "doc.pdf"
                client.fget_object(bucket, key, str(local))
                marcadores = [t for t in leer_marcadores(local) if t.pagina <= len(filas) and t.pagina not in omitir]
            lineas = [(n, linea) for n, texto, _ in filas if n not in omitir for linea in texto.split("\n") if linea.strip()]
            secs = secciones(lineas, marcadores, PurePosixPath(ruta).stem)
            frags = fragmentar(lineas, secs)
            if not dry_run:
                guardar(conn, document_id, secs, frags)
                conn.commit()
            total["documentos"] += 1
            total["fragmentos"] += len(frags)
            print(f"  + {len(secs) - 1:>4} secciones ({secs[-1].origen})  {len(frags):>5} fragmentos  {ruta}",
                  flush=True)
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            total["con error"] += 1
            print(f"  ! ERROR {ruta}: {type(exc).__name__}")
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="vuelve a dividir los ya procesados")
    ap.add_argument("--include-personal-use", action="store_true",
                    help="incluye fuentes 'personal_use'; confirma antes sus derechos")
    args = ap.parse_args()

    s = get_settings()
    derechos = DERECHOS_CONFIRMADOS + (["personal_use"] if args.include_personal_use else [])
    with get_conn(s) as conn:
        total = procesar(conn, get_client(s, fast=False), s, derechos, args.force, args.dry_run)
    print("\n" + "  ".join(f"{k.capitalize()}: {v}" for k, v in total.items())
          + ("  [DRY RUN]" if args.dry_run else ""))
    if total["con error"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
