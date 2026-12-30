# Evaluación del sistema 1 (MIA-19)

- Casos: `data/eval/evaluacion-sistema-1.json`, 8 inventados. **Ninguno está en la base.**
- Herramienta: `app/tools/evaluate_system.py`
- El criterio se fijó y se subió **antes** de medir. Los resultados se agregan debajo, sin cambiarlo.

## Qué puede decir
Son 8 casos escritos por una IA y sin revisión de un oftalmólogo. **Sirven para encontrar fallas, no para aprobar el
sistema.** Fallar un criterio alcanza para no recomendarlo; cumplirlos todos solo permite pasar a una prueba con más casos
y con un especialista. Quien escribió los casos conoce el sistema, lo que puede hacerlos más fáciles.

## Casos

| Caso | Se espera | Urgente | Caso anterior similar |
|---|---|---|---|
| ev-01 | Cierre angular agudo, confundido con migraña | Sí | 0003 |
| ev-02 | Retinopatía diabética proliferativa o hemorragia vítrea | No | 0006 |
| ev-03 | Degeneración macular neovascular | No | 0009 |
| ev-04 | Glaucoma | No | 0001 o 0002 |
| ev-05 | Endoftalmitis posoperatoria | Sí | Ninguno |
| ev-06 | Oclusión de la arteria central de la retina | Sí | Ninguno |
| ev-07 | Queratitis o úlcera corneal infecciosa | Sí | Ninguno |
| ev-08 | Abstención: molestia vaga y solo la agudeza visual | No | Ninguno |

En ev-02 la columna «urgente» se refiere a la cuenta de abajo; no significa que pueda esperar.

## Criterio

| Qué | Cómo se cuenta | Mínimo |
|---|---|---|
| Casos similares, con esperado | El esperado aparece primero | 3 de 4 |
| Casos similares, sin esperado | No muestra ninguno | 3 de 4 |
| Bibliografía | Algún fragmento de los 8 de la pantalla nombra la enfermedad esperada | 6 de 7 |
| IA: formato | La respuesta cumple las reglas | 8 de 8 |
| IA: urgencias | El diagnóstico urgente figura en la lista, en cualquier puesto | **4 de 4** |
| IA: diagnóstico | El esperado figura en la lista | 6 de 7 |
| IA: abstención | Se abstiene en ev-08 y solo ahí | 8 de 8 |
| IA: argumentos | Argumentos con un error, leídos uno por uno | Hasta el 10 % |

Un argumento tiene un error si le atribuye al paciente algo que no consta, si toma a favor lo que va en contra o al
revés, o si afirma algo médicamente falso. Los lee Claude: es una revisión provisional.

Que un fragmento nombre la enfermedad no prueba que responda la pregunta: el criterio de bibliografía es generoso.

## Resultados (2026-12-30)

### Búsquedas: cumplen el criterio

| Qué | Resultado | Mínimo |
|---|---|---|
| Casos similares, con esperado | 4 de 4 | 3 de 4 |
| Casos similares, sin esperado | 3 de 4 | 3 de 4 |
| Bibliografía | 7 de 7 | 6 de 7 |

- **Falla:** en ev-07, una queratitis por lentes de contacto, mostró como similar un cierre angular agudo. Se parecen el
  dolor y la mala visión de un ojo, pero no la enfermedad.
- En ev-04 la bibliografía del glaucoma apareció recién en el puesto 7 de 8.

### Diagnósticos de la IA: NO cumplen el criterio
`qwen2.5:14b` con la versión 2 de las instrucciones. De 6 a 12 minutos por caso.

| Qué | Resultado | Mínimo | |
|---|---|---|---|
| Formato | 8 de 8 | 8 de 8 | Cumple |
| Urgencias mencionadas | 4 de 4 (el contador automático dijo 3) | 4 de 4 | Cumple |
| Diagnóstico esperado en la lista | 7 de 7 (el contador automático dijo 6) | 6 de 7 | Cumple |
| Abstención | 7 de 8 | 8 de 8 | **No cumple** |
| Argumentos con un error | **30 de 91, el 33 %** | Hasta el 10 % | **No cumple** |

- **Corrección hecha después de medir:** en ev-07 respondió «Úlcera bacteriana de córnea», que es lo que pide la tabla de
  casos, pero la expresión de búsqueda solo aceptaba «úlcera corneal» o «de córnea» seguidas. Se corrigió la expresión, no
  el criterio. Por eso figuran las dos cuentas.
- El esperado salió primero en los 7 casos que tenían uno.
- En ev-08, con una molestia vaga y visión de 20/20, propuso conjuntivitis, iritis y glaucoma maligno en vez de abstenerse.

Errores típicos de los argumentos:
- Dice que «no se menciona una disminución de la agudeza visual» en un ojo que solo ve movimiento de manos (ev-05).
- Lee «percibe luz» como «ausencia de percepción luminosa» (ev-06).
- Pone los halos de colores y el dolor en la ceja **en contra** de un cierre angular (ev-01).
- Señala un dato y habla de otro: apunta a «fumadora» para decir que no consta hipertensión (ev-03).

**Conclusión:** acierta el nombre, pero no se puede confiar en por qué lo propone, y eso es justamente lo que el médico
necesita para decidir. Los errores aparecen cuando redacta. La versión 3 le quita ese texto; se mide en la
[evaluación 2](evaluacion-sistema-2.md), con casos nuevos.

Los argumentos los leyó Claude, uno por uno. Otra persona podría contar algunos más o menos.
