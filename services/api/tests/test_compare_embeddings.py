import pytest

from app.tools import compare_embeddings as c

PREGUNTA = {"id": "a", "idioma_fuente": "en", "pregunta": "?", "fuentes": ["PMC1"], "respuesta": "glaucoma"}


def frag(fuente="x_PMC1.1", texto="Glaucoma", seccion="Discussion"):
    return {"fuente": fuente, "texto": texto, "seccion": seccion}


def test_correcto_exige_fuente_contenido_y_no_ser_referencia():
    assert c.es_correcto(PREGUNTA, frag())
    assert not c.es_correcto(PREGUNTA, frag(fuente="PMC2"))
    assert not c.es_correcto(PREGUNTA, frag(texto="catarata"))
    assert not c.es_correcto(PREGUNTA, frag(seccion="4. References"))


def test_posicion_y_empates_en_contra():
    vectores = [[1.0, 0.0], [0.0, 1.0], [0.6, 0.8]]
    assert c.posicion([1.0, 0.0], vectores, {0}) == 1
    assert c.posicion([1.0, 0.0], vectores, {1, 2}) == 2
    assert c.posicion([1.0, 0.0], [[1.0, 0.0], [1.0, 0.0]], {1}) == 2


def test_metricas():
    r = c.resumen([1, 2, 20, 10])
    assert (r["acierto@1"], r["acierto@5"], r["acierto@10"]) == (0.25, 0.5, 0.75)
    assert r["mrr@10"] == pytest.approx((1 + 0.5 + 0.1) / 4)
    assert c.diferencia([1, 1], [1, 1]) == (0, 0, 0)
    assert c.diferencia([1] * 9, [2] * 9) == (0.5, 0.5, 0.5)


@pytest.mark.parametrize("url, modelos", [("https://ejemplo.invalid", ["bge-m3"]),
                                          ("http://localhost:11434", ["qwen3:cloud"])])
def test_no_envia_bibliografia_fuera_del_equipo(url, modelos):
    with pytest.raises(SystemExit):
        c.comprobar_local(url, modelos)


def test_evalua_con_el_formato_de_cada_modelo(monkeypatch):
    enviados = []

    def falso(_, modelo, textos):
        enviados.extend(textos)
        return [[1.0, 0.0] if "laucoma" in t or t.endswith("?") else [0.0, 1.0] for t in textos]

    monkeypatch.setattr(c, "embed", falso)
    r = c.evaluar("", "nomic-embed-text-v2-moe", [PREGUNTA], [frag(texto="otro"), frag()])
    assert r["total"]["acierto@1"] == 1 and r["posiciones"] == {"a": 1}
    assert enviados[1:] == ["search_document: otro", "search_document: Glaucoma", "search_query: ?"]
