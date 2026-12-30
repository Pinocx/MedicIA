"""Revision del medico sobre los diagnosticos propuestos (MIA-18, RF-24 a RF-26).

Se guarda junto a la propuesta, sin tocarla. No crea casos: pasar un caso revisado a los casos
anteriores exige diagnostico confirmado, anonimizacion y aprobacion expresa (RF-26).
"""
import uuid
from datetime import datetime
from typing import Annotated, Literal

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..cases.schema import DatosClinicos, Ojo
from ..search.bibliography import abrir
from .service import AVISO_EXPLICACIONES, AVISO_IMAGENES, AVISOS, Hipotesis, crear_hipotesis

TAREA = "diagnosticos_diferenciales"
Corto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
Largo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=2000)]
OjoDiagnostico = Literal["OD", "OI", "ambos"]


class PropuestaNoEncontrada(LookupError):
    pass


class RevisionNoValida(ValueError):
    pass


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Diagnostico(_Estricto):
    diagnostico: Corto
    ojo: OjoDiagnostico


class Decision(_Estricto):
    hipotesis: int = Field(ge=1, description="Posición de la hipótesis en la propuesta, desde 1")
    decision: Literal["aceptada", "editada", "rechazada"]
    correccion: Diagnostico | None = None
    motivo: Largo | None = None

    @model_validator(mode="after")
    def _coherente(self):
        if (self.decision == "editada") != (self.correccion is not None):
            raise ValueError("una hipotesis editada, y solo ella, lleva su correccion")
        return self


class Revisor(_Estricto):
    """Una lista cerrada, sin texto libre: el detector de datos personales no reconoce un nombre suelto."""
    rol: Literal["oftalmologo", "residente", "pruebas"]
    numero: int = Field(ge=1, le=99, strict=True)


class Revision(_Estricto):
    revisor: Revisor  # lo declara quien revisa: no prueba su identidad
    decisiones: list[Decision] = Field(max_length=10)
    diagnostico_final: Diagnostico | None = None  # None: todavia sin diagnostico
    comentario: Largo | None = None


class RevisionGuardada(Revision):
    id: uuid.UUID
    fecha: datetime


class ImagenConsulta(BaseModel):
    modalidad: str
    ojo: Ojo
    sha256: str


class PropuestaRevisada(BaseModel):
    run_id: uuid.UUID
    fecha: datetime
    modelo: str
    caso: DatosClinicos | None  # None: propuesta anterior a que se guardara el caso
    caso_en_texto: list[str]  # el mismo caso, un dato por linea
    imagenes: list[ImagenConsulta]  # las que tenia a la vista el medico; la IA no las recibio
    propuesta: list[Diagnostico]  # lo que propuso la IA, sin cambios
    revisiones: list[RevisionGuardada]  # de la mas antigua a la vigente


class EnHistorial(BaseModel):
    run_id: uuid.UUID
    fecha: datetime
    motivo_consulta: str | None  # None: propuesta anterior a que se guardara el caso
    revisiones: int
    diagnostico_final: Diagnostico | None  # el de la revision vigente
    revisor: Revisor | None  # quien hizo la revision vigente


class CasoSenalado(BaseModel):
    caso_id: str
    diagnostico_confirmado: str


class Cita(BaseModel):
    chunk_id: uuid.UUID
    documento: str
    pagina_inicio: int
    pagina_fin: int


class Origen(BaseModel):
    run_id: uuid.UUID
    modelo: str
    fecha: datetime


class PropuestaGuardada(BaseModel):
    """Lo que hace falta para revisarla: los mismos argumentos, casos y citas que se mostraron al crearla."""
    estado: str
    motivo_abstencion: str | None
    hipotesis: list[Hipotesis]
    datos_faltantes: list[str]
    limitaciones: list[str]
    casos_consultados: list[CasoSenalado]
    bibliografia: list[Cita]
    avisos: list[str]
    trazabilidad: Origen


def en_orden(datos: dict[str, str]) -> dict[str, str]:
    """D1, D2... D10: jsonb no conserva el orden."""
    return dict(sorted(datos.items(), key=lambda x: int(x[0][1:])))


def _propuesta(conn: psycopg.Connection, run_id: uuid.UUID) -> tuple[datetime, str, list[Diagnostico]]:
    fila = conn.execute("SELECT created_at, model, output FROM ai.runs WHERE id = %s AND task = %s "
                        "AND status = 'completed'", (run_id, TAREA)).fetchone()
    if fila is None:
        raise PropuestaNoEncontrada("no hay una propuesta terminada con ese identificador")
    return fila[0], fila[1], [Diagnostico(diagnostico=h["diagnostico"], ojo=h["ojo"]) for h in fila[2]["hipotesis"]]


def revisar(conn: psycopg.Connection, run_id: uuid.UUID, r: Revision) -> uuid.UUID:
    """Cada hipotesis necesita una decision: una omitida no se toma como aceptada ni como rechazada."""
    propuesta = _propuesta(conn, run_id)[2]
    if sorted(d.hipotesis for d in r.decisiones) != list(range(1, len(propuesta) + 1)):
        raise RevisionNoValida(f"hace falta una decision, y solo una, para cada una de las {len(propuesta)} hipotesis")
    for d in r.decisiones:
        if d.correccion == propuesta[d.hipotesis - 1]:
            raise RevisionNoValida(f"la correccion de la hipotesis {d.hipotesis} es igual a la propuesta")
    if not (r.decisiones or r.diagnostico_final or r.comentario):
        raise RevisionNoValida("la revision esta vacia")
    final = r.diagnostico_final
    id = conn.execute(
        "INSERT INTO ai.reviews (run_id, decisions, final_diagnosis, final_eye, comment, reviewer_role, "
        "reviewer_number) VALUES (%s, %s, %s, %s, %s, %s, %s) "
        "RETURNING id", (run_id, Jsonb([d.model_dump(mode="json") for d in r.decisiones]),
                         final and final.diagnostico, final and final.ojo, r.comentario, r.revisor.rol, r.revisor.numero)).fetchone()[0]
    conn.commit()
    return id


def imagenes_de(conn: psycopg.Connection, run_id: uuid.UUID) -> list[ImagenConsulta]:
    return [ImagenConsulta(modalidad=m, ojo=o, sha256=s) for m, o, s in conn.execute(
        "SELECT i.modality, i.eye, i.sha256 FROM clinical.consultation_images i "
        "JOIN clinical.consultations c ON c.id = i.consultation_id WHERE c.run_id = %s ORDER BY i.eye, i.modality",
        (run_id,))]


def ver(conn: psycopg.Connection, run_id: uuid.UUID) -> PropuestaRevisada:
    fecha, modelo, propuesta = _propuesta(conn, run_id)
    fila = conn.execute("SELECT data, numbered_data FROM clinical.consultations WHERE run_id = %s", (run_id,)).fetchone()
    caso, datos = (DatosClinicos.model_validate(fila[0]), en_orden(fila[1])) if fila else (None, {})
    filas = conn.execute("SELECT id, created_at, decisions, final_diagnosis, final_eye, comment, reviewer_role, "
                         "reviewer_number FROM ai.reviews "
                         "WHERE run_id = %s ORDER BY orden", (run_id,)).fetchall()
    return PropuestaRevisada(run_id=run_id, fecha=fecha, modelo=modelo, caso=caso, propuesta=propuesta,
                             caso_en_texto=list(datos.values()), imagenes=imagenes_de(conn, run_id),
                             revisiones=[
        RevisionGuardada(id=i, fecha=f, decisiones=d, comentario=c, revisor=Revisor(rol=rol, numero=numero),
                         diagnostico_final=Diagnostico(diagnostico=dx, ojo=ojo) if dx else None)
        for i, f, d, dx, ojo, c, rol, numero in filas])


def historial(conn: psycopg.Connection, limite: int) -> list[EnHistorial]:
    """Las propuestas terminadas, de la mas reciente a la mas antigua."""
    filas = conn.execute("""
        SELECT r.id, r.created_at, c.data ->> 'motivo_consulta',
               (SELECT count(*) FROM ai.reviews v WHERE v.run_id = r.id), u.final_diagnosis, u.final_eye,
               u.reviewer_role, u.reviewer_number
        FROM ai.runs r
        LEFT JOIN clinical.consultations c ON c.run_id = r.id
        LEFT JOIN LATERAL (SELECT final_diagnosis, final_eye, reviewer_role, reviewer_number FROM ai.reviews v
                           WHERE v.run_id = r.id ORDER BY orden DESC LIMIT 1) u ON true
        WHERE r.task = %s AND r.status = 'completed'
        ORDER BY r.created_at DESC, r.id LIMIT %s""", (TAREA, limite)).fetchall()
    return [EnHistorial(run_id=i, fecha=f, motivo_consulta=m, revisiones=n,
                        diagnostico_final=Diagnostico(diagnostico=dx, ojo=ojo) if dx else None,
                        revisor=Revisor(rol=rol, numero=numero) if rol else None)
            for i, f, m, n, dx, ojo, rol, numero in filas]


def abrir_guardada(conn: psycopg.Connection, run_id: uuid.UUID) -> PropuestaGuardada:
    fila = conn.execute("""
        SELECT r.output, r.model, r.created_at, c.numbered_data, c.citations
        FROM ai.runs r JOIN clinical.consultations c ON c.run_id = r.id
        WHERE r.id = %s AND r.task = %s AND r.status = 'completed'""", (run_id, TAREA)).fetchone()
    if fila is None:
        raise PropuestaNoEncontrada("no hay una propuesta con ese identificador, o su caso no se guardo")
    salida, modelo, fecha, datos, guardadas = fila
    fuentes = dict(conn.execute("SELECT label, reference FROM ai.run_sources WHERE run_id = %s AND label IS NOT NULL",
                                (run_id,)).fetchall())
    casos = {k: v for k, v in fuentes.items() if k.startswith("C") and k != "CASO_ACTUAL"}
    if guardadas is None:  # hasta la version 3 las elegia el modelo, por su etiqueta
        citas = [[uuid.UUID(fuentes[x]) for x in h["citas"]] for h in salida["hipotesis"]]
    else:
        citas = [[uuid.UUID(x) for x in suyas] for suyas in guardadas]
    todas = {i for suyas in citas for i in suyas}
    vigentes = abrir(conn, list(todas))
    avisos = [*AVISOS, *([AVISO_IMAGENES] if imagenes_de(conn, run_id) else [])]
    if any(isinstance(x, dict) for h in salida["hipotesis"] for x in h["a_favor"]):
        avisos.append(AVISO_EXPLICACIONES)
    if todas - vigentes.keys():
        avisos.append("Esta propuesta señalaba citas que ya no están disponibles.")
    diagnosticos = conn.execute("SELECT external_id, confirmed_diagnosis FROM clinical.cases WHERE external_id = ANY(%s)",
                                (list(casos.values()),)).fetchall()
    return PropuestaGuardada(
        estado=salida["estado"], motivo_abstencion=salida["motivo_abstencion"],
        hipotesis=crear_hipotesis(salida["hipotesis"], datos, casos, citas, vigentes),
        datos_faltantes=salida["datos_faltantes"], limitaciones=salida["limitaciones"],
        casos_consultados=[CasoSenalado(caso_id=i, diagnostico_confirmado=x) for i, x in diagnosticos],
        bibliografia=[Cita(chunk_id=i, **{k: f[k] for k in ("documento", "pagina_inicio", "pagina_fin")})
                      for i, f in vigentes.items()],
        avisos=avisos, trazabilidad=Origen(run_id=run_id, modelo=modelo, fecha=fecha))
