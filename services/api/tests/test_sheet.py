import json
import os
import re

os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("MINIO_ROOT_USER", "test")
os.environ.setdefault("MINIO_ROOT_PASSWORD", "test-test-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.cases.sheet import MAX_BYTES, interpretar  # noqa: E402
from app.main import app  # noqa: E402
from app.tools.make_sheet import crear_pdf, lineas_de  # noqa: E402
from app.web.router import CARPETA  # noqa: E402

cliente = TestClient(app)
PDF = {"content-type": "application/pdf"}


def subir(*lineas):
    return cliente.post("/cases/sheet", content=crear_pdf(list(lineas)), headers=PDF)


def test_los_18_casos_vuelven_iguales_y_sin_diagnostico(synthetic_dir):
    rutas = sorted((synthetic_dir / "casos").glob("*.json"))
    assert rutas
    for ruta in rutas:
        c = json.loads(ruta.read_text(encoding="utf-8"))
        r = subir(*lineas_de(c))
        assert r.status_code == 200, (ruta.name, r.text)
        j = r.json()
        assert j["no_cargado"] == [] and j["avisos"] == [], (ruta.name, j)
        f, e = j["campos"], c["examen"]
        assert (f["edad_rango"], f["motivo_consulta"]) == (c["edad_rango"], c["motivo_consulta"])
        assert f.get("sexo", "desconocido") == c["sexo"]
        for campo in ("agudeza_visual", "segmento_anterior", "fondo_de_ojo", "presion_intraocular_mmHg", "excavacion_papilar"):
            for ojo in ("OD", "OI"):
                v = (e.get(campo) or {}).get(ojo)
                leido = f.get(f"{campo}.{ojo}")
                assert (leido is None) if v is None else (leido == v if isinstance(v, str) else float(leido) == v), (ruta.name, campo, ojo)
        assert f.get("estudios", "").split("\n") == ([x.strip(" .") for x in c.get("estudios") or []] or [""])
        assert c["diagnostico_confirmado"] not in "\n".join(f.values())


def test_abreviaturas_y_titulos_en_su_propia_linea():
    h = interpretar("HOJA CLÍNICA\nEdad: 64 años\nSexo: varón\nMC: Ve borroso\nSÍNTOMAS\n- halos\n- dolor leve\n"
                    "AV OD 20/40\nAV OI 20/30\nPIO: OD 28 mmHg / OI 25,5\nC/D: OD 0,8 OI 0,7\n"
                    "Fondo de ojo\nOD: papila pálida\nOI: normal\nAlergias: penicilina\nEstudios:\nOCT: normal")
    assert h.no_cargado == [] and h.campos == {
        "edad_rango": "60-69", "sexo": "M", "motivo_consulta": "Ve borroso", "sintomas": "halos\ndolor leve",
        "agudeza_visual.OD": "20/40", "agudeza_visual.OI": "20/30", "presion_intraocular_mmHg.OD": "28",
        "presion_intraocular_mmHg.OI": "25.5", "excavacion_papilar.OD": "0.8", "excavacion_papilar.OI": "0.7",
        "fondo_de_ojo.OD": "papila pálida", "fondo_de_ojo.OI": "normal", "antecedentes": "Alergia: penicilina",
        "estudios": "OCT: normal"}


def test_nombrar_el_otro_ojo_no_cambia_el_dato_de_ojo():
    h = interpretar("Fondo de ojo OD: excavación mayor que en OI, sin hemorragias")
    assert h.campos == {"fondo_de_ojo.OD": "excavación mayor que en OI, sin hemorragias"}
    h = interpretar("Fondo de ojo: OD papila más pálida que en OI; OI normal")
    assert h.campos == {"fondo_de_ojo.OD": "papila más pálida que en OI", "fondo_de_ojo.OI": "normal"}


@pytest.mark.parametrize("linea", [
    "PIO: 28/25", "Fondo de ojo: normal", "PIO OD: <21", "PIO OD: 18-20", "PIO OD: 280", "C/D OD: 8", "Edad: adulto",
    "Edad: 58-64", "Sexo: x", "Ocupación: carpintero"])
def test_lo_dudoso_se_muestra_y_no_se_carga(linea):
    h = interpretar(linea)
    assert h.campos == {} and len(h.no_cargado) == 1


def test_dos_valores_distintos_no_se_eligen():
    h = interpretar("PIO OD: 18\nPIO OD: 40")
    assert h.campos == {} and h.no_cargado == ["Presión intraocular OD: la hoja da valores distintos (18 y 40)"]


def test_el_diagnostico_no_se_carga_ni_se_devuelve():
    h = interpretar("Motivo: dolor\nDiagnóstico: glaucoma agudo\ncon edema: marcado\nPlan: láser")
    assert h.campos == {"motivo_consulta": "dolor"} and len(h.avisos) == 1
    assert not re.search("glaucoma|edema|láser", h.model_dump_json())


def test_un_rotulo_desconocido_corta_el_campo_anterior():
    h = interpretar("Motivo: dolor\nObra social: x\nlinea suelta")
    assert h.campos == {"motivo_consulta": "dolor"} and h.no_cargado == ["Obra social: x", "linea suelta"]


def test_datos_personales_rechazan_la_hoja_sin_mostrarla():
    r = subir("Paciente: Zutano Ficticio", "Motivo de consulta: dolor")
    assert r.status_code == 422 and "datos personales" in r.json()["detail"] and "Zutano" not in r.text


@pytest.mark.parametrize("contenido, cabecera, codigo", [
    (b"no es un pdf", PDF, 422), (crear_pdf([], titulo=""), PDF, 422), (crear_pdf(["x"] * 44 * 6), PDF, 422),
    (b"x" * (MAX_BYTES + 1), PDF, 413), (crear_pdf(["x"]), {"content-type": "text/plain"}, 415)])
def test_archivos_no_admitidos(contenido, cabecera, codigo):
    assert cliente.post("/cases/sheet", content=contenido, headers=cabecera).status_code == codigo


def test_todo_campo_que_devuelve_existe_en_el_formulario(synthetic_dir):
    html = (CARPETA / "index.html").read_text(encoding="utf-8")
    nombres = set(re.findall(r'name="([^"]+)"', html))
    for ruta in (synthetic_dir / "casos").glob("*.json"):
        assert set(subir(*lineas_de(json.loads(ruta.read_text(encoding="utf-8")))).json()["campos"]) <= nombres


LARGA = "excavación amplia del nervio óptico con adelgazamiento, bastante mayor que en"


@pytest.mark.parametrize("texto", [f"Fondo de ojo: OD {LARGA}\nOI, sin hemorragias", f"Fondo de ojo OD: {LARGA}\nOI, sin hemorragias",
                                   "Fondo de ojo OD: pálido\nOI normal"])
def test_si_no_queda_claro_el_ojo_no_se_carga(texto):
    h = interpretar(texto)
    assert h.campos == {} and len(h.no_cargado) == 1


def test_un_renglon_que_sigue_abajo_no_se_parte_en_dos():
    h = interpretar("Estudios: OCT macular del ojo izquierdo con líquido subretiniano y una membrana\nneovascular\nCampimetría normal")
    assert h.campos["estudios"].split("\n") == [
        "OCT macular del ojo izquierdo con líquido subretiniano y una membrana neovascular", "Campimetría normal"]


@pytest.mark.parametrize("cabecera, od", [("Ojo derecho Ojo izquierdo", 0), ("OD OI", 0), ("Derecho (OD) Izquierdo (OI)", 0), ("OI OD", 1)])
def test_tabla_por_ojo_segun_el_orden_de_las_columnas(cabecera, od):
    h = interpretar(f"Medicación\nEnalapril\nExamen\n{cabecera}\nAgudeza visual 20/30 20/200\nPresión (mmHg) 15 16\n"
                    "Excavación papilar 0,3\nFondo de ojo Drusas en la mácula Normal\nEstudios\nOCT: normal")
    ojos = ("OD", "OI") if od == 0 else ("OI", "OD")
    assert h.campos == {"medicacion": "Enalapril", "estudios": "OCT: normal",
                        f"agudeza_visual.{ojos[0]}": "20/30", f"agudeza_visual.{ojos[1]}": "20/200",
                        f"presion_intraocular_mmHg.{ojos[0]}": "15", f"presion_intraocular_mmHg.{ojos[1]}": "16"}
    assert len(h.no_cargado) == 2  # una sola excavacion y textos sin separar: no se sabe de que ojo son


def test_sin_encabezado_una_fila_no_se_asigna_ni_ensucia_el_campo_anterior():
    h = interpretar("Medicación: Enalapril\nAgudeza visual 20/30 20/200")
    assert h.campos == {"medicacion": "Enalapril"} and len(h.no_cargado) == 1


def test_edad_y_sexo_en_la_misma_linea():
    assert interpretar("Edad: 67 años   Sexo: Mujer").campos == {"edad_rango": "60-69", "sexo": "F"}
