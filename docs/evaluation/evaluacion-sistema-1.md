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
