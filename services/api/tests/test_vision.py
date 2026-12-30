import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import psycopg
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.gateway.policy import TipoDato
from app.migrate import apply_migrations
from app.tools.try_vision import coseno, dibujar, dibujar_oct
from app.vision.adapters import (EN_SERVICIO, AdaptadorServicio, AdaptadorSimulado, ErrorAdaptador,
                                 crear_adaptadores)
from app.vision.contract import (Caracteristicas, Clase, Clasificacion, Imagen, Modalidad, NivelValidacion, Parecido,
                                 ResultadoImagen, Similitud, Tarea, Vector)
from app.vision.registry import Ficha, Modo, cargar_registro
from app.vision.service import AnalisisBloqueado, ImagenInsuficiente, Orquestador, SinModelo, crear_orquestador

PNG = b"\x89PNG\r\n\x1a\n" + b"imagen sintetica"
RASGOS = Tarea(tipo="caracteristicas")
PARECIDO = Tarea(tipo="similitud", textos=("papila normal", "excavacion aumentada"))
CLASES = Tarea(tipo="clasificacion", objetivo="prueba")
INV, COM = Modo.INVESTIGACION, Modo.COMERCIAL


def imagen(contenido=PNG, tipo=TipoDato.IMAGEN_SINTETICA, modalidad=Modalidad.FONDO_DE_OJO, ojo="OD"):
    return Imagen(contenido, modalidad, ojo, tipo)


def ficha(id="m", **cambios) -> Ficha:
    licencia = {"estado": "revisada", "licencia": "Apache 2.0", "url": "https://ejemplo.invalid"}
    base = dict(
        id=id, familia="f", version="1", estado="disponible", modalidades=["fondo_de_ojo"],
        tareas=[{"tipo": "caracteristicas"}, {"tipo": "similitud"}, {"tipo": "clasificacion", "objetivo": "prueba"}],
        checkpoint={"ubicacion": "x", "sha256": "a" * 64}, framework="x", dependencias=[], hardware="x",
        licencias=dict.fromkeys(("codigo", "pesos", "pesos_ajustados", "datos_entrenamiento", "datos_evaluacion",
                                 "dependencias"), licencia),
        uso_comercial="verificado", nivel_validacion="investigacion")
    return Ficha.model_validate(base | cambios)


class Espia(AdaptadorSimulado):
    def __init__(self, devuelve=None, error=None, no_disponible=None):
        self.devuelve, self.error, self.no_disponible, self.pasos = devuelve, error, no_disponible, []

    def motivo_no_disponible(self):
        return self.no_disponible

    def cargar(self):
        self.pasos.append("cargar")

    def liberar(self):
        self.pasos.append("liberar")

    def ejecutar(self, imagen, tarea):
        self.pasos.append("ejecutar")
        if self.error:
            raise self.error
        return self.devuelve or super().ejecutar(imagen, tarea)


def orquestador(adaptadores, modo=INV, fichas=None, habilitados=None):
    fichas = fichas or [ficha(m) for m in adaptadores]
    return Orquestador({f.id: f for f in fichas}, adaptadores, habilitados or [f.id for f in fichas], modo)


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


def filas(conn, columnas="status, reason"):
    return conn.execute(f"SELECT {columnas} FROM ai.vision_runs ORDER BY created_at").fetchall()


# --- Contrato ---

@pytest.mark.parametrize("datos", [
    {"tipo": "clasificacion"}, {"tipo": "similitud"}, {"tipo": "caracteristicas", "objetivo": "glaucoma"},
    {"tipo": "caracteristicas", "textos": ("a",)}, {"tipo": "similitud", "textos": ("a", "a")},
    {"tipo": "similitud", "textos": (" ",)}, {"tipo": "diagnostico"}])
def test_tarea_incoherente(datos):
    with pytest.raises(ValidationError):
        Tarea.model_validate(datos)


def test_similitud_y_clasificacion_no_son_intercambiables():
    with pytest.raises(ValidationError):
        Similitud.model_validate({"valores": [{"texto": "a", "probabilidad": 0.9}]})
    with pytest.raises(ValidationError):
        Clasificacion.model_validate({"objetivo": "x", "calibrada": True, "clases": [{"nombre": "a", "coseno": 0.9}] * 2})
    assert "probabilidad" not in json.dumps(Similitud.model_json_schema())


@pytest.mark.parametrize("valor", [1.2, -1.2, float("nan")])
def test_un_coseno_fuera_de_rango_se_rechaza(valor):
    with pytest.raises(ValidationError):
        Parecido(texto="a", coseno=valor)


def test_ningun_modelo_puede_atribuirse_la_conclusion_del_medico():
    assert {n.value for n in NivelValidacion} == {
        "investigacion", "experimental", "validado_tecnicamente", "validado_clinicamente"}


# --- Registro ---

def test_registro_versionado():
    r = cargar_registro()
    assert {"flair", "retfound-cfp", "retfound-oct", "visionfm-fundus", "ret-clip", "dinov2-base"} <= set(r)
    # Ninguno tiene derechos comerciales verificados.
    assert [f.id for f in r.values() if f.estado == "disponible"] == ["simulado", "flair", "retfound-cfp", "retfound-oct",
                                                                      "visionfm-fundus", "visionfm-oct"]
    assert not [f.id for f in r.values() if f.uso_comercial == "verificado"]
    assert all(f.nivel_validacion is NivelValidacion.INVESTIGACION for f in r.values())


def test_no_se_verifica_el_uso_comercial_con_licencias_sin_revisar():
    licencias = ficha().licencias.model_dump() | {"datos_entrenamiento": {"estado": "sin_revisar"}}
    with pytest.raises(ValidationError, match="sin revisar"):
        ficha(licencias=licencias)
    assert ficha(licencias=licencias, uso_comercial="sin_verificar")


@pytest.mark.parametrize("cambios", [
    {"checkpoint": None}, {"checkpoint": {"ubicacion": "x"}}, {"tareas": [{"tipo": "clasificacion"}]},
    {"licencias": {"codigo": {"estado": "revisada"}}}])
def test_ficha_incompleta(cambios):
    with pytest.raises(ValidationError):
        ficha(**cambios)


def test_registro_con_modelos_repetidos(tmp_path):
    ruta = tmp_path / "r.json"
    ruta.write_text(json.dumps([ficha().model_dump(mode="json")] * 2), encoding="utf-8")
    with pytest.raises(ValueError, match="repetidos"):
        cargar_registro(ruta)


# --- Seleccion ---

@pytest.mark.parametrize("cambios, modo, motivo", [
    ({}, COM, None),
    ({"uso_comercial": "sin_verificar"}, COM, "derechos comerciales sin verificar"),
    ({"uso_comercial": "prohibido"}, COM, "derechos comerciales sin verificar"),
    ({"uso_comercial": "sin_verificar"}, INV, None),
    ({"simulado": True}, COM, "es un modelo simulado"),
    ({"estado": "bloqueado"}, INV, "estado bloqueado"),
    ({"modalidades": ["oct"]}, INV, "no admite fondo_de_ojo"),
    ({"tareas": [{"tipo": "similitud"}]}, INV, "no realiza esa tarea")])
def test_seleccion(cambios, modo, motivo):
    elegidos, excluidos = orquestador({"m": Espia()}, modo, [ficha(**cambios)]).seleccionar(imagen(), RASGOS)
    assert excluidos == ({"m": motivo} if motivo else {}) and len(elegidos) == (0 if motivo else 1)


def test_solo_clasifica_aquello_para_lo_que_se_entreno():
    otra = Tarea(tipo="clasificacion", objetivo="glaucoma")
    assert orquestador({"m": Espia()}).seleccionar(imagen(), otra)[1] == {"m": "no realiza esa tarea"}


def test_el_orden_lo_da_la_configuracion_y_se_salta_lo_no_disponible(db):
    a = {"a": Espia(), "b": Espia(), "c": Espia(no_disponible="faltan los pesos")}
    fichas = [ficha(m) for m in "abc"]
    for orden, esperado in (("ab", "a"), ("ba", "b"), ("cb", "b")):
        assert orquestador(a, fichas=fichas, habilitados=list(orden)).analizar(db, imagen(), RASGOS)[0].modelo == esperado


def test_un_modelo_sin_adaptador_no_se_usa(db):
    with pytest.raises(SinModelo, match="no tiene adaptador"):
        orquestador({}, fichas=[ficha()]).analizar(db, imagen(), RASGOS)
    assert filas(db, "status, image_sha256, task") == [("blocked", None, None)]


def test_habilitar_un_modelo_desconocido_es_un_error():
    with pytest.raises(ValueError, match="no estan en el registro: x"):
        orquestador({}, fichas=[ficha()], habilitados=["x"])


# --- Politica de datos ---

@pytest.mark.parametrize("tipo", [TipoDato.IMAGEN_REAL, TipoDato.CASO_SINTETICO, "otra_cosa"])
def test_solo_se_analizan_imagenes_sinteticas(db, tipo):
    espia = Espia()
    with pytest.raises(AnalisisBloqueado):
        orquestador({"m": espia}).analizar(db, imagen(tipo=tipo), RASGOS)
    assert espia.pasos == [] and filas(db, "status, image_sha256, task, model") == [("blocked", None, None, None)]


def test_bloquea_datos_personales_en_los_textos_sin_guardarlos(db):
    with pytest.raises(AnalisisBloqueado):
        orquestador({"m": Espia()}).analizar(db, imagen(), Tarea(tipo="similitud", textos=("ana@ejemplo.invalid",)))
    assert "ana@" not in str(filas(db, "vision_runs::text"))


def test_la_base_impide_analizar_una_imagen_real(db):
    orquestador({"m": Espia()}).analizar(db, imagen(), PARECIDO)
    with pytest.raises(psycopg.errors.CheckViolation, match="only_synthetic_images"):
        db.execute("UPDATE ai.vision_runs SET data_type = 'imagen_real'")


# --- Ejecucion ---

def test_caracteristicas_devuelve_una_referencia_y_guarda_el_vector(db):
    r, = orquestador({"m": Espia()}).analizar(db, imagen(), RASGOS)
    assert r.salida == Caracteristicas(referencia=f"ai.vision_runs/{r.run_id}", dimension=8)
    assert filas(db, "status, vector_dims(vector), model, model_version, checkpoint_sha256, eye, validation_level") == [
        ("completed", 8, "m", "1", "a" * 64, "OD", "investigacion")]


@pytest.mark.parametrize("tarea, aviso", [(PARECIDO, "no es una probabilidad"), (CLASES, "sin calibrar")])
def test_cada_salida_lleva_su_aviso(db, tarea, aviso):
    r, = orquestador({"m": Espia()}).analizar(db, imagen(), tarea)
    assert r.salida.tipo == tarea.tipo.value and any(aviso in a for a in r.avisos)
    assert "No es un diagnostico" in r.avisos[0] and filas(db, "vector") == [(None,)]


def test_el_modelo_simulado_se_identifica(db):
    r, = orquestador({"m": Espia()}, fichas=[ficha(simulado=True)]).analizar(db, imagen(), RASGOS)
    assert any("simulada" in a for a in r.avisos)


SIMILITUD_DE_OTRO = Similitud(valores=(Parecido(texto="otro", coseno=0.1),))
DE_GLAUCOMA = Clasificacion(objetivo="glaucoma", calibrada=True,
                            clases=(Clase(nombre="a", probabilidad=1), Clase(nombre="b", probabilidad=0)))


@pytest.mark.parametrize("tarea, devuelve", [
    (CLASES, SIMILITUD_DE_OTRO), (PARECIDO, SIMILITUD_DE_OTRO), (CLASES, DE_GLAUCOMA), (RASGOS, DE_GLAUCOMA),
    (PARECIDO, Vector(valores=(1.0,)))])
def test_una_salida_que_no_corresponde_es_un_fallo(db, tarea, devuelve):
    r, = orquestador({"m": Espia(devuelve)}).analizar(db, imagen(), tarea)
    assert (r.estado, r.motivo, r.salida) == ("fallida", "la salida no corresponde a la tarea", None)


def test_el_fallo_de_un_modelo_no_detiene_a_los_demas(db):
    a = {"a": Espia(error=KeyError("dato clinico")), "b": Espia(error=ErrorAdaptador("sin memoria")), "c": Espia()}
    r = orquestador(a).analizar(db, imagen(), RASGOS, comparar=True)
    assert [(x.modelo, x.estado) for x in r] == [("a", "fallida"), ("b", "fallida"), ("c", "completada")]
    assert filas(db) == [("failed", "error inesperado: KeyError"), ("failed", "sin memoria"), ("completed", None)]
    assert all(x.pasos == ["cargar", "ejecutar", "liberar"] for x in a.values())


def test_comparar_modelos_es_solo_para_investigacion(db):
    with pytest.raises(ValueError, match="investigacion"):
        orquestador({"m": Espia()}, COM).analizar(db, imagen(), RASGOS, comparar=True)


def test_un_archivo_que_no_es_imagen_falla_sin_cargar_el_modelo(db):
    espia = Espia()
    r, = orquestador({"m": espia}).analizar(db, imagen(b"%PDF-1.7"), RASGOS)
    assert r.motivo == "el archivo no es PNG ni JPEG" and espia.pasos == []


def test_el_uso_se_registra_antes_de_la_inferencia(db):
    class Mira(Espia):
        def cargar(self):
            self.visto = filas(db, "status")

    m = Mira()
    orquestador({"m": m}).analizar(db, imagen(), RASGOS)
    assert m.visto == [("started",)]


# --- Reutilizacion ---

def test_no_repite_una_inferencia_ya_hecha(db):
    espia = Espia()
    o = orquestador({"m": espia})
    uno, dos = (o.analizar(db, imagen(), PARECIDO)[0] for _ in range(2))
    assert (uno.reutilizado, dos.reutilizado) == (False, True) and len(filas(db)) == 1
    assert dos == uno.model_copy(update={"reutilizado": True}) and espia.pasos.count("ejecutar") == 1


def test_repite_si_cambia_algo_que_influye(db):
    o = orquestador({"m": Espia()})
    o.analizar(db, imagen(), RASGOS)
    nuevo_preproceso = Espia()
    nuevo_preproceso.version_preproceso = "otro"
    for otro, img, tarea in [
            (o, imagen(PNG + b"x"), RASGOS), (o, imagen(ojo="OI"), RASGOS), (o, imagen(), PARECIDO),
            (orquestador({"m": Espia()}, fichas=[ficha(version="2")]), imagen(), RASGOS),
            (orquestador({"m": Espia()}, fichas=[ficha(checkpoint={"ubicacion": "x", "sha256": "b" * 64})]),
             imagen(), RASGOS),
            (orquestador({"m": nuevo_preproceso}), imagen(), RASGOS)]:
        assert otro.analizar(db, img, tarea)[0].reutilizado is False


def test_un_fallo_no_se_reutiliza(db):
    assert orquestador({"m": Espia(error=ErrorAdaptador("x"))}).analizar(db, imagen(), RASGOS)[0].estado == "fallida"
    r, = orquestador({"m": Espia()}).analizar(db, imagen(), RASGOS)
    assert r.estado == "completada" and not r.reutilizado


def test_perder_los_derechos_impide_usar_tambien_lo_ya_calculado(db):
    orquestador({"m": Espia()}, COM).analizar(db, imagen(), RASGOS)
    with pytest.raises(SinModelo, match="derechos comerciales"):
        orquestador({"m": Espia()}, COM, [ficha(uso_comercial="sin_verificar")]).analizar(db, imagen(), RASGOS)


# --- Adaptador del servicio local ---

@pytest.fixture
def servicio():
    """Imita a services/vision. 'respuestas' define que contesta cada ruta."""
    class Falso(BaseHTTPRequestHandler):
        def _contestar(self):
            largo = int(self.headers.get("Content-Length", 0))
            srv.pedidos.append((self.path, json.loads(self.rfile.read(largo)) if largo else None))
            codigo, cuerpo = srv.respuestas[self.path]
            self.send_response(codigo)
            self.end_headers()
            self.wfile.write(cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode())

        do_GET = do_POST = _contestar

        def log_message(self, *_):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Falso)
    srv.url, srv.pedidos = f"http://127.0.0.1:{srv.server_port}", []
    srv.respuestas = {"/models": (200, {"m": {"faltan": [], "version_preproceso": "v1"}}),
                      "/infer": (200, {"valores": [0.5, -0.25], "version_preproceso": "v1"})}
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def remoto(servicio, sha="a" * 64):
    return AdaptadorServicio(servicio.url, "m", "v1", sha)


def test_servicio_circuito_completo(db, servicio):
    o = orquestador({"m": remoto(servicio)})
    parecido, rasgos = (o.analizar(db, imagen(), t)[0] for t in (PARECIDO, RASGOS))
    assert [(v.texto, v.coseno) for v in parecido.salida.valores] == [(PARECIDO.textos[0], 0.5), (PARECIDO.textos[1], -0.25)]
    assert rasgos.salida.dimension == 2
    pedido = next(c for r, c in servicio.pedidos if r == "/infer")
    assert (pedido["modelo"], pedido["checkpoint_sha256"], pedido["textos"]) == ("m", "a" * 64, list(PARECIDO.textos))


@pytest.mark.parametrize("estado, motivo", [
    ({}, "no lo conoce"), ({"m": {"faltan": ["x.pth"], "version_preproceso": "v1"}}, "faltan archivos: x.pth"),
    ({"m": {"faltan": [], "version_preproceso": "v2"}}, "otra version")])
def test_servicio_sin_el_modelo_listo(servicio, estado, motivo):
    servicio.respuestas["/models"] = (200, estado)
    assert motivo in remoto(servicio).motivo_no_disponible()


def test_servicio_apagado_o_sin_sha():
    assert "no responde" in AdaptadorServicio("http://127.0.0.1:1", "m", "v1", "a" * 64).motivo_no_disponible()
    assert "SHA-256" in AdaptadorServicio("http://127.0.0.1:1", "m", "v1", None).motivo_no_disponible()


@pytest.mark.parametrize("respuesta, motivo", [
    ((422, {"detail": "los pesos no son los del registro"}), "los pesos no son los del registro"),
    ((422, {"detail": [{"input": "dato clinico"}]}), "el servicio respondio 422"),
    ((200, b"no es json"), "el servicio de imagen no responde"),
    ((200, {"valores": [0.5], "version_preproceso": "v1"}), "respuesta no valida"),
    ((200, {"valores": [0.5, 7], "version_preproceso": "v1"}), "respuesta no valida"),
    ((200, {"valores": [0.5, 0.1], "version_preproceso": "v2"}), "respuesta no valida")])
def test_un_error_del_servicio_queda_como_fallida(db, servicio, respuesta, motivo):
    servicio.respuestas["/infer"] = respuesta
    r, = orquestador({"m": remoto(servicio)}).analizar(db, imagen(), PARECIDO)
    assert r.estado == "fallida" and motivo in r.motivo and "clinico" not in r.motivo


def test_una_imagen_real_no_llega_al_servicio(db, servicio):
    with pytest.raises(AnalisisBloqueado):
        orquestador({"m": remoto(servicio)}).analizar(db, imagen(tipo=TipoDato.IMAGEN_REAL), RASGOS)
    assert servicio.pedidos == []


def test_los_modelos_del_servicio_estan_en_el_registro():
    r = cargar_registro()
    assert set(EN_SERVICIO) <= set(r) and set(crear_adaptadores("http://vision:8100", {})) == {"simulado", *EN_SERVICIO}
    assert all(t.tipo.value != "clasificacion" for m in EN_SERVICIO for t in r[m].tareas)


def test_los_dibujos_de_prueba_son_png_distintos_y_repetibles():
    dibujos = [dibujar(x) for x in (None, "exudados", "hemorragias")] + [dibujar_oct(x) for x in (None, "liquido")]
    assert len(set(dibujos)) == 5 and dibujar() == dibujos[0] and dibujar_oct() == dibujos[3]
    assert coseno([1, 0], [2, 0]) == 1 and coseno([1, 0], [0, 3]) == 0
    assert all(b.startswith(b"\x89PNG\r\n\x1a\n") for b in dibujos)


# --- Configuracion real ---

BASE = {"postgres_password": "x", "minio_root_user": "x", "minio_root_password": "x"}


def test_por_defecto_no_hay_modelos_y_el_modo_es_comercial(db):
    s = Settings(**BASE)
    assert (s.vision_models, s.vision_mode) == ("", "comercial")
    with pytest.raises(SinModelo, match="no hay modelos habilitados"):
        crear_orquestador(s).analizar(db, imagen(), RASGOS)


def test_todos_los_modelos_del_registro_estan_excluidos_en_modo_comercial(db):
    todos = ",".join(cargar_registro())
    with pytest.raises(SinModelo):
        crear_orquestador(Settings(**BASE, vision_models=todos)).analizar(db, imagen(), RASGOS)


@pytest.mark.parametrize("valor, esperado", [
    ("si", True), ("sí", True), ("SI", True), ("true", True), ("no", False), ("", False), (" No ", False)])
def test_el_permiso_comercial_se_escribe_si_o_no(monkeypatch, valor, esperado):
    monkeypatch.setenv("RETFOUND_USO_COMERCIAL", valor)
    s = Settings(**BASE)
    assert s.retfound_uso_comercial is esperado and s.visionfm_uso_comercial is False


def test_un_permiso_mal_escrito_es_un_error():
    with pytest.raises(ValidationError):
        Settings(**BASE, retfound_uso_comercial="quizas")


def excluidos(**cambios) -> dict[str, str]:
    return crear_orquestador(Settings(**BASE, **cambios)).seleccionar(imagen(), RASGOS)[1]


def test_el_permiso_habilita_solo_esa_familia_en_modo_comercial(monkeypatch):
    sin_verificar = "derechos comerciales sin verificar"
    monkeypatch.setattr(AdaptadorServicio, "motivo_no_disponible", lambda _: None)
    assert excluidos() == {}  # sin permiso ni VISION_MODELS no hay nada habilitado
    assert excluidos(vision_models="retfound-cfp,flair") == {"retfound-cfp": sin_verificar, "flair": sin_verificar}
    o = crear_orquestador(Settings(**BASE, vision_models="flair", retfound_uso_comercial="si"))
    elegidos, fuera = o.seleccionar(imagen(), RASGOS)
    assert [f.id for f in elegidos] == ["retfound-cfp"]
    assert fuera == {"flair": sin_verificar, "retfound-oct": "no admite fondo_de_ojo"}


def test_el_permiso_no_saltea_las_demas_condiciones(db):
    f = ficha(uso_comercial="prohibido")
    for cambios, motivo in (({"estado": "bloqueado"}, "estado bloqueado"), ({"simulado": True}, "es un modelo simulado")):
        o = Orquestador({"m": ficha(uso_comercial="prohibido", **cambios)}, {"m": Espia()}, ["m"], COM, ["m"])
        assert o.seleccionar(imagen(), RASGOS)[1] == {"m": motivo}
    o = Orquestador({"m": f}, {"m": Espia()}, ["m"], COM, ["m"])
    with pytest.raises(AnalisisBloqueado):
        o.analizar(db, imagen(tipo=TipoDato.IMAGEN_REAL), RASGOS)
    r, = o.analizar(db, imagen(), RASGOS)
    assert r.nivel_validacion == "investigacion" and any("autorizacion declarada" in a for a in r.avisos)


def test_circuito_completo_con_el_simulado(db):
    o = crear_orquestador(Settings(**BASE, vision_models="retfound-cfp, simulado", vision_mode="investigacion"))
    r, = o.analizar(db, imagen(dibujar()), CLASES)
    assert isinstance(r, ResultadoImagen) and r.modelo == "simulado" and r.checkpoint_sha256 is None


def test_una_imagen_inservible_no_llega_al_modelo(db):
    o = crear_orquestador(Settings(**BASE, vision_models="simulado", vision_mode="investigacion"))
    for contenido, motivo in ((dibujar_oct(), "no parece una foto en color"), (PNG, "no se puede leer")):
        with pytest.raises(ImagenInsuficiente, match=motivo):
            o.analizar(db, imagen(contenido), CLASES)
    assert [e for e, _ in filas(db)] == ["blocked", "blocked"]


@pytest.mark.parametrize("url", ["https://ejemplo.invalid", "http://vision.ejemplo.invalid:8100", "http://192.168.0.5:8100"])
def test_el_servicio_de_imagen_debe_ser_local(url):
    with pytest.raises(ValidationError, match="VISION_URL"):
        Settings(**BASE, vision_url=url)


def test_modo_no_valido():
    with pytest.raises(ValidationError):
        Settings(**BASE, vision_mode="produccion")
