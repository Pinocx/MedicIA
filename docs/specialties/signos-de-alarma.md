# Signos de alarma: borrador para revisión

> **Sin aprobar.** Lo escribió Claude, no un especialista. El código está apagado (`ALARMS_DRAFT=false`)
> hasta que un oftalmólogo apruebe o corrija esta tabla. No usar con pacientes.

## Por qué
`qwen2.5:14b` recibió un caso sintético con dolor en la sien, cansancio al masticar, pérdida súbita de
visión y papila pálida e hinchada, y no mencionó la arteritis de células gigantes. Una urgencia no puede
depender de que un modelo de lenguaje la recuerde.

## Cómo funciona
1. **Lista de sí o no:** 11 preguntas que responde el médico
   ([texto completo](../../services/api/app/assistant/alarm_questions.json)). Un «sí» muestra el aviso. Lo que falta se
   muestra como «sin responder», nunca como «no».
2. **Reglas sobre el texto, como apoyo:** buscan palabras en el caso, sin IA, y señalan el dato encontrado. Si
   contradicen un «no», se muestran las dos cosas.

No diagnostica ni aconseja tratamiento.
**Que no aparezca ninguna alarma no descarta una urgencia.**

## Reglas a revisar

| Alarma | Se activa cuando consta | ¿Correcta? |
|---|---|---|
| Arteritis de células gigantes | 50 años o más; dolor en la sien, al masticar, al peinarse, en la mandíbula o el cuero cabelludo, o polimialgia; y pérdida de visión, visión doble o papila hinchada | |
| Presión muy alta o cierre angular | Presión de 40 mmHg o más; o ángulo cerrado o cámara anterior estrecha, con dolor, náuseas, vómitos o halos | |
| Desgarro o desprendimiento de retina | Cortina, telón, velo, sombra que avanza, desgarro o desprendimiento; o destellos junto con moscas volantes | |
| Lesión química | Contacto con lejía, cloro, cal, cemento, cáustico, ácido, álcali, limpiador u otro producto | |
| Traumatismo | Golpe en el ojo, objeto clavado, esquirla, cuerpo extraño, pupila en gota, perforación o hipema | |
| Infección corneal | Infiltrado, úlcera, absceso o mancha blanca corneal, o hipopion; o dolor con lentes de contacto | |
| Celulitis orbitaria | Fiebre con hinchazón, ojo que sobresale o afectación del párpado o de los movimientos del ojo | |
| Reflejo pupilar blanco | Reflejo o pupila de color blanco en menores de 10 años | |
| Causa neurológica | Visión doble con párpado caído o pupila alterada | |
| Infección tras un procedimiento | Dolor o peor visión después de una cirugía o inyección de hace días o semanas | |
| Pérdida o cambio brusco de visión | Inicio súbito, o dejar de ver en las últimas horas o días, si no se activó ninguna otra | |

Para llevar esta tabla y los casos impresos:
`python services/api/app/tools/review_sheet.py reports/revision-oftalmologo.html`, y desde el navegador, imprimir.
Con `--casos data/eval/evaluacion-sistema-3.json --respuestas reports/evaluacion-sistema-3.json` agrega lo que propuso la IA,
para corregirlo dato por dato.

## Preguntas para el especialista
1. ¿Falta alguna urgencia? No están, por ejemplo, la neuritis óptica, la escleritis ni la DMAE neovascular
   de inicio reciente. Tampoco el **papiledema** (papila hinchada en los dos ojos, con dolor de cabeza): ni las reglas ni
   la lista de sí o no lo cubren, y en la evaluación 3 pasó sin aviso.
2. ¿Los límites son adecuados (40 mmHg, 50 años, 10 años)?
3. ¿Qué debe leer el médico en cada caso, y con qué plazo?
4. ¿Qué alarmas serían tan frecuentes que se dejarían de mirar?
5. Buscar palabras deja pasar cerca de una de cada tres urgencias. ¿Le resultaría práctico responder la lista de sí
   o no al empezar la consulta? ¿Qué preguntas quitaría para que sea más corta?

## Límites conocidos
- Solo entiende español, y unas pocas formas de decir cada cosa. Las negaciones se tratan de forma simple.
- Lo que se describe como ocurrido hace años no activa las alarmas de retina, traumatismo ni causa neurológica.

## Medición con consultas nuevas (2026-12-30)
Se escribieron 68 consultas inventadas y se registraron en Git antes de medir (`data/eval/consultas-alarmas.json`):
un grupo para corregir las reglas y otro reservado para comprobarlas una sola vez. Cada uno tiene 22
urgencias y 12 consultas sin urgencia. Se cuenta la alarma esperada.

| Reglas | Ajuste: detectadas | Reserva: detectadas | Reserva: falsas alarmas |
|---|---|---|---|
| `borrador-1` | 4 de 22 | 8 de 22 | 1 de 12 |
| `borrador-2`, corregidas con el grupo de ajuste | 22 de 22 | **15 de 22** | 1 de 12 |

**El dato que vale es 15 de 22: se escapa cerca de una de cada tres urgencias.** El 22 de 22 solo indica que
se corrigieron los fallos ya vistos.
- Ni siquiera el grupo reservado es independiente: las reglas y las consultas tienen el mismo autor, así que
  con la forma de escribir de un médico el resultado puede ser peor.
- Seguir agregando palabras no resuelve el problema: siempre habrá otra manera de decirlo.
- **Aun aprobadas, estas reglas no bastan solas.** Por eso se agregó la lista de sí o no (`borrador-3`),
  que no depende de interpretar texto. No se midió: hace falta probarla con médicos.
- El grupo reservado ya se usó: no sirve para comprobar otra versión.

## Con los casos de las evaluaciones del sistema (2026-12-31)
Informativo, sin criterio previo. Las reglas señalaron 9 de las 11 urgencias: las 4 de la evaluación 1, las 3 de la 2 y
2 de las 4 de la 3. No vieron una quemadura con destapacañerías, palabra que no conocen (la lista de sí o no sí la
pregunta), ni un papiledema. **No se agregaron palabras para esos dos casos:** taparían el fallo sin resolverlo.
