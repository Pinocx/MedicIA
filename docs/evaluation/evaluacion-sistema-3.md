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
