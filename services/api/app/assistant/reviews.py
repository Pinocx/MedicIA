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

from ..cases.schema import DatosClinicos
from .service import datos_numerados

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


class Revision(_Estricto):
    decisiones: list[Decision] = Field(max_length=10)
    diagnostico_final: Diagnostico | None = None  # None: todavia sin diagnostico
    comentario: Largo | None = None


class RevisionGuardada(Revision):
    id: uuid.UUID
    fecha: datetime


class PropuestaRevisada(BaseModel):
    run_id: uuid.UUID
    fecha: datetime
    modelo: str
    caso: DatosClinicos | None  # None: propuesta anterior a que se guardara el caso
    caso_en_texto: list[str]  # el mismo caso, un dato por linea
    propuesta: list[Diagnostico]  # lo que propuso la IA, sin cambios
    revisiones: list[RevisionGuardada]  # de la mas antigua a la vigente


class EnHistorial(BaseModel):
    run_id: uuid.UUID
    fecha: datetime
    motivo_consulta: str | None  # None: propuesta anterior a que se guardara el caso
    revisiones: int
    diagnostico_final: Diagnostico | None  # el de la revision vigente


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
        "INSERT INTO ai.reviews (run_id, decisions, final_diagnosis, final_eye, comment) VALUES (%s, %s, %s, %s, %s) "
        "RETURNING id", (run_id, Jsonb([d.model_dump(mode="json") for d in r.decisiones]),
                         final and final.diagnostico, final and final.ojo, r.comentario)).fetchone()[0]
    conn.commit()
    return id


def ver(conn: psycopg.Connection, run_id: uuid.UUID) -> PropuestaRevisada:
    fecha, modelo, propuesta = _propuesta(conn, run_id)
    fila = conn.execute("SELECT data FROM clinical.consultations WHERE run_id = %s", (run_id,)).fetchone()
    caso = DatosClinicos.model_validate(fila[0]) if fila else None
    filas = conn.execute("SELECT id, created_at, decisions, final_diagnosis, final_eye, comment FROM ai.reviews "
                         "WHERE run_id = %s ORDER BY orden", (run_id,)).fetchall()
    return PropuestaRevisada(run_id=run_id, fecha=fecha, modelo=modelo, caso=caso, propuesta=propuesta,
                             caso_en_texto=list(datos_numerados(caso).values()) if caso else [],
                             revisiones=[
        RevisionGuardada(id=i, fecha=f, decisiones=d, comentario=c,
                         diagnostico_final=Diagnostico(diagnostico=dx, ojo=ojo) if dx else None)
        for i, f, d, dx, ojo, c in filas])


def historial(conn: psycopg.Connection, limite: int) -> list[EnHistorial]:
    """Las propuestas terminadas, de la mas reciente a la mas antigua."""
    filas = conn.execute("""
        SELECT r.id, r.created_at, c.data ->> 'motivo_consulta',
               (SELECT count(*) FROM ai.reviews v WHERE v.run_id = r.id), u.final_diagnosis, u.final_eye
        FROM ai.runs r
        LEFT JOIN clinical.consultations c ON c.run_id = r.id
        LEFT JOIN LATERAL (SELECT final_diagnosis, final_eye FROM ai.reviews v
                           WHERE v.run_id = r.id ORDER BY orden DESC LIMIT 1) u ON true
        WHERE r.task = %s AND r.status = 'completed'
        ORDER BY r.created_at DESC, r.id LIMIT %s""", (TAREA, limite)).fetchall()
    return [EnHistorial(run_id=i, fecha=f, motivo_consulta=m, revisiones=n,
                        diagnostico_final=Diagnostico(diagnostico=dx, ojo=ojo) if dx else None)
            for i, f, m, n, dx, ojo in filas]
