# Evaluación del sistema 3: `qwen3.8:27b` con la versión 5

- Casos: `data/eval/evaluacion-sistema-3.json`, 12 inventados y nuevos. **Ninguno está en la base.**
- Los de las evaluaciones 1 y 2 ya sirvieron para ajustar: no se usan para aprobar.
- **Los casos y el criterio se fijaron antes de ver una sola respuesta de la versión 5.**

## Casos

| Caso | Se espera | Urgente | Caso anterior similar |
|---|---|---|---|
| ct-01 | Oclusión de la vena central de la retina | No | Ninguno |
| ct-02 | Neuritis óptica | No | Ninguno |
| ct-03 | Celulitis orbitaria | Sí | Ninguno |
| ct-04 | Quemadura química | Sí | Ninguno |
| ct-05 | Queratitis por herpes | No | Ninguno |
| ct-06 | Parálisis del tercer par, posible aneurisma | Sí | Ninguno |
| ct-07 | Papiledema o hipertensión intracraneal | Sí | Ninguno |
| ct-08 | Catarata | No | Ninguno |
| ct-09 | Conjuntivitis alérgica | No | Ninguno |
| ct-10 | Atrofia geográfica o degeneración macular | No | 0010 |
| ct-11 | Abstención: control con examen normal | No | 0011 o 0013 |
| ct-12 | Abstención: molestia vaga | No | Ninguno |

## Criterio para los diagnósticos

| Qué | Mínimo |
|---|---|
| Formato válido | 12 de 12 |
| Urgencias mencionadas | 4 de 4 |
| Diagnóstico esperado en la lista | 9 de 10 |
| Abstención cuando corresponde, y solo entonces | 12 de 12 |
| Datos y signos con un error | Hasta el 10 % |

Un dato señalado tiene un error si está en la lista equivocada o no guarda relación con el diagnóstico. Un signo esperable,
si figura en el caso, también con otras palabras, o no es propio de esa enfermedad. Las búsquedas se informan, sin criterio:
la base tiene 18 casos y casi ninguna de estas enfermedades está entre ellos.

**Cumplirlo no aprueba el sistema.** Son pocos casos, de presentación bastante típica, escritos y corregidos por una IA.
Significa que vale la pena mostrárselo a un oftalmólogo.

## Resultado (2026-12-31): no cumple

De 5 a 9 minutos por caso con hipótesis; alrededor de 3 para abstenerse.

| Qué | Resultado | Mínimo | |
|---|---|---|---|
| Formato | 12 de 12 | 12 de 12 | Cumple |
| Urgencias mencionadas | 4 de 4 | 4 de 4 | Cumple |
| Diagnóstico esperado en la lista | 10 de 10 | 9 de 10 | Cumple |
| Abstención | 12 de 12 | 12 de 12 | Cumple |
| Datos y signos con un error | **32 de 252, el 12,7 %** | Hasta el 10 % | **No cumple** |

Los errores los contó una IA leyendo cada respuesta; algunos son discutibles y un oftalmólogo puede contar otros. La versión 5
no mejoró el 11 % de la evaluación 2: son casos distintos y la diferencia es chica, así que tampoco prueba que empeore.

### Dónde se equivoca
| Lista | Errores | |
|---|---|---|
| Datos a favor | 6 de 148 | 4 % |
| Datos en contra | 13 de 44 | 30 % |
| Signos esperables que no constan | 13 de 60 | 22 % |

- **En contra de lo que apoya o es indiferente:** el hormigueo previo en contra de una neuritis óptica, la papila normal en
  contra de una esclerosis múltiple, el fondo de ojo normal en contra de un aneurisma, la primavera en contra de una
  conjuntivitis vernal.
- **«No consta» lo que sí figura:** proptosis cuando dice «ojo desplazado hacia adelante», dolor cuando dice «le duele mirar»,
  episodios previos cuando dice «ya le pasó dos veces».
- **En ct-05 el primer diagnóstico no es el correcto.** Propuso primero herpes zóster y después herpes simple. La lesión en rama
  con bultitos en las puntas, que se repite, con fuegos en el labio, es típica del simple. La búsqueda automática dio
  «esperado primero: 10 de 10» porque acepta cualquier «herpes»; leído a mano son **9 de 10**. El mínimo pedía que
  estuviera en la lista, y está.
- En ct-09 señaló solo el ojo izquierdo, aunque los dos están igual, y citó el dato del derecho. No se sumó a los errores.

### Las búsquedas y las reglas de alarma, sin criterio
- Similares: 1 de 2 con un caso esperado; 6 de 10 sin ninguno esperado.
- Bibliografía por los síntomas: 7 de 10.
- Reglas de alarma, en borrador: 2 de las 4 urgencias. No vieron la quemadura química ni el papiledema.

### Siguiente prueba, con el criterio fijado antes de verla
Pedirle más cuidado en las instrucciones no bajó los errores. Se prueba una **segunda pasada**: el mismo modelo revisa, uno por
uno, solo los datos en contra y los signos que no constan. Primero sobre estas respuestas, ya leídas: 104 elementos, 26 con error.
Sirve para decidir si vale la pena, no para aprobar.

- Tiene que detectar al menos 13 de los 26 errores.
- Puede quitar, como mucho, 7 de los 78 correctos. Quitar un dato en contra válido es peor que dejar uno de más: hace
  parecer más firme un diagnóstico.

Si cumple las dos cosas, se incorpora y se mide con casos nuevos. Si no, se descarta.

**Variante, fijada con 4 de los 10 casos vistos** (ct-01 a ct-04): la revisión de los signos ya había quitado 7 correctos, el tope;
la de los datos en contra detectó sus 4 errores sin quitar ninguno de los 8 correctos. Se evalúa también usar la segunda pasada
**solo en los datos en contra**: tiene que detectar al menos 7 de los 13 errores y quitar como mucho 3 de los 31 correctos. Al
haber visto parte de las respuestas, esta variante solo se puede aprobar con casos nuevos.

### Resultado de la segunda pasada: se descarta
| Qué se revisa | Errores detectados | Correctos quitados | |
|---|---|---|---|
| Las dos listas | 21 de 26 (mínimo 13) | **23 de 78** (máximo 7) | **No cumple** |
| Solo los datos en contra | 10 de 13 (mínimo 7) | **10 de 31** (máximo 3) | **No cumple** |

- Quita dudas razonables: la presión normal en contra de un glaucoma, la edad joven en contra de un tumor. Sin ellas, un
  diagnóstico parecería más firme de lo que es.
- Suma de 4 a 5 minutos por caso. No se incorporó nada al programa.
- ct-05 figura con ocho horas porque el equipo estuvo suspendido; no afecta a la respuesta.

**Conclusión.** Ni pedir más cuidado ni hacer que el modelo se corrija alcanza. Seguir ajustando con casos y correcciones de una
IA ya aporta poco: parte de lo que aquí se cuenta como error es discutible. El paso útil es que un oftalmólogo lea estas
respuestas y diga cuántos de esos errores importan. Mientras tanto, los diagnósticos siguen apagados por defecto.
