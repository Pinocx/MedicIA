import json

import pytest

from app.tools.review_sheet import PREGUNTAS, crear, preguntas, reglas

MD = """# T

## Reglas a revisar

| Alarma | Se activa cuando consta | ¿Correcta? |
|---|---|---|
| Una <b> | Dolor | |
| Otra | Golpe | |

## Preguntas para el especialista
1. ¿Falta alguna? Por ejemplo,
   la uveítis.
2. ¿Límites?

## Límites conocidos
- x
"""


def test_lee_reglas_y_preguntas_del_documento():
    assert reglas(MD) == [("Una <b>", "Dolor"), ("Otra", "Golpe")]
    assert preguntas(MD) == ["¿Falta alguna? Por ejemplo, la uveítis.", "¿Límites?"]
    with pytest.raises(ValueError, match="Reglas"):
        reglas("# vacio")


def test_incluye_todos_los_casos_con_sus_datos(synthetic_dir):
    casos = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((synthetic_dir / "casos").glob("*.json"))]
    html = crear(MD, casos)
    assert html.count('class="caso"') == len(casos) and "Una &lt;b&gt;" in html
    for c in casos:
        assert all(c[k] in html for k in ("id", "motivo_consulta", "diagnostico_confirmado"))
        for v in (*c.get("sintomas", []), *c.get("antecedentes", []), *c.get("estudios", [])):
            assert v in html
    for p in json.loads(PREGUNTAS.read_text(encoding="utf-8")):
        assert p["pregunta"] in html
    assert "no debe usarse esta hoja para atender" in html and "no anote datos de pacientes reales" in html


def test_las_respuestas_de_la_ia_se_corrigen_dato_por_dato():
    datos = {"edad_rango": "50-59", "sexo": "F", "motivo_consulta": "Ve <mal>.", "examen": {}}
    evaluados = [{"id": x, "datos": datos, "esperado": {"diagnostico": "secreto"}} for x in ("a-1", "a-2", "a-3")]
    h = {"diagnostico": "Uveítis", "ojo": "OD", "a_favor": [{"dato": "Síntoma: rojo", "explicacion": None}],
         "en_contra": [{"dato": "Edad: 50-59 años", "explicacion": None}, {"dato": None, "explicacion": "Sinequias"}]}
    reporte = {"modelo": "m", "casos": {
        "a-1": {"estado": "borrador", "hipotesis": [h], "datos_faltantes": ["Tyndall"]},
        "a-2": {"estado": "abstencion", "motivo_abstencion": "Pocos datos.", "hipotesis": []}, "a-3": {"error": "x"}}}
    html = crear(MD, [], evaluados, reporte)
    assert html.count("☐ Mal") == 3 and html.count('class="respuesta"') == 2
    for x in ("<td>A favor</td><td>Síntoma: rojo", "<td>En contra</td><td>Edad: 50-59", "<td>No consta</td><td>Sinequias",
              "Pocos datos.", "Tyndall", "Ve &lt;mal&gt;.", "En otros 1 no dio"):
        assert x in html
    assert "secreto" not in html  # no se le dice que se esperaba
    assert "Parte 3" not in crear(MD, [])
