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
