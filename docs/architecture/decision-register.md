# Decisiones abiertas

Cada una se resuelve con un ADR antes de programar lo que dependa de ella.

| ID | Decisión | Bloquea | Qué hace falta |
|---|---|---|---|
| D-02 | Origen de las imágenes de prueba | MIA-14, MIA-15 | Elegir entre imágenes sintéticas y conjuntos públicos. Estos últimos proceden de pacientes: exigen revisar licencia y modificar ADR-0002. Las sintéticas solo prueban el software, no la calidad de un modelo |
| D-03 | Peso de datos clínicos y texto en la similitud | MIA-11 | ADR-0006 propuesto, con valores provisionales; falta el criterio de un oftalmólogo |
| D-04 | Primer modelo multimodal | MIA-15 | ADR-0007 propone Ollama con un modelo provisional; ADR-0008 propone FLAIR para fondo de ojo. Faltan imágenes de prueba (D-02) y evaluar la calidad |
| D-08 | Licencia comercial de FLAIR y sus datos | MIA-24 | Revisión legal de pesos, datos de entrenamiento y codificador de texto |
| D-09 | Modelo para OCT | MIA-25 | Licencia de RETFound o VisionFM, o entrenar un clasificador sobre DINOv2 |
| D-10 | Bibliografía `personal_use` en el producto comercial | Salida comercial | Licencia de cada fuente, o excluirla del producto |
| D-05 | Bibliografía real con un proveedor externo | MIA-16 | Modelo local suficiente, o revisión de derechos y cambio de política |
| D-06 | Tecnología de la interfaz | MIA-17 | La opción más simple compatible con FastAPI |
| D-07 | Uso de casos reales anonimizados | MIA-21 | Privacidad, autorización y anonimización |

## Resueltas
- ADR-0001: MVP en Python/FastAPI.
- ADR-0002: clasificación de datos.
- ADR-0003: alcance único en oftalmología.
- ADR-0004: reportes de casos publicados como bibliografía.
- ADR-0005: modelo de embeddings `qwen3-embedding:0.6b`, de 1024 dimensiones (D-01).
