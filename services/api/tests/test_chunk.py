from types import SimpleNamespace

import psycopg
import pytest

from app.ingest import chunk
from app.ingest.chunk import MAX_CARACTERES, Titulo, filtrar_marcadores, fragmentar, procesar, secciones
from app.ingest.extract import guardar_paginas
from app.ingest.pii_scan import revisar
from app.migrate import apply_migrations

S = SimpleNamespace(minio_bucket_originals="originals", minio_bucket_normalized="normalized")
ABIERTO = ["open_access"]


def lineas(*paginas: str) -> list[tuple[int, str]]:
    return [(n, x) for n, p in enumerate(paginas, 1) for x in p.split("\n") if x.strip()]


def dividir(ls, marcadores=()):
    secs = secciones(ls, list(marcadores), "Doc")
    return [(secs[f.seccion].titulo, f.pagina_inicio, f.pagina_fin, f.texto) for f in fragmentar(ls, secs)]


def test_marcadores_dan_jerarquia_seccion_y_pagina():
    ls = lineas("Portada\n1. Glaucoma\nTexto uno.\nPresión\nintraocular\nTexto dos.", "Sigue dos.\nRetina\nTexto tres.")
    marcadores = [Titulo(1, "Glaucoma", 1), Titulo(2, "Presion intraocular", 1), Titulo(1, "Retina", 2)]
    secs = secciones(ls, marcadores, "Doc")
    assert [(s.titulo, s.nivel, s.padre) for s in secs] == [
        ("Doc", 0, None), ("Glaucoma", 1, 0), ("Presion intraocular", 2, 1), ("Retina", 1, 0)]
    assert dividir(ls, marcadores) == [
        ("Doc", 1, 1, "Portada"), ("Glaucoma", 1, 1, "Texto uno."),
        ("Presion intraocular", 1, 2, "Texto dos. Sigue dos."), ("Retina", 2, 2, "Texto tres.")]


def test_titulo_que_no_aparece_empieza_con_su_pagina_y_no_se_pierde_texto():
    assert dividir(lineas("uno", "dos"), [Titulo(1, "Solo en el marcador", 2), Titulo(3, "Otro", 2)]) == [
        ("Doc", 1, 1, "uno"), ("Solo en el marcador", 2, 2, "dos")]


def test_titulo_pegado_al_texto_no_cede_su_contenido_al_siguiente():
    ls = lineas("Abstract\nBackground: uno.\nConclusion: dos.\nBackground\nTres.")
    marcadores = [Titulo(1, "Abstract", 1), Titulo(2, "Background:", 1), Titulo(2, "Conclusion", 1),
                  Titulo(1, "Background", 1)]
    assert dividir(ls, marcadores) == [
        ("Background:", 1, 1, "Background: uno."), ("Conclusion", 1, 1, "Conclusion: dos."),
        ("Background", 1, 1, "Tres.")]


def test_titulo_que_no_aparece_no_se_queda_con_texto_ajeno():
    ls = lineas("Uno\nTexto uno.\nMas texto.")
    assert dividir(ls, [Titulo(1, "Uno", 1), Titulo(1, "Inexistente", 1)]) == [("Uno", 1, 1, "Texto uno. Mas texto.")]


def test_sin_marcadores_usa_encabezados_conocidos():
    ls = lineas("Abstract\nResumen breve.\n2. Case Report\nUn caso. Discussion of the case.", "DISCUSIÓN\nFinal.")
    assert [x[0] for x in dividir(ls)] == ["Abstract", "2. Case Report", "DISCUSIÓN"]


def test_sin_secciones_queda_en_la_raiz():
    assert dividir(lineas("Texto suelto.")) == [("Doc", 1, 1, "Texto suelto.")]


def test_descarta_marcadores_sin_informacion():
    assert filtrar_marcadores([Titulo(1, "1 001", 1), Titulo(1, "02", 2), Titulo(1, "libro.pdf", 1),
                               Titulo(2, "4_0001.jpg", 3)]) == []


def test_marcadores_con_destinos_rotos_no_se_usan(monkeypatch, tmp_path):
    items = [SimpleNamespace(title="Abstract"), SimpleNamespace(title="Conclusions"), SimpleNamespace(title="References")]
    paginas = {"Abstract": None, "Conclusions": 0, "References": 1}
    lector = SimpleNamespace(is_encrypted=False, outline=items,
                             get_destination_page_number=lambda x: paginas[x.title])
    monkeypatch.setattr(chunk, "PdfReader", lambda _: lector)
    assert chunk.leer_marcadores(tmp_path) == []
    paginas["Abstract"] = 0
    assert [t.pagina for t in chunk.leer_marcadores(tmp_path)] == [1, 1, 2]


def test_completa_encabezados_que_faltan_en_los_marcadores():
    ls = lineas("CASE REPORT\nTitulo\nAbstract\nUno.\nIntroduction\nDos.", "CASE REPORT\nTres.\nReferences\nCuatro.")
    marcadores = [Titulo(1, "Titulo", 1), Titulo(2, "Introduction", 1)]
    secs = secciones(ls, marcadores, "Doc")
    assert [(s.titulo, s.nivel, s.origen) for s in secs[1:]] == [
        ("Titulo", 1, "marcador"), ("Abstract", 2, "encabezado"),
        ("Introduction", 2, "marcador"), ("References", 2, "encabezado")]


def test_ignora_encabezados_repetidos_en_cada_pagina():
    ls = lineas("Case Report\nUno.", "Case Report\nDos.", "Case Report\nTres.\nDiscussion\nFin.")
    assert [s.titulo for s in secciones(ls, [], "Doc")] == ["Doc", "Discussion"]


def test_une_palabras_partidas_y_respeta_guiones():
    assert dividir(lineas("con-\njuntivitis viral\nCOVID-\n19 activa"))[0][3] == "conjuntivitis viral COVID- 19 activa"


def test_limite_solape_y_ninguna_palabra_perdida():
    frases = [f"Frase numero {i} con algo de texto para ocupar espacio." for i in range(100)]
    ls = lineas("\n".join(frases[:50]), "\n".join(frases[50:]))
    partes = dividir(ls)
    assert len(partes) > 3 and max(len(p[3]) for p in partes) <= MAX_CARACTERES
    assert all(any(f in p[3] for p in partes) for f in frases)
    assert all(b[3].startswith("Frase" + a[3].rsplit("Frase", 1)[1]) for a, b in zip(partes, partes[1:]))
    for _, ini, fin, texto in partes:
        paginas = {1 if int(n.split()[0]) < 50 else 2 for n in texto.split("numero ")[1:]}
        assert (ini, fin) == (min(paginas), max(paginas))


def test_corta_frases_enormes_sin_perder_texto():
    texto = " ".join(f"palabra{i}" for i in range(1000))
    partes = [p[3] for p in dividir(lineas(texto))]
    assert max(map(len, partes)) <= MAX_CARACTERES and " ".join(partes) == texto
    assert "".join(p[3] for p in dividir(lineas("x" * 3000))) == "x" * 3000


@pytest.fixture
def db(empty_db):
    apply_migrations(empty_db)
    return empty_db


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(chunk, "leer_marcadores", lambda _: [])
    pedidos = []
    return SimpleNamespace(fget_object=lambda b, k, p: pedidos.append((b, k)), pedidos=pedidos)


def documento(conn, sha, *paginas, pii="clean", derechos="open_access", origen="original"):
    doc = conn.execute(
        "INSERT INTO ingest.documents (source_kind, original_object_key, sha256, source_path, is_synthetic, "
        "rights_status) VALUES ('bibliography', %s, %s, %s, false, %s) RETURNING id",
        (f"{sha}.pdf", sha, f"carpeta/{sha}.pdf", derechos)).fetchone()[0]
    guardar_paginas(conn, doc, list(paginas), origen)
    conn.execute("UPDATE ingest.documents SET pii_status = %s WHERE id = %s", (pii, doc))
    conn.commit()
    return doc


def contar(conn):
    return conn.execute("SELECT count(*) FROM ingest.chunks").fetchone()[0]


def test_guarda_y_es_repetible(db, cliente):
    documento(db, "a", "Previo.\nAbstract\nTexto.", origen="ocr")
    assert procesar(db, cliente, S, ABIERTO, dry_run=True)["fragmentos"] == 2 and contar(db) == 0
    assert procesar(db, cliente, S, ABIERTO) == {"documentos": 1, "fragmentos": 2, "con error": 0}
    assert cliente.pedidos[0] == ("normalized", "a/ocr.pdf")
    assert db.execute("SELECT c.ordinal, s.title, s.level, c.page_start, c.text FROM ingest.chunks c "
                      "JOIN ingest.sections s ON s.id = c.section_id ORDER BY 1").fetchall() == [
        (1, "a", 0, 1, "Previo."), (2, "Abstract", 1, 1, "Texto.")]
    assert procesar(db, cliente, S, ABIERTO)["documentos"] == 0
    assert procesar(db, cliente, S, ABIERTO, force=True)["fragmentos"] == 2 and contar(db) == 2


def test_solo_divide_lo_limpio_y_con_derechos(db, cliente):
    documento(db, "a", "x", pii="flagged")
    documento(db, "b", "x", pii="pending")
    documento(db, "c", "x", derechos="personal_use")
    assert procesar(db, cliente, S, ABIERTO)["documentos"] == 0


def test_volver_a_extraer_o_marcar_borra_los_fragmentos(db, cliente):
    doc = documento(db, "a", "Texto.")
    procesar(db, cliente, S, ABIERTO)
    guardar_paginas(db, doc, ["Patient name: Ana Ejemplo"], "original")
    assert contar(db) == 0
    db.execute("UPDATE ingest.documents SET pii_status = 'clean'")
    db.commit()
    procesar(db, cliente, S, ABIERTO)
    assert contar(db) == 1
    assert revisar(db, ABIERTO, force=True)["flagged"] == 1 and contar(db) == 0


def test_un_fragmento_no_puede_apuntar_a_otro_documento(db, cliente):
    documento(db, "a", "x")
    b = documento(db, "b", "x")
    procesar(db, cliente, S, ABIERTO)
    ajena = db.execute("SELECT id FROM ingest.sections WHERE document_id <> %s", (b,)).fetchone()[0]
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("INSERT INTO ingest.chunks (document_id, section_id, ordinal, page_start, page_end, text) "
                   "VALUES (%s, %s, 9, 1, 1, 'x')", (b, ajena))
