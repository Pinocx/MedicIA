"""Orquestador de modelos de imagen (MIA-23, ADR-0008).

Orden: politica de datos -> seleccion -> calidad -> reutilizacion -> registro -> inferencia -> registro.
"""
import hashlib
import json
import time
from collections.abc import Callable, Collection, Mapping, Sequence

import psycopg
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from ..config import Settings
from ..embeddings import a_pgvector
from ..gateway.policy import TipoDato, motivo_de_bloqueo
from ..privacy.pii import detectar_en_datos
from .adapters import AdaptadorImagen, ErrorAdaptador, crear_adaptadores
from .contract import (Caracteristicas, Clasificacion, Imagen, Modalidad, ResultadoImagen, Salida, Similitud, Tarea,
                       TipoSalida, Vector)
from .quality import motivo_de_rechazo
from .registry import Ficha, Modo, cargar_registro

_SALIDA = TypeAdapter(Salida)


class AnalisisBloqueado(RuntimeError):
    pass


class ImagenInsuficiente(AnalisisBloqueado):
    """La imagen no se puede analizar por su calidad (RF-07)."""


class SinModelo(RuntimeError):
    """Ningun modelo habilitado puede hacer la tarea. El mensaje dice por que se excluyo cada uno."""


def _avisos(ficha: Ficha, nivel: str, salida: Salida | None, autorizado: bool = False) -> tuple[str, ...]:
    avisos = [f"Nivel de validacion: {nivel}. No es un diagnostico."]
    if ficha.simulado:
        avisos.append("Salida simulada: no analiza la imagen.")
    if autorizado:
        avisos.append("Uso comercial segun la autorizacion declarada en la configuracion.")
    if isinstance(salida, Similitud):
        avisos.append("La similitud no es una probabilidad de enfermedad.")
    if isinstance(salida, Clasificacion) and not salida.calibrada:
        avisos.append("Clasificacion sin calibrar: sus valores no equivalen a un riesgo real.")
    return tuple(avisos)


def _comprobar(cruda: object, tarea: Tarea) -> None:
    """Un adaptador no puede devolver otra cosa que la pedida, ni textos u objetivos distintos."""
    bien = {
        TipoSalida.CARACTERISTICAS: lambda: isinstance(cruda, Vector),
        TipoSalida.SIMILITUD: lambda: isinstance(cruda, Similitud)
        and tuple(v.texto for v in cruda.valores) == tarea.textos,
        TipoSalida.CLASIFICACION: lambda: isinstance(cruda, Clasificacion) and cruda.objetivo == tarea.objetivo,
    }[tarea.tipo]()
    if not bien:
        raise ErrorAdaptador("la salida no corresponde a la tarea")


class Orquestador:
    def __init__(self, registro: Mapping[str, Ficha], adaptadores: Mapping[str, AdaptadorImagen],
                 habilitados: Sequence[str], modo: Modo, autorizados: Collection[str] = (),
                 calidad: Callable[[bytes, Modalidad], str | None] = lambda *_: None):
        if desconocidos := [m for m in habilitados if m not in registro]:
            raise ValueError(f"modelos que no estan en el registro: {', '.join(desconocidos)}")
        self.registro, self.adaptadores, self.modo, self.calidad = registro, adaptadores, modo, calidad
        # Solo importa en modo comercial: modelos con autorizacion escrita declarada por el usuario.
        self.autorizados = frozenset(autorizados) if modo is Modo.COMERCIAL else frozenset()
        self.habilitados = tuple(dict.fromkeys(habilitados))  # en orden de preferencia

    def seleccionar(self, imagen: Imagen, tarea: Tarea) -> tuple[list[Ficha], dict[str, str]]:
        """Modelos que pueden hacer la tarea, en orden, y por que se excluyo cada uno de los demas."""
        elegidos, excluidos = [], {}
        for m in self.habilitados:
            motivo = self.registro[m].motivo_de_exclusion(imagen.modalidad, tarea, self.modo, m in self.autorizados)
            if motivo is None:
                motivo = (self.adaptadores[m].motivo_no_disponible() if m in self.adaptadores
                          else "no tiene adaptador")
            if motivo:
                excluidos[m] = motivo
            else:
                elegidos.append(self.registro[m])
        return elegidos, excluidos

    def analizar(self, conn: psycopg.Connection, imagen: Imagen, tarea: Tarea,
                 comparar: bool = False) -> list[ResultadoImagen]:
        """Un resultado, del primer modelo compatible. Con comparar, uno por modelo: solo en investigacion.

        Lanza AnalisisBloqueado o SinModelo. El fallo de un modelo no se lanza: es un resultado 'fallida'.
        """
        if comparar and self.modo is not Modo.INVESTIGACION:
            raise ValueError("comparar modelos solo esta permitido en modo investigacion")
        conn.commit()  # el registro no debe depender de una transaccion de quien llama
        if imagen.tipo_dato not in {TipoDato.IMAGEN_SINTETICA, TipoDato.IMAGEN_REAL}:
            motivo = "el dato no esta declarado como imagen"
        else:
            motivo = motivo_de_bloqueo({imagen.tipo_dato}, es_local=True, bibliography_processing="local")
        if motivo is None and detectar_en_datos({"textos": list(tarea.textos)}):
            motivo = "los textos contienen posibles datos personales"
        if motivo:
            self._registrar_bloqueo(conn, imagen, tarea, motivo)
            raise AnalisisBloqueado(motivo)

        elegidos, excluidos = self.seleccionar(imagen, tarea)
        if not elegidos:
            motivo = "; ".join(f"{m}: {x}" for m, x in excluidos.items()) or "no hay modelos habilitados"
            self._registrar_bloqueo(conn, imagen, tarea, motivo)
            raise SinModelo(motivo)
        if motivo := self.calidad(imagen.contenido, imagen.modalidad):
            self._registrar_bloqueo(conn, imagen, tarea, motivo)
            raise ImagenInsuficiente(motivo)
        return [self._ejecutar(conn, f, imagen, tarea) for f in (elegidos if comparar else elegidos[:1])]

    def _registrar_bloqueo(self, conn, imagen: Imagen, tarea: Tarea, motivo: str) -> None:
        conn.execute("INSERT INTO ai.vision_runs (status, reason, data_type, output_type, modality, eye) "
                     "VALUES ('blocked', %s, %s, %s, %s, %s)",
                     (motivo, getattr(imagen.tipo_dato, "value", "no_reconocido"), tarea.tipo.value,
                      imagen.modalidad.value, imagen.ojo))
        conn.commit()

    def _ejecutar(self, conn, ficha: Ficha, imagen: Imagen, tarea: Tarea) -> ResultadoImagen:
        adaptador = self.adaptadores[ficha.id]
        sha = ficha.checkpoint.sha256 if ficha.checkpoint else None
        nivel = ficha.nivel_validacion.value
        datos_tarea = tarea.model_dump(mode="json")
        clave = hashlib.sha256(json.dumps(
            [imagen.sha256, imagen.modalidad.value, imagen.ojo, datos_tarea, ficha.id, ficha.version, sha,
             adaptador.version_preproceso, nivel], sort_keys=True).encode()).hexdigest()

        def resultado(run_id, ms, salida=None, motivo=None, reutilizado=False) -> ResultadoImagen:
            return ResultadoImagen(
                run_id=run_id, modelo=ficha.id, version=ficha.version, checkpoint_sha256=sha,
                modalidad=imagen.modalidad, ojo=imagen.ojo, tarea=tarea,
                estado="fallida" if motivo else "completada", salida=salida, motivo=motivo,
                nivel_validacion=nivel, avisos=_avisos(ficha, nivel, salida, ficha.id in self.autorizados), duracion_ms=ms,
                reutilizado=reutilizado)

        previo = conn.execute("SELECT id, output, duration_ms FROM ai.vision_runs WHERE cache_key = %s "
                              "AND status = 'completed' ORDER BY created_at DESC LIMIT 1", (clave,)).fetchone()
        if previo:
            conn.commit()
            return resultado(previo[0], previo[2], _SALIDA.validate_python(previo[1]), reutilizado=True)

        run_id = conn.execute(
            "INSERT INTO ai.vision_runs (status, data_type, output_type, modality, eye, image_sha256, task, model, "
            "model_version, checkpoint_sha256, preprocess_version, validation_level, cache_key) "
            "VALUES ('started', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (imagen.tipo_dato.value, tarea.tipo.value, imagen.modalidad.value, imagen.ojo, imagen.sha256,
             Jsonb(datos_tarea), ficha.id, ficha.version, sha, adaptador.version_preproceso, nivel,
             clave)).fetchone()[0]
        conn.commit()

        cruda, motivo, inicio = None, None, time.perf_counter()
        try:
            adaptador.validar(imagen, tarea)
            try:
                adaptador.cargar()
                cruda = adaptador.ejecutar(imagen, tarea)
            finally:
                adaptador.liberar()  # de a un modelo en memoria, tambien si falla
            _comprobar(cruda, tarea)
        except ErrorAdaptador as exc:
            motivo = str(exc) or "fallo sin detalle"
        except Exception as exc:  # el fallo de un modelo no detiene a los demas
            motivo = f"error inesperado: {type(exc).__name__}"
        ms = round(1000 * (time.perf_counter() - inicio))

        salida = vector = None
        if motivo is None:
            salida = cruda
            if isinstance(cruda, Vector):
                vector = a_pgvector(cruda.valores)
                salida = Caracteristicas(referencia=f"ai.vision_runs/{run_id}", dimension=len(cruda.valores))
        conn.execute("UPDATE ai.vision_runs SET status = %s, reason = %s, output = %s, vector = %s::vector, "
                     "duration_ms = %s WHERE id = %s",
                     ("failed" if motivo else "completed", motivo,
                      None if salida is None else Jsonb(salida.model_dump(mode="json")), vector, ms, run_id))
        conn.commit()
        return resultado(run_id, ms, salida, motivo)


def crear_orquestador(s: Settings) -> Orquestador:
    habilitados = [m.strip() for m in s.vision_models.split(",") if m.strip()]
    registro = cargar_registro()
    sumas = {m: f.checkpoint.sha256 if f.checkpoint else None for m, f in registro.items()}
    permisos = {"RETFound": s.retfound_uso_comercial, "VisionFM": s.visionfm_uso_comercial}
    autorizados = [m for m, f in registro.items() if permisos.get(f.familia)]
    modo = Modo(s.vision_mode)
    if modo is Modo.COMERCIAL:  # basta con el permiso: no hace falta agregarlos tambien a VISION_MODELS
        habilitados += autorizados
    return Orquestador(registro, crear_adaptadores(s.vision_url, sumas), habilitados, modo, autorizados,
                       motivo_de_rechazo)
