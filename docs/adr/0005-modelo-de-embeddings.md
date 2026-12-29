# ADR-0005: Modelo y dimensión de embeddings

- Estado: Propuesto
- Fecha: 2026-12-29
- Resuelve, si se acepta: D-01

## Contexto
La búsqueda por significado (MIA-06, MIA-07 y MIA-11) necesita un modelo local, gratuito,
que entienda español e inglés y funcione sin GPU dedicada. Cambiarlo después obliga a
calcular de nuevo todos los vectores.

## Comparación
Tres modelos servidos por Ollama 0.40.25 en un Ryzen 5 5625U, solo con CPU. Se usaron
44 preguntas en español, redactadas evitando las palabras del texto: 24 sobre 33 reportes
en inglés y 20 sobre un libro en español. Total: 1133 fragmentos.

| | `qwen3-embedding:0.6b` | `bge-m3` | `nomic-embed-text-v2-moe` |
|---|---|---|---|
| Respuesta entre los 5 primeros | **37 de 44 (84 %)** | 31 (70 %) | 31 (70 %) |
| Respuesta entre los 10 primeros | **41 de 44 (93 %)** | 35 (80 %) | 35 (80 %) |
| Respuesta en primer lugar | 48 % | 43 % | 43 % |
| MRR@10 | **0,62** | 0,54 | 0,55 |
| MRR@10, fuentes en inglés / español | 0,68 / 0,55 | 0,60 / 0,47 | 0,57 / 0,54 |
| Segundos por 100 fragmentos | 169 | 81 | **43** |
| Milisegundos por pregunta | 276 | 103 | **70** |
| Indexar todo (unos 24 000 fragmentos) | 11 h | 5 h | **3 h** |
| Dimensión | 1024 | 1024 | 768 |
| Licencia | Apache 2.0 | MIT | Apache 2.0 |

`qwen3.8:27b`, ya instalado, no se comparó: es un modelo de conversación e imágenes, y
Ollama no le declara la función de embeddings.

## Decisión propuesta
1. Usar `qwen3-embedding:0.6b` con 1024 dimensiones, servido por Ollama en el equipo.
2. Las preguntas llevan la instrucción del modelo (`Instruct: ...\nQuery:...`); los fragmentos, no.
3. Guardar con cada vector el modelo y su identificador (`ac6da0dfba84`), y no mezclar
   vectores de modelos distintos.
4. Rechazar direcciones de Ollama que no sean locales y modelos en la nube.

## Motivo
En una consulta importa más encontrar el pasaje que la velocidad: 0,3 segundos por
pregunta es aceptable, y la indexación completa se hace una sola vez, por partes.

## Límites de la prueba
- **La ventaja no es concluyente.** En los 5 primeros, Qwen acierta 8 preguntas que
  `bge-m3` falla y falla 2 que este acierta (p = 0,11). El intervalo del 95 % de la
  diferencia de MRR incluye el cero: de -0,01 a +0,18. Con `nomic`: de -0,05 a +0,19.
- Las preguntas las escribió una IA y no las revisó un oftalmólogo.
- Hay un solo libro en español, con errores de OCR.
- La corrección se comprueba por palabras clave, no leyendo cada fragmento.
- Qwen se probó con cuantización Q8 y los otros dos con F16, que es como los ofrece Ollama.
- Los tres fallan preguntas. MIA-07 debe combinar los vectores con búsqueda por texto.

## Alternativas
- `nomic-embed-text-v2-moe`: cuatro veces más rápido y sin diferencia demostrada frente a
  `bge-m3`. Es la opción si pesa más el tiempo de indexación, pero solo admite 512 tokens.
- `bge-m3`: no destacó en ninguna medida.

## Consecuencias
- Ollama pasa a ser un requisito del proyecto. Funciona sin red una vez descargado el modelo.
- MIA-06 crea la columna de 1024 dimensiones en una migración nueva.
- Conviene repetir la prueba al ampliar las preguntas o antes de cambiar de modelo.

## Repetir la prueba
```powershell
ollama pull qwen3-embedding:0.6b
ollama pull bge-m3
ollama pull nomic-embed-text-v2-moe
docker compose exec api python -m app.tools.compare_embeddings --libro "Bradford" --out /reports/embeddings.json
```
