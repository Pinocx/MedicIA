"""Diagnosticos diferenciales preliminares (MIA-16): reune el contexto, pregunta y comprueba.

El medico decide siempre. Aqui no se calcula ninguna probabilidad.
"""
import hashlib
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from ..cases.compare import Comparacion, texto_clinico
from ..cases.images import ImagenControlada
from ..cases.schema import DatosClinicos
from ..cases.similar import CasoSimilar, buscar_similares
from ..embeddings import comprobar_modelo, embed_fragmentos
from ..gateway.policy import TipoDato
from ..gateway.providers import Proveedor
from ..gateway.service import Parte, Tarea, ejecutar
from ..search.bibliography import Resultado, abrir, buscar
from .schema import NO_CONSTA, crear_formato

MAX_CASOS = 3
MAX_FRAGMENTOS = 4
VERSION_PROMPT = "3"
INSTRUCCIONES = """Asistes a un oftalmólogo. Propones diagnósticos diferenciales preliminares; él decide.

Recibes: el caso actual, con cada dato numerado (D1, D2...); casos anteriores parecidos (C1, C2...) con su \
diagnóstico confirmado; y fragmentos de bibliografía (F1, F2...). Los fragmentos pueden estar en inglés.

Reglas:
- Responde en español, solo con el JSON pedido.
- Propón de 2 a 4 diagnósticos distintos, del que mejor explica los datos al que peor. No repitas la misma \
enfermedad con otro nombre, ni propongas como diagnóstico un signo suelto.
- Incluye siempre la enfermedad más grave o urgente que los datos permitan, aunque no sea la más probable.
- Un diagnóstico debe explicar los datos más anormales del caso. Si no los explica, no lo propongas.
- "a_favor": los datos (D1, D2...) que ese diagnóstico explica y que serían raros sin él. Un valor normal casi nunca va aquí.
- "en_contra": los datos que ese diagnóstico no explica o que lo hacen menos creíble. Si ninguno, lista vacía. \
Un dato no puede estar en las dos listas.
- Que un dato difiera de un caso anterior no va en contra del diagnóstico.
- "esperable_que_no_consta": uno o dos signos típicos de ese diagnóstico que nadie describió en el caso.
- Elige el nombre más preciso que permitan los datos.
- No inventes datos. Lo que no figura en el caso no se conoce: no significa que sea normal ni que esté ausente.
- "casos_similares" y "citas": solo los que de verdad se relacionan con ese diagnóstico; si ninguno, lista vacía.
- Un caso anterior parecido no demuestra que el paciente tenga lo mismo.
- "datos_faltantes": exámenes o preguntas que ayudarían a distinguir entre los diagnósticos.
- No des porcentajes ni probabilidades, ni recomiendes tratamientos.
- No tranquilices ni descartes enfermedades.
- Si solo hay una molestia vaga, sin síntomas ni signos que orienten, abstente: no propongas por adivinar.
- Si los datos no permiten proponer nada razonable, usa estado "abstencion", explica el motivo y deja \
"hipotesis" vacía. En otro caso, estado "borrador" y "motivo_abstencion" null."""

AVISOS = (
    "Propuesta preliminar generada por IA, sin validación clínica. No es un diagnóstico.",
    "No descarta ninguna enfermedad ni una urgencia.",
    "El orden no expresa probabilidad. Comprueba que cada cita respalde lo que se afirma.",
    "La IA señala datos del caso a favor y en contra, y puede equivocarse: comprueba cada uno.",
)
AVISO_EXPLICACIONES = ("Las explicaciones las redactó el modelo y pueden atribuir al paciente algo que no consta: "
                       "compáralas siempre con el dato señalado.")  # propuestas guardadas de las versiones 1 y 2
AVISO_IMAGENES = "La IA no vio las imágenes: solo recibió el texto del caso."


@dataclass(frozen=True)
class Evidencia:
    dato: str | None  # el dato tal como lo escribio el medico; None si no consta en el caso
    explicacion: str | None  # None desde la version 3: el modelo solo senala el dato


@dataclass(frozen=True)
class Hipotesis:
    diagnostico: str
    ojo: str
    a_favor: list[Evidencia]
    en_contra: list[Evidencia]
    casos_similares: list[str]  # caso_id de casos_consultados
    citas: list[uuid.UUID]      # chunk_id de bibliografia


@dataclass(frozen=True)
class Trazabilidad:
    run_id: uuid.UUID
    proveedor: str
    modelo: str
    version_modelo: str
    version_prompt: str
    fecha: datetime


@dataclass(frozen=True)
class Propuesta:
    estado: str
    motivo_abstencion: str | None = None
    hipotesis: list[Hipotesis] = field(default_factory=list)
    datos_faltantes: list[str] = field(default_factory=list)
    limitaciones: list[str] = field(default_factory=list)
    casos_consultados: list[CasoSimilar] = field(default_factory=list)
    bibliografia: list[Resultado] = field(default_factory=list)
    avisos: list[str] = field(default_factory=lambda: list(AVISOS))
    trazabilidad: Trazabilidad | None = None  # None si no se uso ningun modelo


def datos_numerados(d: DatosClinicos) -> dict[str, str]:
    """Cada dato del caso por separado, y por ojo, para poder senalarlo."""
    e, lineas = d.examen, [f"Edad: {d.edad_rango} años"]
    if d.sexo.value != "desconocido":
        lineas.append(f"Sexo: {d.sexo.value}")
    lineas.append(f"Motivo de consulta: {d.motivo_consulta}")
    for nombre, valores in (("Síntoma", d.sintomas), ("Evolución", [d.evolucion]), ("Antecedente", d.antecedentes),
                            ("Antecedente familiar", d.antecedentes_familiares), ("Medicación", d.medicacion),
                            ("Alergia", d.alergias)):
        lineas += [f"{nombre}: {v}" for v in valores if v]
    for nombre, par, unidad, metodo in (
            ("Agudeza visual", e.agudeza_visual, "", e.metodo_agudeza_visual),
            ("Presión intraocular", e.presion_intraocular_mmHg, " mmHg", e.metodo_presion_intraocular),
            ("Excavación papilar", e.excavacion_papilar, "", None),
            ("Segmento anterior", e.segmento_anterior, "", None), ("Fondo de ojo", e.fondo_de_ojo, "", None)):
        for ojo in ("OD", "OI"):
            if par and (v := getattr(par, ojo)) is not None:
                lineas.append(f"{nombre} {ojo}: {v}{unidad}" + (f" ({metodo})" if metodo else ""))
    if e.gonioscopia:
        lineas.append(f"Gonioscopia: {e.gonioscopia}")
    lineas += [f"Estudio: {x}" for x in d.estudios]
    return {f"D{i}": x for i, x in enumerate(lineas, 1)}


def hay_examen(d: DatosClinicos) -> bool:
    e = d.examen
    pares = (e.agudeza_visual, e.presion_intraocular_mmHg, e.excavacion_papilar, e.segmento_anterior, e.fondo_de_ojo)
    return bool(d.estudios or e.gonioscopia
                or any(p and (p.OD is not None or p.OI is not None) for p in pares))


def _describir(c: CasoSimilar) -> str:
    def linea(nombre: str, pares: list) -> str:
        return f"{nombre}: " + ("; ".join(f"{p.campo}: {p.caso or 'no consta'}" for p in pares) or "ninguna")

    x: Comparacion = c.comparacion
    return "\n".join([f"Diagnóstico confirmado: {c.diagnostico_confirmado} ({c.diagnostico_ojo})",
                      linea("Coincide con el caso actual en", x.coincidencias),
                      linea("Se diferencia en", x.diferencias),
                      linea("Otros datos de ese caso", x.texto_libre)])


def crear_hipotesis(salida: list[dict], datos: dict[str, str], casos: dict[str, str], citas: dict[str, uuid.UUID],
                    vigentes: Collection[uuid.UUID]) -> list[Hipotesis]:
    """Cambia las etiquetas que uso el modelo (D1, C1, F1) por lo que senalan. Omite las citas no vigentes."""
    def evidencia(lista: list) -> list[Evidencia]:
        return [Evidencia(datos[x], None) if isinstance(x, str)  # versiones 1 y 2: con explicacion
                else Evidencia(None if x["dato"] == NO_CONSTA else datos[x["dato"]], x["explicacion"]) for x in lista]

    def a_favor(h: dict) -> list[Evidencia]:
        # Un dato senalado en las dos listas queda solo en contra: es lo mas prudente.
        contra = [x for x in h["en_contra"] if isinstance(x, str)]
        return evidencia(list(dict.fromkeys(x for x in h["a_favor"] if x not in contra))
                         if h["a_favor"] and isinstance(h["a_favor"][0], str) else h["a_favor"])

    def en_contra(h: dict) -> list[Evidencia]:
        return [*evidencia(h["en_contra"]), *(Evidencia(None, x) for x in h.get("esperable_que_no_consta", []))]

    return [Hipotesis(h["diagnostico"], h["ojo"], a_favor(h), en_contra(h),
                      [casos[x] for x in dict.fromkeys(h["casos_similares"])],
                      [i for x in dict.fromkeys(h["citas"]) if (i := citas[x]) in vigentes])
            for h in salida]


def proponer(conn: psycopg.Connection, url: str, proveedor: Proveedor, datos: DatosClinicos,
             bibliography_processing: str, excluir: str | None = None,
             imagenes: Sequence[ImagenControlada] = ()) -> Propuesta:
    """Las imagenes, ya guardadas en MinIO, solo se registran junto al caso. Lanza OSError o RuntimeError si falta el modelo de embeddings, y los errores del gateway."""
    if not hay_examen(datos):
        # Sin exploracion no se pregunta al modelo: responderia igual.
        return Propuesta("abstencion", "No consta ningún hallazgo del examen ni ningún estudio.",
                         datos_faltantes=["Agudeza visual, presión intraocular, segmento anterior y fondo de ojo"])

    digest = comprobar_modelo(url)
    texto = texto_clinico(datos)
    similares = buscar_similares(conn, datos, embed_fragmentos(url, [texto])[0], digest, MAX_CASOS, excluir)
    fragmentos, aviso = buscar(conn, url, texto, MAX_FRAGMENTOS)

    d = datos_numerados(datos)
    casos = {f"C{i}": c for i, c in enumerate(similares.casos, 1)}
    citas = {f"F{i}": f for i, f in enumerate(fragmentos, 1)}
    huella = hashlib.sha256(datos.model_dump_json().encode()).hexdigest()
    partes = [
        Parte(TipoDato.CASO_SINTETICO, f"consulta:{huella}", "\n".join(f"{k}. {v}" for k, v in d.items()),
              "CASO_ACTUAL"),
        *(Parte(TipoDato.CASO_SINTETICO, c.caso_id, _describir(c), k) for k, c in casos.items()),
        # Se declara siempre como real: es la opcion mas restrictiva.
        *(Parte(TipoDato.BIBLIOGRAFIA_REAL, str(f.chunk_id), f.texto, k) for k, f in citas.items())]
    tarea = Tarea("diagnosticos_diferenciales", VERSION_PROMPT, INSTRUCCIONES,
                  crear_formato(list(d), list(casos), list(citas)))
    r = ejecutar(conn, proveedor, tarea, partes, bibliography_processing)
    # Solo llegan casos sinteticos (ADR-0002) y el gateway ya descarto los que tienen datos personales.
    consulta = conn.execute(
        "INSERT INTO clinical.consultations (run_id, is_synthetic, data, numbered_data) VALUES (%s, true, %s, %s) "
        "RETURNING id", (r.run_id, Jsonb(datos.model_dump(mode="json")), Jsonb(d))).fetchone()[0]
    for i in imagenes:
        conn.execute("INSERT INTO clinical.consultation_images (consultation_id, modality, eye, object_key, sha256, "
                     "media_type, size_bytes) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                     (consulta, i.dato.modalidad, i.dato.ojo, i.clave, i.sha256, i.tipo, len(i.contenido)))
    conn.commit()

    avisos = [*AVISOS, *([AVISO_IMAGENES] if imagenes else []), *([aviso] if aviso else [])]
    if not casos:
        avisos.append("No hay casos anteriores suficientemente similares.")
    if similares.sin_vector:
        avisos.append(f"{similares.sin_vector} casos no se compararon porque falta su vector.")
    if not citas:
        avisos.append("No se encontró bibliografía relacionada.")
    # El modelo tarda minutos: mientras tanto un documento pudo marcarse o volver a dividirse.
    vigentes = abrir(conn, [f.chunk_id for f in fragmentos])
    if len(vigentes) < len(fragmentos):
        avisos.append("Se retiraron citas que dejaron de estar disponibles durante la consulta.")

    c = r.contenido
    return Propuesta(
        c.estado, c.motivo_abstencion,
        crear_hipotesis(c.model_dump()["hipotesis"], d, {k: x.caso_id for k, x in casos.items()},
                        {k: f.chunk_id for k, f in citas.items()}, vigentes),
        c.datos_faltantes, c.limitaciones, similares.casos, [f for f in fragmentos if f.chunk_id in vigentes],
        avisos, Trazabilidad(r.run_id, r.proveedor, r.modelo, r.version_modelo, r.version_prompt, r.fecha))
