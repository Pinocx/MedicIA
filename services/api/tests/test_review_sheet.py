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
