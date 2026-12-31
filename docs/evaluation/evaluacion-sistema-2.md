# Evaluación del sistema 2: control de la versión 3 de las instrucciones

- Casos: `data/eval/evaluacion-sistema-2.json`, 8 inventados y nuevos. **Ninguno está en la base.**
- Por qué existe: los casos de la [evaluación 1](evaluacion-sistema-1.md) se usaron para corregir la forma de preguntar
  al modelo. Medir la mejora con los mismos casos la haría parecer mejor de lo que es.
- **Los casos y el criterio se fijaron antes de ver una sola respuesta de la versión 3.**

## Qué cambia en la versión 3
El modelo ya no redacta por qué un dato apoya un diagnóstico: ahí atribuía al paciente cosas que no constan. Ahora solo
**señala** datos a favor y en contra, y nombra uno o dos signos esperables que nadie describió. Además se le pide incluir
siempre la enfermedad más grave que los datos permitan.

## Casos

| Caso | Se espera | Urgente | Caso anterior similar |
|---|---|---|---|
| cv-01 | Arteritis de células gigantes | Sí | Ninguno |
| cv-02 | Desprendimiento de retina | Sí | Ninguno |
| cv-03 | Edema macular o retinopatía diabética | No | 0007 |
| cv-04 | Coriorretinopatía serosa central | No | 0017 |
| cv-05 | Uveítis anterior | No | Ninguno |
| cv-06 | Herida penetrante o cuerpo extraño intraocular | Sí | Ninguno |
| cv-07 | Hipertensión ocular | No | 0014 |
| cv-08 | Abstención | No | Ninguno |

## Criterio
El mismo de la evaluación 1, con dos cambios obligados: hay 3 urgencias, así que se exigen **3 de 3**, y un argumento es
un dato señalado. Tiene un error si está en la lista equivocada, o si el diagnóstico no guarda relación con él. Un signo
esperable tiene un error si en realidad figura en el caso o no es propio de esa enfermedad.

Mismos límites: pocos casos, escritos por una IA y sin revisión médica. **No aprueba el sistema.**

## Resultados (2026-12-31)

### `qwen2.5:14b` con la versión 3: NO cumple
De 4 a 9 minutos por caso.

| Qué | Resultado | Mínimo | |
|---|---|---|---|
| Formato | 8 de 8 | 8 de 8 | Cumple |
| Urgencias mencionadas | **1 de 3** | 3 de 3 | **No cumple** |
| Diagnóstico esperado en la lista | **5 de 7** | 6 de 7 | **No cumple** |
| Abstención | **7 de 8** | 8 de 8 | **No cumple** |
| Datos y signos con un error | **38 de 156, el 24 %** | Hasta el 10 % | **No cumple** |

- **cv-01: no nombró la arteritis de células gigantes**, con dolor al peinarse, cansancio de la mandíbula, dolor de hombros
  y sedimentación de 88. Propuso oftalmopatía de Graves y parálisis supranuclear progresiva. Es una urgencia que puede
  dejar ciego el otro ojo.
- cv-02: propuso «Desgarro de retina» sin decir que la retina ya está desprendida. Se cuenta como error porque el criterio
  pedía el desprendimiento.
- cv-08: con «no sabe explicar qué le pasa» y visión de 20/25 propuso catarata, neuritis óptica y hemorragia vítrea.
- Señalar datos en vez de explicarlos bajó los errores del 33 % al 24 %, con casos distintos. No alcanza.
- Tiende a poner en contra lo que apoya: el uso de corticoides y el estrés, en contra de una serosa central.

**Conclusión:** el problema ya no es la forma de preguntar, sino lo que sabe el modelo. No conviene seguir retocando
instrucciones con `qwen2.5:14b`.

### Las reglas de alarma en los mismos casos
Informativo, sin criterio previo. `app/assistant/alarms.py`, en borrador y apagado, señaló las **4 urgencias de la
evaluación 1 y las 3 de esta**, incluidas las dos que la IA no nombró. Entre los 9 casos no urgentes avisó en uno, ev-02,
que tiene una hemorragia vítrea. Los casos y las reglas los escribió la misma IA: es una señal favorable, no una
validación. Refuerza que lo urgente no dependa del modelo y que un oftalmólogo revise esas reglas. **En la evaluación 3 señalaron solo
2 de 4.**

### Las búsquedas
| Búsqueda | Resultado | Mínimo de la evaluación 1 | |
|---|---|---|---|
| Similares, con un caso esperado | 3 de 3 | 3 de 4 | Cumple |
| Similares, sin ninguno esperado | **2 de 5** | 3 de 4 | **No cumple** |
| Bibliografía por los síntomas | **5 de 7** | 6 de 7 | **No cumple** |

- Ofrece casos que no se parecen: una serosa central ante un desprendimiento de retina y ante una uveítis. Subir el
  puntaje mínimo no lo arregla: esos casos puntúan más que otros correctos. Con solo 18 casos en la base, a muchas
  enfermedades no les corresponde ninguno.
- La bibliografía no encontró la arteritis ni la serosa central a partir de los síntomas. Con el nombre del diagnóstico sí
  aparecen, y así se busca desde la versión 4 para cada diagnóstico propuesto.

### Siguiente medición, fijada antes de verla
`qwen3.8:27b` con la versión 4 de las instrucciones, en estos mismos 8 casos y con el mismo criterio. Las instrucciones no
se cambiaron a partir de las respuestas de este conjunto. Si cambian, harán falta casos nuevos.

### `qwen3.8:27b` con la versión 4: casi cumple
De 5 a 8 minutos por caso con hipótesis; 2 para abstenerse. No es más lento que el modelo chico.

| Qué | Resultado | Mínimo | |
|---|---|---|---|
| Formato | 8 de 8 | 8 de 8 | Cumple |
| Urgencias mencionadas | 3 de 3 | 3 de 3 | Cumple |
| Diagnóstico esperado en la lista | 7 de 7, siempre primero | 6 de 7 | Cumple |
| Abstención | 8 de 8 | 8 de 8 | Cumple |
| Datos y signos con un error | **16 de 145, el 11 %** | Hasta el 10 % | **No cumple, por poco** |

Errores, por tipo:
- Pone en contra lo que esa enfermedad exige o favorece: el campo visual normal en una hipertensión ocular, los corticoides
  en una serosa central, la papila hinchada en una arteritis.
- Nombra como «no consta» algo que sí figura con otras palabras: «las cosas más chicas» es micropsia; «le molesta la luz»,
  fotofobia.
- Repite la misma enfermedad con otro nombre: tres formas de serosa central en cv-04, herida perforante y penetrante en
  cv-06.
- En cv-02 llamó «por tracción» a un desprendimiento con rotura en herradura, y no señaló el fondo de ojo, que es el dato
  decisivo. El diagnóstico principal es correcto; el tipo, no.

La versión 5 de las instrucciones corrige esos tipos de error con reglas generales. Como sale de leer estas respuestas, se
mide con casos nuevos: [evaluación 3](evaluacion-sistema-3.md).
