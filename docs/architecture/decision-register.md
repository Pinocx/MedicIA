# Decisiones abiertas

Cada una se resuelve con un ADR antes de programar lo que dependa de ella.

| ID | Decisión | Bloquea | Qué hace falta |
|---|---|---|---|
| D-01 | Modelo y dimensión de embeddings | MIA-06, MIA-11 | Prueba hecha; ADR-0005 propone `qwen3-embedding:0.6b` y espera aprobación |
| D-02 | Origen de las imágenes de prueba | MIA-14, MIA-15 | Elegir entre imágenes sintéticas y conjuntos públicos. Estos últimos proceden de pacientes: exigen revisar licencia y modificar ADR-0002 |
| D-03 | Peso de datos clínicos y texto en la similitud | MIA-11 | Evaluación con casos sintéticos y criterio de un oftalmólogo |
| D-04 | Primer modelo multimodal | MIA-12, MIA-15 | Costo, condiciones de uso y calidad |
| D-05 | Bibliografía real con un proveedor externo | MIA-16 | Modelo local suficiente, o revisión de derechos y cambio de política |
| D-06 | Tecnología de la interfaz | MIA-17 | La opción más simple compatible con FastAPI |
| D-07 | Uso de casos reales anonimizados | MIA-21 | Privacidad, autorización y anonimización |

## Resueltas
- ADR-0001: MVP en Python/FastAPI.
- ADR-0002: clasificación de datos.
- ADR-0003: alcance único en oftalmología.
- ADR-0004: reportes de casos publicados como bibliografía.
