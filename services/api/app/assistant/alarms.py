"""Signos de alarma por reglas fijas, sin modelos de IA (MIA-27). BORRADOR sin aprobar por un especialista.

Solo senala un dato que consta y por que conviene mirarlo ya. No diagnostica, y que no haya
alarmas no significa que no haya una urgencia. Protocolo: docs/specialties/signos-de-alarma.md
"""
import json
import re
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

from ..cases.schema import DatosClinicos

VERSION = "borrador-3"
AVISO = ("Preguntas y reglas en borrador, sin aprobar por un oftalmólogo. Que no aparezca ninguna alarma no descarta "
         "una urgencia: solo se hacen unas pocas preguntas y se buscan unas pocas palabras.")
PIO_MUY_ALTA = 40  # mmHg
# Lista corta que responde el medico: no depende de como se escriba el caso.
PREGUNTAS: dict[str, dict] = {p["id"]: p for p in json.loads(
    Path(__file__).with_name("alarm_questions.json").read_text(encoding="utf-8"))}


@dataclass(frozen=True)
class Alarma:
    id: str
    sospecha: str
    datos: list[str]  # tal como los escribio el medico


def _plano(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if not unicodedata.combining(c))


# Una negacion vale hasta el siguiente signo de puntuacion, "pero", "con" o "y con".
_NEGADO = re.compile(r"\b(sin|no|niega|ni|ausencia de|descarta\w*)\b(?:(?!\b(?:pero|con)\b)[^.,;:])*$")


def _hallar(patron: str, textos: list[str]) -> list[str]:
    """Textos en los que aparece el patron sin negar."""
    return [t for t in textos
            if any(not _NEGADO.search(_plano(t)[:m.start()]) for m in re.finditer(patron, _plano(t)))]


SUBITO = r"\bsubit|\bde golpe\b|\brepentin|\bde repente\b|\bbrusc|\bde pronto\b|\bde un dia para (el )?otro\b|\ben un instante\b"
RECIENTE = (r"\b(desde|esta|hoy|ayer|anoche)\b.{0,12}\b(ayer|anoche|hoy|manana|tarde|noche)\b|\b(ayer|anoche|hoy)\b|\bse desperto|"
            r"\bamanecio|\bmientras\b|\bhace (\w+ ){0,2}(minutos|horas?|dias?)\b")
VISION = r"\bvision\b|\bve\b|\bver\b|\bvista\b|\bceguera\b"
# "no ve" es el sintoma, no una negacion: por eso el "no" forma parte del patron.
PERDIDA = (r"\b(no|sin|casi no|dejo de) (ve|ver|veia)\b(?! (doble|bien de (cerca|lejos)|cambios))|\bciego|\bciega|\bceguera|"
           r"\b(perd\w+|apag\w+|nubl\w+|fue)\b.{0,12}\b(vista|vision)\b")
DOLOR = r"\bdolor|\bduele|\bdolia"
_HACE_ANOS = re.compile(r"\bhace [^.,;]{0,15}\banos\b|\bdesde (joven|siempre|la infancia|nin[oa])\b")


def _actual(textos: list[str]) -> list[str]:
    """Deja fuera las partes que hablan de hace anos; el resto de la frase se conserva."""
    return [x for t in textos if (x := "".join(p for p in re.split(r"(?<=[.,;])", t) if not _HACE_ANOS.search(_plano(p))).strip())]


def _edad(d: DatosClinicos) -> tuple[int, int]:
    n = [int(x) for x in re.findall(r"\d+", d.edad_rango)]
    return n[0], n[-1] if len(n) > 1 else 120


def detectar(d: DatosClinicos) -> list[Alarma]:
    e = d.examen
    relato = [x for x in (d.motivo_consulta, *d.sintomas, d.evolucion) if x]
    examen = [v for par in (e.segmento_anterior, e.fondo_de_ojo) if par for v in (par.OD, par.OI) if v]
    todo = [*relato, *d.antecedentes, *examen, *([e.gonioscopia] if e.gonioscopia else []), *d.estudios]
    desde, hasta = _edad(d)
    alarmas: list[Alarma] = []

    def agregar(id: str, sospecha: str, *grupos: list[str]) -> None:
        """Solo si todos los grupos tienen algun dato."""
        if all(grupos):
            alarmas.append(Alarma(id, sospecha, list(dict.fromkeys(x for g in grupos for x in g))))

    subito, dolor, perdida = _hallar(SUBITO, relato), _hallar(DOLOR, relato), _hallar(PERDIDA, relato)
    vision = _hallar(VISION, relato)
    diplopia = r"diplopia|vision doble|\bve doble|\bdos imagenes|imagen doble"

    if hasta >= 50:
        agregar("arteritis", "Arteritis de células gigantes: riesgo para el otro ojo",
                _hallar(r"\bsien(es)?\b|cefalea temporal|mastica|mandibul|cuero cabelludo|al peinar|polimialgia", todo),
                [*perdida, *(vision if subito else []), *_hallar(diplopia, relato),
                 *_hallar(r"papila.{0,30}(hinchad|edema)|edema.{0,15}papila", examen)])

    presion = e.presion_intraocular_mmHg
    altas = [f"Presión intraocular {o}: {v:g} mmHg" for o in ("OD", "OI")
             if presion and (v := getattr(presion, o)) is not None and v >= PIO_MUY_ALTA]
    agregar("presion", "Presión intraocular muy alta o cierre angular agudo", altas)
    if not altas:
        agregar("presion", "Presión intraocular muy alta o cierre angular agudo",
                _hallar(r"angulo.{0,30}(cerrad|ocluid)|\bcerrado en\b|\bcierre angular|camara.{0,20}(estrecha|plana)", todo),
                [*dolor, *_hallar(r"nausea|vomito|\bhalos?\b|arco ?iris", relato)])

    retina = _hallar(r"\bcortina|\btelon|\bvelo\b|sombra que (avanza|crece|sube|baja)|(desgarro|desprendimiento) (de (la )?)?retin",
                     _actual(todo))
    destellos = _hallar(r"destello|relampago|fotopsia|centell|\bflash|\bluces como", relato)
    moscas = _hallar(r"mosca|\bmotas?\b|miodesopsia|telarana|\bflota|\b(punt|manch)\w+ negr", relato)
    if retina:
        agregar("retina", "Desgarro o desprendimiento de retina", retina)
    else:
        agregar("retina", "Desgarro o desprendimiento de retina", destellos, moscas)

    agregar("quimico", "Lesión química: el lavado no debe esperar",
            _hallar(r"\blejia|\blavandina|\bcloro\b|\bcaustic|\bsoda\b|\bsosa\b|\bcal\b|\bcemento|\balcali|\bamoniaco|"
                    r"\bacido\b(?! (hialuronico|folico|acetil))|\bdisolvente|\bdetergente|quemadura quimica|"
                    r"salpic\w+.{0,30}(limpiador|producto|quimic|detergente|solvente|cemento)", relato))
    agregar("trauma", "Traumatismo ocular: posible herida abierta o cuerpo extraño",
            _hallar(r"\besquirla|\b(pelot|punet|cod|manot|pinch)azo|\bpatada|(?<!de )\bgolpe[^.,;]{0,30}\bojo|\bse (le )?clavo|"
                    r"pupila en (forma de )?gota|\bhipema|\bpenetrante|\bperforaci|cuerpo extrano", _actual(todo)))
    if signos := _hallar(r"infiltrad\w+ corneal|(ulcera|absceso|(lesion|mancha) blanca).{0,12}corne|hipopion|\bpus\b.{0,12}camara", todo):
        agregar("cornea", "Infección corneal", signos)
    else:
        agregar("cornea", "Infección corneal", _hallar(r"lentes? de contacto|lentillas", todo), dolor)
    agregar("orbita", "Celulitis orbitaria", _hallar(r"\bfiebre|\bfebril|temperatura de (38|39|40)", todo),
            _hallar(r"parpado|orbit|proptosis|exoftalm|sobresale|hinchad|hinchazon|al mover|no (se )?mueve", todo))
    if desde < 10:
        agregar("leucocoria", "Reflejo pupilar blanco en un niño",
                _hallar(r"leucocoria|(reflejo|pupila|\bflash|brill).{0,30}blan[cq]|blan[cq]\w*.{0,15}pupila", todo))
    agregar("neurologica", "Causa neurológica: parálisis del tercer par u otra",
            _hallar(diplopia, relato),
            _hallar(r"parpado.{0,20}\bca(id|e)|(caida|cerro|cayo).{0,8}parpado|ptosis|midriasis|anisocoria|"
                    r"pupila.{0,20}(dilatad|grande|fija|no reacciona)", _actual(todo)))
    agregar("endoftalmitis", "Infección intraocular tras un procedimiento",
            _hallar(r"(cirugia|\boper\w+|inyeccion)[^.,;]{0,50}\b(dias?|semanas?|reciente|ayer)\b|inyeccion intravitrea|"
                    r"\b(dias?|semanas?)\b[^.,;]{0,25}(cirugia|\boper\w+|inyeccion)", todo),
            [*dolor, *perdida, *_hallar(r"\bve (peor|menos)", relato)])
    if not alarmas:  # la causa puede ser cualquiera: solo si nada mas concreto la explica
        if subito:
            agregar("perdida_subita", "Pérdida o cambio brusco de visión", subito, [*vision, *perdida])
        else:
            agregar("perdida_subita", "Pérdida o cambio brusco de visión", _hallar(RECIENTE, relato), perdida)
    return alarmas


def con_respuestas(alarmas: list[Alarma], respuestas: dict[str, bool]) -> list[Alarma]:
    """Suma los "si". Un "no" nunca borra lo que consta en el caso: se muestran los dos."""
    salida = {a.id: a for a in alarmas}
    for id, p in PREGUNTAS.items():
        if id not in respuestas:
            continue
        previa = salida.get(id)
        if respuestas[id]:
            datos = [f"Respuesta «sí»: {p['pregunta']}", *(previa.datos if previa else [])]
            salida[id] = replace(previa, datos=datos) if previa else Alarma(id, p["sospecha"], datos)
        elif previa:
            salida[id] = replace(previa, datos=[*previa.datos, "Se respondió «no» a la pregunta: conviene revisarlo"])
    return list(salida.values())
