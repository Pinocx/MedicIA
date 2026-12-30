"""Signos de alarma por reglas fijas, sin modelos de IA (MIA-27). BORRADOR sin aprobar por un especialista.

Solo senala un dato que consta y por que conviene mirarlo ya. No diagnostica, y que no haya
alarmas no significa que no haya una urgencia. Protocolo: docs/specialties/signos-de-alarma.md
"""
import re
import unicodedata
from dataclasses import dataclass

from ..cases.schema import DatosClinicos

VERSION = "borrador-1"
AVISO = ("Reglas en borrador, sin aprobar por un oftalmólogo. Que no aparezca ninguna alarma no descarta una "
         "urgencia: solo se buscan unas pocas palabras.")
PIO_MUY_ALTA = 40  # mmHg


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


SUBITO = r"\bsubit|\bde golpe\b|\brepentin|\bbrusc|\bde pronto\b|\bde un dia para (el )?otro\b"
VISION = r"\bvision\b|\bve\b|\bver\b|\bvista\b|\bceguera\b"
DOLOR = r"\bdolor|\bduele"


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

    subito, vision, dolor = _hallar(SUBITO, relato), _hallar(VISION, relato), _hallar(DOLOR, relato)

    if hasta >= 50:
        agregar("arteritis", "Arteritis de células gigantes: riesgo para el otro ojo",
                _hallar(r"\bsien(es)?\b|cefalea temporal|mastica|mandibul|cuero cabelludo|polimialgia", todo),
                [*(vision if subito or _hallar(r"\bperdida\b", relato) else []), *_hallar(r"\bdiplopia|vision doble", relato),
                 *_hallar(r"papila.{0,30}(hinchad|edema)|edema.{0,15}papila", examen)])

    presion = e.presion_intraocular_mmHg
    altas = [f"Presión intraocular {o}: {v:g} mmHg" for o in ("OD", "OI")
             if presion and (v := getattr(presion, o)) is not None and v >= PIO_MUY_ALTA]
    agregar("presion", "Presión intraocular muy alta o cierre angular agudo", altas)
    if not altas:
        agregar("presion", "Presión intraocular muy alta o cierre angular agudo",
                _hallar(r"\bcerrad[oa]|\bcierre angular", todo), [*dolor, *_hallar(r"nausea|vomito|\bhalos?\b", relato)])

    retina = _hallar(r"\bcortina|\btelon|sombra que (avanza|crece|sube|baja)|(desgarro|desprendimiento) (de (la )?)?retin", todo)
    destellos = _hallar(r"destello|relampago|fotopsia", relato)
    moscas = _hallar(r"mosca|\bmotas?\b|miodesopsia|telarana", relato)
    if retina:
        agregar("retina", "Desgarro o desprendimiento de retina", retina)
    else:
        agregar("retina", "Desgarro o desprendimiento de retina", destellos, moscas)

    agregar("quimico", "Lesión química: el lavado no debe esperar",
            _hallar(r"\blejia|\bcaustic|\bsoda\b|\bcal viva|\balcali|\bacido\b|\bamoniaco|quemadura quimica|"
                    r"salpic\w+.{0,30}(limpiador|producto|quimic|detergente|solvente|cemento)", relato))
    agregar("trauma", "Traumatismo ocular: posible herida abierta o cuerpo extraño",
            _hallar(r"\besquirla|\bpelotazo|\bpunetazo|\bgolpe en|\bhipema|\bpenetrante|\bperforaci|cuerpo extrano", todo))
    if signos := _hallar(r"infiltrad\w+ corneal|(ulcera|absceso).{0,12}corne|hipopion", todo):
        agregar("cornea", "Infección corneal", signos)
    else:
        agregar("cornea", "Infección corneal", _hallar(r"lentes? de contacto|lentillas", todo), dolor)
    agregar("orbita", "Celulitis orbitaria", _hallar(r"\bfiebre|\bfebril", todo),
            _hallar(r"parpado|orbit|proptosis|no (se )?mueve", todo))
    if desde < 10:
        agregar("leucocoria", "Reflejo pupilar blanco en un niño",
                _hallar(r"leucocoria|(reflejo|pupila).{0,12}blanc", todo))
    agregar("neurologica", "Causa neurológica: parálisis del tercer par u otra",
            _hallar(r"diplopia|vision doble|\bve doble", relato),
            _hallar(r"parpado caido|caida del parpado|ptosis|pupila.{0,20}dilatad|midriasis|anisocoria", todo))
    agregar("endoftalmitis", "Infección intraocular tras un procedimiento",
            _hallar(r"(cirugia|operad\w|operacion|inyeccion).{0,40}(dias?|semanas?|intravitre|reciente)|inyeccion intravitrea",
                    todo), dolor)
    if not alarmas:  # la causa puede ser cualquiera: solo si nada mas concreto la explica
        agregar("perdida_subita", "Pérdida o cambio brusco de visión", subito, vision)
    return alarmas
