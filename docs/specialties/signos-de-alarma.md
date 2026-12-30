# Signos de alarma: borrador para revisión

> **Sin aprobar.** Lo escribió Claude, no un especialista. El código está apagado (`ALARMS_DRAFT=false`)
> hasta que un oftalmólogo apruebe o corrija esta tabla. No usar con pacientes.

## Por qué
`qwen2.5:14b` recibió un caso sintético con dolor en la sien, cansancio al masticar, pérdida súbita de
visión y papila pálida e hinchada, y no mencionó la arteritis de células gigantes. Una urgencia no puede
depender de que un modelo de lenguaje la recuerde.

## Cómo funciona
Busca palabras en el caso, sin IA, y señala el dato encontrado. No diagnostica ni aconseja tratamiento.
**Que no aparezca ninguna alarma no descarta una urgencia.**

## Reglas a revisar

| Alarma | Se activa cuando consta | ¿Correcta? |
|---|---|---|
| Arteritis de células gigantes | 50 años o más; dolor en la sien, al masticar, en la mandíbula o el cuero cabelludo, o polimialgia; y pérdida de visión, visión doble o papila hinchada | |
| Presión muy alta o cierre angular | Presión de 40 mmHg o más; o ángulo cerrado con dolor, náuseas, vómitos o halos | |
| Desgarro o desprendimiento de retina | Cortina, telón, sombra que avanza, desgarro o desprendimiento; o destellos junto con moscas volantes | |
| Lesión química | Contacto con lejía, cáustico, ácido, álcali, limpiador u otro producto | |
| Traumatismo | Golpe, esquirla, cuerpo extraño, perforación o hipema | |
| Infección corneal | Infiltrado, úlcera o absceso corneal, o hipopion; o dolor con lentes de contacto | |
| Celulitis orbitaria | Fiebre con afectación del párpado, la órbita o los movimientos del ojo | |
| Reflejo pupilar blanco | Reflejo o pupila de color blanco en menores de 10 años | |
| Causa neurológica | Visión doble con párpado caído o pupila alterada | |
| Infección tras un procedimiento | Dolor después de una cirugía o inyección reciente | |
| Pérdida o cambio brusco de visión | Inicio súbito, si no se activó ninguna otra | |

Para llevar esta tabla y los casos impresos:
`python services/api/app/tools/review_sheet.py reports/revision-oftalmologo.html`, y desde el navegador, imprimir.

## Preguntas para el especialista
1. ¿Falta alguna urgencia? No están, por ejemplo, la neuritis óptica, la escleritis ni la DMAE neovascular
   de inicio reciente.
2. ¿Los límites son adecuados (40 mmHg, 50 años, 10 años)?
3. ¿Qué debe leer el médico en cada caso, y con qué plazo?
4. ¿Qué alarmas serían tan frecuentes que se dejarían de mirar?

## Límites conocidos
- Solo entiende español, y unas pocas formas de decir cada cosa. Las negaciones se tratan de forma simple.
- En los 18 casos y 32 consultas sintéticos señala lo esperado, pero las reglas se escribieron
  **con esos casos a la vista**: no mide su sensibilidad.
