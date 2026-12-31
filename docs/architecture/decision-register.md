# Decisiones abiertas

Cada una se resuelve con un ADR antes de programar lo que dependa de ella.

| ID | Decisión | Bloquea | Qué hace falta |
|---|---|---|---|
| D-02 | Origen de las imágenes de los casos | MIA-14 | Resuelta solo para evaluar modelos (ADR-0009). Falta decidir las de los casos, que siguen siendo sintéticas |
| D-03 | Peso de datos clínicos y texto en la similitud | MIA-11 | ADR-0006 propuesto, con valores provisionales; falta el criterio de un oftalmólogo |
| D-04 | Primer modelo multimodal | MIA-15 | ADR-0007 propone Ollama con un modelo provisional; ADR-0012 prepara ChatGPT y Claude, de pago y sin evaluar; ADR-0008 propone FLAIR para fondo de ojo. Falta evaluar la calidad (ADR-0009) |
| D-08 | Licencia comercial de FLAIR y sus datos | MIA-24 | Revisión legal de pesos, datos de entrenamiento y codificador de texto |
| D-09 | Modelo para OCT | MIA-25 | Licencia de RETFound o VisionFM, o entrenar un clasificador sobre DINOv2 |
| D-10 | Bibliografía `personal_use` en el producto comercial | Salida comercial | Licencia de cada fuente, o excluirla del producto |
| D-05 | Bibliografía real con un proveedor externo | MIA-16 | Modelo local suficiente, o revisión de derechos y cambio de política |
| D-06 | Tecnología de la interfaz | MIA-17 | ADR-0010 propone HTML y JavaScript sin framework, servidos por FastAPI |
| D-07 | Uso de casos reales anonimizados | MIA-21 | Privacidad, autorización y anonimización |

## Resueltas
- ADR-0001: MVP en Python/FastAPI.
- ADR-0002: clasificación de datos.
- ADR-0003: alcance único en oftalmología.
- ADR-0004: reportes de casos publicados como bibliografía.
- ADR-0005: modelo de embeddings `qwen3-embedding:0.6b`, de 1024 dimensiones (D-01).
- ADR-0009: imágenes públicas, solo para evaluar modelos (D-02, en parte).
