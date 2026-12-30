"""ZIP inventados con la estructura de IDRiD y HYGD: ninguna imagen real."""
import json
import sys
import zipfile

import pytest

from app.tools import evaluate_vision as ev
from app.vision.contract import Parecido, Similitud

IMAGENES = "B. Disease Grading/1. Original Images/{}/{}.jpg"
ETIQUETAS = "B. Disease Grading/2. Groundtruths/{}. IDRiD_Disease Grading_{} Labels.csv"
GRADOS = {"IDRiD_001": 0, "IDRiD_002": 0, "IDRiD_003": 1, "IDRiD_004": 2, "IDRiD_005": 3, "IDRiD_006": 4}


def crear(ruta, grados=GRADOS, imagenes=None):
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr(IMAGENES.format("a. Training Set", "IDRiD_001"), b"entrenamiento")
        z.writestr(ETIQUETAS.format("a", "Training"), "Image name,Retinopathy grade\nIDRiD_001,4\n")
        for n in imagenes or grados:
            z.writestr(IMAGENES.format("b. Testing Set", n), b"\xff\xd8\xff" + bytes([grados.get(n, 0)]))
        z.writestr(ETIQUETAS.format("b", "Testing"), "Image name,Retinopathy grade,Risk of macular edema ,\n"
                   + "".join(f"{n},{g},0,\n" for n, g in grados.items()) + ",,,\n")
    return ruta


def test_lee_solo_las_imagenes_de_prueba(tmp_path):
    with zipfile.ZipFile(crear(tmp_path / "x.zip")) as z:
        lista = ev.leer_prueba(z)
    assert [g for _, g in lista] == list(GRADOS.values()) and all("Testing Set" in r for r, _ in lista)


@pytest.mark.parametrize("cambios", [{"imagenes": ["IDRiD_001"]}, {"grados": {"IDRiD_001": 7}},
                                     {"imagenes": [*GRADOS, "IDRiD_999"]}])
def test_etiquetas_que_no_coinciden(tmp_path, cambios):
    with zipfile.ZipFile(crear(tmp_path / "x.zip", **cambios)) as z, pytest.raises(ValueError, match="no coinciden"):
        ev.leer_prueba(z)


def test_otro_archivo(tmp_path):
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr("a.txt", "x")
        with pytest.raises(ValueError, match="estructura"):
            ev.leer_prueba(z)


@pytest.mark.parametrize("positivos, negativos, esperado", [
    ([2, 3], [0, 1], 1), ([0, 1], [2, 3], 0), ([1], [1], 0.5), ([1, 3], [2, 0], 0.75)])
def test_auroc(positivos, negativos, esperado):
    assert ev.auroc(positivos, negativos) == esperado


def test_intervalo_repetible_y_contiene_el_valor():
    r = ev.con_intervalo([3, 5, 1, 4], [2, 0, 3, 1])
    assert r == ev.con_intervalo([3, 5, 1, 4], [2, 0, 3, 1]) and r["ic95"][0] <= r["auroc"] <= r["ic95"][1]
    with pytest.raises(ValueError):
        ev.con_intervalo([1], [])


def perfecto(grado):
    return [1.0 if i == grado else 0.0 for i in range(5)]


def test_medir_descarta_segun_el_limite_inferior():
    grados = [0, 1, 2, 3, 4] * 6
    bueno = ev.medir([(g, perfecto(g)) for g in grados])
    malo = ev.medir([(g, perfecto(4 - g)) for g in grados])
    assert bueno["grado_2_o_mas"]["auroc"] == bueno["cualquier_grado"]["auroc"] == 1 and not bueno["descartado"]
    assert malo["descartado"]


class Falso:
    version_preproceso = "v"

    def motivo_no_disponible(self):
        return None

    def validar(self, imagen, tarea):
        pass

    def ejecutar(self, imagen, tarea):
        return Similitud(valores=tuple(Parecido(texto=t, coseno=c)
                                       for t, c in zip(tarea.textos, perfecto(imagen.contenido[-1]))))


def ejecutar(monkeypatch, tmp_path, *args):
    for v in ("POSTGRES_PASSWORD", "MINIO_ROOT_USER", "MINIO_ROOT_PASSWORD"):
        monkeypatch.setenv(v, "x")
    monkeypatch.setattr(ev, "CARPETA", tmp_path)
    crear(tmp_path / "B. Disease Grading.zip")
    monkeypatch.setattr(ev, "crear_adaptadores", lambda *_: {"flair": Falso()})
    monkeypatch.setattr(sys, "argv", ["x", "--salida", str(tmp_path / "r.json"), *args])
    ev.main()


def test_informe_agregado_sin_datos_por_imagen(monkeypatch, tmp_path):
    ejecutar(monkeypatch, tmp_path)
    texto = (tmp_path / "r.json").read_text(encoding="utf-8")
    informe = json.loads(texto)
    assert informe["imagenes"] == 6 and informe["grado_2_o_mas"]["auroc"] == 1
    assert "IDRiD_00" not in texto and "entrenamiento" in informe["aviso"]


def test_con_limite_no_mide_ni_escribe(monkeypatch, tmp_path, capsys):
    ejecutar(monkeypatch, tmp_path, "--limite", "2")
    assert "No es una medicion" in capsys.readouterr().out and not (tmp_path / "r.json").exists()


def test_sin_el_archivo_explica_que_falta(monkeypatch, tmp_path):
    monkeypatch.setattr(ev, "CARPETA", tmp_path)
    monkeypatch.setattr(sys, "argv", ["x"])
    with pytest.raises(SystemExit, match="0009"):
        ev.main()


# --- HYGD ---

HYGD = {"1_0": ("1", "GON+"), "1_1": ("1", "GON+"), "2_0": ("2", "GON-"), "3_0": ("3", "GON-")}


def crear_hygd(ruta, casos=HYGD, imagenes=None):
    with zipfile.ZipFile(ruta, "w") as z:
        for n in imagenes or casos:
            z.writestr(f"hygd/Images/{n}.jpg", b"\xff\xd8\xff" + bytes([casos.get(n, ("", ""))[1] == "GON+"]))
        z.writestr("hygd/Labels.csv", "Image Name,Patient,Label,Quality Score,\n"
                   + "".join(f"{n}.jpg,{p},{e},5,\n" for n, (p, e) in casos.items()))
    return ruta


def test_hygd_lee_paciente_y_etiqueta(tmp_path):
    with zipfile.ZipFile(crear_hygd(tmp_path / "x.zip")) as z:
        assert [e for _, e in ev.leer_hygd(z)] == [("1", 1), ("1", 1), ("2", 0), ("3", 0)]


@pytest.mark.parametrize("cambios, error", [
    ({"imagenes": ["1_0"]}, "no coinciden"), ({"casos": {"1_0": ("1", "otra")}}, "no coinciden"),
    ({"casos": {"1_0": ("1", "GON+"), "1_1": ("1", "GON-")}}, "etiquetas distintas")])
def test_hygd_etiquetas_no_validas(tmp_path, cambios, error):
    with zipfile.ZipFile(crear_hygd(tmp_path / "x.zip", **cambios)) as z, pytest.raises(ValueError, match=error):
        ev.leer_hygd(z)


def test_hygd_cuenta_pacientes_y_no_imagenes():
    # El paciente 1 tiene una foto mala y dos buenas: cuenta una sola vez, con su media.
    r = ev.medir_hygd([(("1", 1), [0, -1]), (("1", 1), [0, 3]), (("1", 1), [0, 4]), (("2", 0), [0, 1])])
    g = r["glaucoma_por_paciente"]
    assert (g["positivos"], g["negativos"], g["auroc"]) == (1, 1, 1) and not r["descartado"]
    assert ev.medir_hygd([(("1", 1), [1, 0]), (("2", 0), [0, 1])])["descartado"]


def test_hygd_informe_agregado(monkeypatch, tmp_path):
    crear_hygd(tmp_path / "hygd-1.1.0.zip")
    ejecutar(monkeypatch, tmp_path, "--conjunto", "hygd")
    texto = (tmp_path / "r.json").read_text(encoding="utf-8")
    assert json.loads(texto)["textos"] == ["no glaucoma", "glaucoma"] and "1_0" not in texto


def test_el_corte_se_elige_en_ajuste_y_se_mide_en_prueba():
    def r(prueba, grado, punto):
        return (prueba, grado), [0, 0, punto, punto, punto]

    ajuste = [r(False, 2, i / 10) for i in range(1, 11)] + [r(False, 0, 5)]
    prueba = [r(True, 2, 0.3), r(True, 4, 0.1), r(True, 0, 0.1), r(True, 1, 0.9)]
    m = ev.medir_corte(ajuste + prueba)
    assert m["corte"] == 0.2  # senala a 9 de los 10 enfermos de ajuste
    assert (m["sensibilidad"]["valor"], m["especificidad"]["valor"], m["descartado"]) == (0.5, 0.5, True)
    assert m["sin_senalar_por_grado"] == {"0": "1 de 1", "1": "0 de 1", "2": "0 de 1", "3": "0 de 0", "4": "1 de 1"}


def test_intervalo_de_una_proporcion():
    assert ev.proporcion(9, 10) == {"valor": 0.9, "aciertos": 9, "total": 10, "ic95": [0.596, 0.982]}
