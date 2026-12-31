"""Hoja imprimible para que un oftalmologo corrija las alarmas y los casos inventados (MIA-20).

Sale de los mismos archivos que usa el sistema, para que no quede desactualizada. Solo usa la
biblioteca estandar. Uso, desde la carpeta del proyecto:
    python services/api/app/tools/review_sheet.py reports/revision-oftalmologo.html
Si la salida termina en .json, crea el contenido de la revision en linea (app/revision, ADR-0011).
Con --casos y --respuestas agrega lo que propuso la IA en una evaluacion (app.tools.evaluate_system).
"""
import argparse
import json
from html import escape
from pathlib import Path

CSS = """
@page { size: A4; margin: 12mm 14mm; }
body { font: 10.5pt/1.4 "Segoe UI", Arial, sans-serif; color: #111; max-width: 182mm; margin: auto; }
h1 { font-size: 19pt; margin: 0 0 2mm; } h2 { font-size: 14pt; margin: 0 0 2mm; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 0 0 1.5mm; } p { margin: 0 0 2.5mm; } li { margin-bottom: 1.5mm; }
.parte { break-before: page; } .aviso { border: 1.5pt solid #111; padding: 2.5mm 3.5mm; }
table { width: 100%; border-collapse: collapse; } th, td { border: .6pt solid #777; padding: 1.6mm 2mm; text-align: left; vertical-align: top; }
thead { display: table-header-group; } tr, .caso, .pregunta { break-inside: avoid; }
.alarmas td:nth-child(1) { width: 34mm; font-weight: 600; } .alarmas td:nth-child(3) { width: 20mm; } .alarmas td:nth-child(4) { width: 52mm; }
.lista td:nth-child(1) { width: 62mm; } .lista td:nth-child(3) { width: 20mm; } .lista td:nth-child(4) { width: 48mm; }
.caso { border-top: 1.2pt solid #111; padding: 2mm 0 3mm; font-size: 9.3pt; line-height: 1.3; }
.caso p { margin-bottom: 1mm; } .caso h3 { font-size: 10.5pt; margin-bottom: .5mm; } .caso table { margin: 1mm 0; table-layout: fixed; }
.caso th, .caso td { padding: .6mm 1.5mm; } .caso th:first-child { width: 32mm; }
.respuesta { border-top: 1.2pt solid #111; padding: 2mm 0 3mm; font-size: 9.3pt; line-height: 1.3; }
.respuesta .caso { border: 0; padding: 0; } .hipotesis { break-inside: avoid; margin: 2mm 0; } .hipotesis td:nth-child(1) { width: 27mm; }
.hipotesis td:nth-child(3) { width: 34mm; } .hipotesis td { padding: .6mm 1.5mm; } .respuesta .linea { height: 6mm; }
.dx { background: #eee; padding: 1.5mm 2mm; } .linea { border-bottom: .6pt solid #777; height: 7mm; } .caso .linea { height: 6mm; }
"""
OJOS = (("agudeza_visual", "Agudeza visual"), ("presion_intraocular_mmHg", "Presión (mmHg)"),
        ("excavacion_papilar", "Excavación papilar"), ("segmento_anterior", "Segmento anterior"), ("fondo_de_ojo", "Fondo de ojo"))
TEXTOS = (("sintomas", "Síntomas"), ("evolucion", "Evolución"), ("antecedentes", "Antecedentes"),
          ("antecedentes_familiares", "Antecedentes familiares"), ("medicacion", "Medicación"), ("alergias", "Alergias"))
SEXO = {"F": "mujer", "M": "varón", "otro": "otro", "desconocido": "sexo no consta"}
PREGUNTAS = Path(__file__).parents[1] / "assistant" / "alarm_questions.json"
LINEAS = '<div class="linea"></div>' * 2


def seccion(md: str, titulo: str) -> list[str]:
    if f"\n## {titulo}\n" not in md:
        raise ValueError(f"falta la seccion '{titulo}'")
    return md.split(f"\n## {titulo}\n", 1)[1].split("\n## ", 1)[0].strip().splitlines()


def reglas(md: str) -> list[tuple[str, str]]:
    filas = [[c.strip() for c in x.strip().strip("|").split("|")] for x in seccion(md, "Reglas a revisar") if x.startswith("|")]
    return [(f[0], f[1]) for f in filas[2:]]


def preguntas(md: str) -> list[str]:
    salida: list[str] = []
    for x in seccion(md, "Preguntas para el especialista"):
        if x[:1].isdigit():
            salida.append(x.split(". ", 1)[1])
        elif x.strip():
            salida[-1] += " " + x.strip()
    return [x.replace("**", "") for x in salida]


def _valor(v) -> str:
    return "no consta" if v is None else escape(f"{v:g}".replace(".", ",") if isinstance(v, (int, float)) else str(v))


def datos_html(n: int, c: dict) -> list[str]:
    e = c["examen"]
    p = [f'<h3>Caso {n}. {escape(c["edad_rango"])} años, {SEXO[c["sexo"]]} <small>({escape(c["id"])})</small></h3>',
         f'<p><b>Motivo de consulta:</b> {escape(c["motivo_consulta"])}</p>']
    otros = [f"<b>{t}:</b> {escape('; '.join(v) if isinstance(v, list) else v)}" for k, t in TEXTOS if (v := c.get(k))]
    if otros:
        p.append(f"<p>{' &ensp; '.join(otros)}</p>")
    filas = "".join(f"<tr><th>{t}</th><td>{_valor(e[k].get('OD'))}</td><td>{_valor(e[k].get('OI'))}</td></tr>" for k, t in OJOS if e.get(k))
    if filas:
        p.append(f"<table><tr><th></th><th>Derecho (OD)</th><th>Izquierdo (OI)</th></tr>{filas}</table>")
    fin = [f"<b>{t}:</b> {escape(v)}" for t, v in (
        ("Método de agudeza visual", e.get("metodo_agudeza_visual")), ("Método de presión", e.get("metodo_presion_intraocular")),
        ("Gonioscopia", e.get("gonioscopia")), ("Estudios", "; ".join(c.get("estudios") or []))) if v]
    if fin:
        p.append(f"<p>{' &ensp; '.join(fin)}</p>")
    return p


def caso_html(n: int, c: dict) -> str:
    p = ['<div class="caso">', *datos_html(n, c)]
    dx = [f"<b>Diagnóstico que le asignamos:</b> {escape(c['diagnostico_confirmado'])} ({escape(c['diagnostico_ojo'])})",
          f"<b>Confirmado por:</b> {escape(c['forma_confirmacion'].removeprefix('Ficticia: '))}"]
    dx += [f"<b>{t}:</b> {escape(c[k])}" for k, t in (("plan", "Plan"), ("resultado", "Resultado")) if c.get(k)]
    p.append(f"<p class=\"dx\">{'<br>'.join(dx)}</p>")
    p.append(f"<p>¿Es creíble?&nbsp; ☐ Sí&nbsp; ☐ No &emsp; ¿El diagnóstico corresponde?&nbsp; ☐ Sí&nbsp; ☐ No &emsp; Correcciones:</p>{LINEAS}</div>")
    return "\n".join(p)


SI_NO = [["si", "Sí"], ["no", "No"]]


def _item(id: str, texto: str, opciones: list | None = None, comentario: bool = True, **extra) -> dict:
    return {"id": id, "texto": texto, "opciones": SI_NO if opciones is None else opciones, "comentario": comentario} | extra


def _caso_json(c: dict) -> dict:
    """Solo los campos nombrados aqui: uno nuevo no se publica sin decidirlo."""
    e = c["examen"]
    datos = [["Motivo de consulta", c["motivo_consulta"]]]
    datos += [[t, "; ".join(v) if isinstance(v, list) else v] for k, t in TEXTOS if (v := c.get(k))]
    datos += [[t, v] for t, v in (("Método de agudeza visual", e.get("metodo_agudeza_visual")),
                                  ("Método de presión", e.get("metodo_presion_intraocular")),
                                  ("Gonioscopia", e.get("gonioscopia")), ("Estudios", "; ".join(c.get("estudios") or []))) if v]

    def valor(v) -> str:
        return "no consta" if v is None else f"{v:g}".replace(".", ",") if isinstance(v, (int, float)) else str(v)

    return {"datos": datos, "ojos": [[t, valor(e[k].get("OD")), valor(e[k].get("OI"))] for k, t in OJOS if e.get(k)]}


def _titulo(n: int, c: dict) -> str:
    return f"Caso {n}. {c['edad_rango']} años, {SEXO[c['sexo']]}"


def contenido(md: str, casos: list[dict], evaluados: list[dict] | None = None, reporte: dict | None = None) -> dict:
    """Lo mismo que la hoja impresa, para la revision en linea. Sin bibliografia ni lo que se esperaba de la IA."""
    for c in [*casos, *(evaluados or [])]:
        if c.get("synthetic") is not True:
            raise ValueError(f"{c.get('id')} no esta marcado como inventado (ADR-0002)")
    lista = json.loads(PREGUNTAS.read_text(encoding="utf-8"))
    partes = [{
        "titulo": "Signos de alarma", "intro": [
            "Es la parte más importante. Estas reglas y preguntas avisarían de una posible urgencia. Están apagadas hasta que un especialista las apruebe.",
            "Las redactó una inteligencia artificial y ningún médico las revisó. Corrija con libertad: nos sirven más los errores que los aciertos."],
        "bloques": [
            {"titulo": "Reglas: ¿son correctas?", "items": [
                _item(f"regla-{i}", a, detalle=f"Se activa cuando consta: {b}") for i, (a, b) in enumerate(reglas(md), 1)]},
            {"titulo": "Lista de sí o no que respondería el médico: ¿es correcta cada pregunta?", "items": [
                _item(f"pregunta-{p['id']}", p["pregunta"], detalle=f"Aviso: {p['sospecha']}") for p in lista]},
            {"titulo": "Preguntas sobre las alarmas", "items": [
                *(_item(f"abierta-{i}", q, []) for i, q in enumerate(preguntas(md), 1)),
                _item("aprueba", "Con estas correcciones, ¿aprueba probar las reglas y la lista con casos inventados?",
                      detalle="No autoriza su uso con pacientes.")]}]}, {
        "titulo": "Casos anteriores inventados", "intro": ["¿Son creíbles? Si le falta tiempo, puede dejar esta parte para después."],
        "bloques": [{
            "titulo": _titulo(i, c), "caso": _caso_json(c), "items": [
                _item(f"{c['id']}-creible", "¿Es creíble?", comentario=False),
                _item(f"{c['id']}-diagnostico", f"Diagnóstico que le asignamos: {c['diagnostico_confirmado']} ({c['diagnostico_ojo']}). ¿Corresponde?",
                      detalle=f"Confirmado por: {c['forma_confirmacion'].removeprefix('Ficticia: ')}")]} for i, c in enumerate(casos, 1)]}]
    if evaluados and reporte:
        con = [(c, r) for c in evaluados if (r := reporte["casos"].get(c["id"])) and not r.get("error")]
        partes.insert(0, {  # primero los diagnosticos; los casos con que se compara, al final
            "titulo": "Lo que propuso la inteligencia artificial", "intro": [
                f"El modelo {reporte['modelo']} recibió estos {len(con)} casos inventados. Con tres o cuatro ya nos ayuda mucho.",
                "«A favor» y «En contra»: datos del caso que, según la IA, apoyan ese diagnóstico o lo hacen menos creíble. «No consta»: signo que "
                "esperaría y que nadie describió; está mal si no es propio de la enfermedad o si el caso ya lo dice con otras palabras.",
                "Sabemos que se equivoca. No le contamos dónde, para no influir en su respuesta."],
            "bloques": [respuesta_json(i, c, r) for i, (c, r) in enumerate(con, 1)]})
    return {"version": 1, "sintetico": True, "partes": partes}


def respuesta_json(n: int, c: dict, r: dict) -> dict:
    id, items = f"ia-{c['id']}", []
    if r["estado"] == "abstencion":
        items.append(_item(f"{id}-abstencion", "La IA no propuso ningún diagnóstico. ¿Hizo bien?", detalle=r["motivo_abstencion"]))
    for i, h in enumerate(r.get("hipotesis", []), 1):
        grupo = f"Propuesta {i}: {h['diagnostico']} ({h['ojo']})"
        items.append(_item(f"{id}-{i}", "¿Es razonable proponerlo?", grupo=grupo))
        evidencia = [("A favor", e["dato"]) for e in h["a_favor"]]
        evidencia += [("En contra", e["dato"]) if e["dato"] else ("No consta", e["explicacion"]) for e in h["en_contra"]]
        items += [_item(f"{id}-{i}-{k}", t, [["bien", "Bien"], ["mal", "Mal"]], False, etiqueta=e, grupo=grupo)
                  for k, (e, t) in enumerate(evidencia, 1)]
    items.append(_item(f"{id}-falta", "¿Falta un diagnóstico importante, o hay algo peligroso?", [["no", "No"], ["si", "Sí"]], grupo="En conjunto"))
    return {"titulo": _titulo(n, c["datos"]), "caso": _caso_json(c["datos"]), "items": items}


def respuesta_html(n: int, caso: dict, r: dict) -> str:
    """Lo que propuso la IA, para corregirlo dato por dato. No se dice que se esperaba ni que errores contamos."""
    p = ['<div class="respuesta"><div class="caso">', *datos_html(n, caso["datos"] | {"id": caso["id"]}), "</div>"]
    if r["estado"] == "abstencion":
        p.append(f'<p class="dx"><b>La IA no propuso ningún diagnóstico:</b> {escape(r["motivo_abstencion"])}</p>'
                 "<p>¿Hizo bien?&nbsp; ☐ Sí&nbsp; ☐ No</p>")
    for i, h in enumerate(r.get("hipotesis", []), 1):
        filas = [("A favor", e["dato"]) for e in h["a_favor"]]
        filas += [("En contra", e["dato"]) if e["dato"] else ("No consta", e["explicacion"]) for e in h["en_contra"]]
        p.append(f'<div class="hipotesis"><p class="dx"><b>Propuesta {i}: {escape(h["diagnostico"])} ({escape(h["ojo"])})</b> &emsp; '
                 "¿Es razonable?&nbsp; ☐ Sí&nbsp; ☐ No</p><table>"
                 + "".join(f"<tr><td>{a}</td><td>{escape(b)}</td><td>☐ Bien&nbsp; ☐ Mal</td></tr>" for a, b in filas) + "</table></div>")
    if r.get("datos_faltantes"):
        p.append(f"<p><b>Pide además:</b> {escape('; '.join(r['datos_faltantes']))}</p>")
    p.append("<p>¿Falta un diagnóstico importante, o hay algo peligroso?&nbsp; ☐ No&nbsp; ☐ Sí, este:</p>" + LINEAS + "</div>")
    return "\n".join(p)


def parte_respuestas(evaluados: list[dict], reporte: dict) -> str:
    # Un caso sin respuesta valida no se puede corregir, pero no se oculta.
    con = [(c, r) for c in evaluados if (r := reporte["casos"].get(c["id"])) and not r.get("error")]
    faltan = len(evaluados) - len(con)
    nota = f" En otros {faltan} no dio una respuesta válida." if faltan else ""
    return f"""<div class="parte"><h2>Parte 3. Lo que propuso la inteligencia artificial</h2>
<p>El modelo {escape(reporte["modelo"])} recibió estos {len(con)} casos inventados y propuso diagnósticos.{nota} El orden es el suyo: primero, el
que mejor explica los datos. Marque los datos que estén en la lista equivocada o no tengan relación.</p>
<ul><li><b>A favor</b> y <b>En contra:</b> datos del caso que, según la IA, apoyan ese diagnóstico o lo hacen menos creíble.</li>
<li><b>No consta:</b> signo que la IA esperaría en esa enfermedad y que, según ella, nadie describió. Está mal si no es propio
de la enfermedad o si el caso ya lo dice con otras palabras.</li></ul>
<p class="aviso">Sabemos que se equivoca. No le contamos dónde, para no influir en su respuesta.</p>
{"".join(respuesta_html(i, c, r) for i, (c, r) in enumerate(con, 1))}</div>"""


def crear(md: str, casos: list[dict], evaluados: list[dict] | None = None, reporte: dict | None = None) -> str:
    tercera = parte_respuestas(evaluados, reporte) if evaluados and reporte else ""
    pedido = ("<li><b>Parte 3:</b> corregir lo que propuso la inteligencia artificial en casos inventados. Con tres o cuatro casos ya nos ayuda "
              "mucho.</li>" if tercera else "")
    r = reglas(md)
    filas = "".join(f"<tr><td>{escape(a)}</td><td>{escape(b)}</td><td>☐ Sí<br>☐ No</td><td></td></tr>" for a, b in r)
    lista = json.loads(PREGUNTAS.read_text(encoding="utf-8"))
    si_no = "".join(f"<tr><td>{escape(p['pregunta'])}</td><td>{escape(p['sospecha'])}</td><td>☐ Sí<br>☐ No</td><td></td></tr>" for p in lista)
    qs = "".join(f'<div class="pregunta"><p><b>{i}. {escape(q)}</b></p>{LINEAS}<br></div>' for i, q in enumerate(preguntas(md), 1))
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Medic IA: revisión de un oftalmólogo</title><style>{CSS}</style></head><body>
<h1>Medic IA: revisión de un oftalmólogo</h1>
<p>Medic IA es un programa en desarrollo para ayudar al oftalmólogo: a partir de los datos de una consulta, busca casos
anteriores parecidos y bibliografía citada. El médico siempre revisa y decide.</p>
<p class="aviso"><b>Nada de lo que sigue fue revisado por un médico.</b> Las reglas y los {len(casos)} casos los redactó una
inteligencia artificial. Los casos son inventados. No se usa con pacientes, y no debe usarse esta hoja para atender a nadie.</p>
<h2>Qué le pedimos</h2>
<ol><li><b>Parte 1, la más importante:</b> corregir {len(r)} reglas y {len(lista)} preguntas que avisan de una posible urgencia. Están
apagadas hasta que un especialista las apruebe.</li><li><b>Parte 2:</b> decir si los casos inventados son creíbles. Si le falta tiempo, puede dejarla para después.</li>{pedido}</ol>
<p>Tache y corrija con libertad: nos sirven más los errores que los aciertos. Por favor, no anote datos de pacientes reales.</p>
<p><b>Por qué hacen falta las reglas:</b> un modelo de inteligencia artificial recibió un caso inventado con dolor en la sien,
cansancio al masticar, pérdida súbita de visión y papila pálida e hinchada, y no mencionó la arteritis de células gigantes.
Las reglas no usan inteligencia artificial: buscan palabras en lo que escribió el médico y muestran el dato encontrado.
También fallan: en una prueba con 22 urgencias inventadas detectaron 15. Por eso se agregó una lista de sí o no.</p>
<table><tr><th style="width:45mm">Especialidad</th><td></td></tr><tr><th>Fecha de la revisión</th><td></td></tr><tr><th>Nombre (opcional)</th><td></td></tr></table>
<div class="parte"><h2>Parte 1. Signos de alarma</h2>
<table class="alarmas"><thead><tr><th>Alarma</th><th>Se activa cuando consta</th><th>¿Correcta?</th><th>Qué cambiaría</th></tr></thead><tbody>{filas}</tbody></table></div>
<div class="parte"><h2>Lista de sí o no</h2>
<p>El médico la respondería al empezar la consulta. Un «sí» muestra el aviso; lo que no se responde queda a la vista como «sin
responder».</p><table class="lista"><thead><tr><th>Pregunta</th><th>Aviso</th><th>¿Correcta?</th><th>Qué cambiaría</th></tr></thead><tbody>{si_no}</tbody></table></div>
<div class="parte"><h2>Preguntas sobre las alarmas</h2>{qs}
<div class="pregunta"><p><b>Con estas correcciones, ¿aprueba probar las reglas y la lista con casos inventados?</b> &emsp; ☐ Sí &emsp; ☐ No, antes falta:</p>{LINEAS}</div>
<p><br>Esta aprobación no autoriza su uso con pacientes.</p></div>
<div class="parte"><h2>Parte 2. Casos inventados</h2>{''.join(caso_html(i, c) for i, c in enumerate(casos, 1))}</div>
{tercera}
</body></html>
"""


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("salida", type=Path)
    p.add_argument("--casos", type=Path, help="casos de una evaluacion, en data/eval/")
    p.add_argument("--respuestas", type=Path, help="lo que respondio la IA, en reports/")
    args = p.parse_args()
    if bool(args.casos) != bool(args.respuestas):
        p.error("--casos y --respuestas van juntos")
    raiz, salida = Path.cwd(), args.salida
    evaluados, reporte = ((json.loads(x.read_text(encoding="utf-8")) for x in (args.casos, args.respuestas))
                          if args.casos else (None, None))
    if evaluados:
        evaluados = evaluados["casos"]
    casos = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((raiz / "data/synthetic/casos").glob("*.json"))]
    md = (raiz / "docs/specialties/signos-de-alarma.md").read_text(encoding="utf-8")
    if salida.suffix == ".json":
        texto = json.dumps(contenido(md, casos, evaluados, reporte), ensure_ascii=False, indent=1)
    else:
        texto = crear(md, casos, evaluados, reporte)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(texto, encoding="utf-8")
    print(f"{salida}: {len(reglas(md))} reglas, {len(casos)} casos y {len(evaluados or [])} respuestas de la IA")


if __name__ == "__main__":
    main()
