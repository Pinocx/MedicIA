"""Con vectores inventados: ninguna imagen de pacientes."""
import io
import random
import zipfile

import pytest
from PIL import Image

from app.tools import evaluate_vectors as ev


def datos(separacion: float, n: int = 60):
    azar = random.Random(1)  # la senal cambia la direccion del vector: su largo no se usa
    casos = [(f"p{i // 2}", int(i // 2 % 3 > 0)) for i in range(n)]  # dos fotos por paciente
    return [[azar.gauss(5, 1), azar.gauss(separacion * e, 1)] + [azar.gauss(0, 1) for _ in range(6)] for _, e in casos], casos


def test_resuelve_un_sistema():
    a = [[4.0, 2.0, 0.5], [2.0, 5.0, 1.0], [0.5, 1.0, 3.0]]
    x = ev._resolver(a, [1.0, 2.0, 3.0])
    assert [sum(p * q for p, q in zip(f, x)) for f in a] == pytest.approx([1, 2, 3])


def test_cada_paciente_esta_en_una_sola_parte_y_los_enfermos_se_reparten():
    _, casos = datos(0)
    r = ev.repartir_pacientes(casos)
    assert set(r) == {p for p, _ in casos} and r == ev.repartir_pacientes(casos[::-1])
    enfermos = [sum(e for p, e in set(casos) if r[p] == k) for k in range(ev.PARTES)]
    assert max(enfermos) - min(enfermos) <= 1


def test_distingue_una_senal_real_del_azar():
    for separacion, minimo, maximo in ((6, 0.95, 1), (0, 0.2, 0.75)):
        vectores, casos = datos(separacion)
        assert minimo <= ev.resumir(ev.por_paciente(casos, ev.puntuar(vectores, casos)))["auroc"] <= maximo


def test_un_paciente_no_influye_en_su_propia_puntuacion():
    """Cambiar la etiqueta de un paciente no puede cambiar como se lo puntua."""
    vectores, casos = datos(2)
    parte = ev.repartir_pacientes(casos)
    otros = [(p, 1 - e) if p == "p0" else (p, e) for p, e in casos]
    a, b = ev.puntuar(vectores, casos, parte), ev.puntuar(vectores, otros, parte)
    assert a[:2] == b[:2] and a[2:] != b[2:]


def test_diferencia_pareada():
    vectores, casos = datos(6)
    r = ev.por_paciente(casos, ev.puntuar(vectores, casos))
    assert ev.diferencia(r, r) == {"diferencia": 0, "ic95": [0, 0]}
    assert ev.diferencia(r, {c: -v for c, v in r.items()})["ic95"][0] > 0


def test_la_miniatura_no_conserva_detalles():
    img = Image.new("RGB", (800, 800), (200, 100, 0))
    img.putpixel((400, 400), (0, 0, 255))
    b = io.BytesIO()
    img.save(b, "PNG")
    v, medidas = ev.miniatura(b.getvalue())
    assert len(v) == 193 and medidas == (800, 800) and v[:3] == pytest.approx([200 / 255, 100 / 255, 0], abs=0.01)

def test_idrid_respeta_el_reparto_de_sus_autores():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for grupo, grados in (("Training", (0, 1, 2)), ("Testing", (4, 0))):
            z.writestr(f"g/{grupo} Labels.csv", "Image name,Retinopathy grade\n" + "".join(
                f"IDRiD_{i},{g}\n" for i, g in enumerate(grados)))
            for i in range(len(grados)):
                z.writestr(f"o/{grupo} Set/IDRiD_{i}.jpg", b"x")
    lista, parte = ev.leer_idrid(zipfile.ZipFile(b))
    assert [(e, parte[r]) for r, (_, e) in lista] == [(1, 0), (0, 0), (0, 1), (0, 1), (1, 1)]


def test_solo_puntua_las_partes_pedidas():
    vectores, casos = datos(2)
    parte = ev.repartir_pacientes(casos)
    puntos = ev.puntuar(vectores, casos, parte, (0,))
    assert all((x != 0) == (parte[p] == 0) for x, (p, _) in zip(puntos, casos))


def octdl(*rutas):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for r in rutas:
            z.writestr(r, b"x")
    return ev.leer_octdl(zipfile.ZipFile(b))


def test_octdl_toma_la_clase_y_el_paciente_del_nombre():
    lista = octdl("OCTDL/AMD/amd_12_1.jpg", "OCTDL/NO/no_12_2.jpg", "OCTDL/DME/dme_7_1.jpg")
    assert [c for _, c in lista] == [("12", 1), ("7", 1), ("12", 0)]
    # Un ojo sano y otro enfermo: el paciente sigue en una sola parte.
    assert set(ev.repartir_pacientes([c for _, c in lista])) == {"12", "7"}


@pytest.mark.parametrize("rutas", [(), ("OCTDL/XX/xx_1_1.jpg",), ("OCTDL/AMD/no_1_1.jpg",), ("OCTDL/AMD/suelta.jpg",)])
def test_octdl_con_otra_estructura_es_un_error(rutas):
    with pytest.raises(ValueError, match="estructura"):
        octdl(*rutas)


def test_vectores_iguales_no_distinguen_nada():
    _, casos = datos(0)
    puntos = ev.puntuar([[4.288, 2.848, 1.0]] * len(casos), casos, None, (0,))
    parte = ev.repartir_pacientes(casos)
    assert len({p for p, c in zip(puntos, casos) if parte[c[0]] == 0}) == 1
