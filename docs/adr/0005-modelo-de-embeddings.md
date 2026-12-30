# ADR-0005: Modelo y dimensión de embeddings

- Estado: Aceptado
- Fecha: 2026-12-29
- Resuelve: D-01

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

## Decisión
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
- MIA-06 guarda los vectores de 1024 dimensiones en `ingest.chunk_embeddings`.
- Conviene repetir la prueba al ampliar las preguntas o antes de cambiar de modelo.

## Repetir la prueba
```powershell
ollama pull qwen3-embedding:0.6b
ollama pull bge-m3
ollama pull nomic-embed-text-v2-moe
docker compose exec api python -m app.tools.compare_embeddings --libro "Bradford" --out /reports/embeddings.json
```

## Medición con los libros (2026-12-30)
Con 16.857 fragmentos, de los que solo 644 son de reportes de casos, los libros tapaban a los reportes.
Ahora se buscan por separado: de cada 5 resultados, 3 son de libros y guías y 2 de reportes, cada uno
con su tipo a la vista. Son también dos clases de evidencia distintas (ADR-0004).

Acierto entre los 5 primeros, aceptando la respuesta en cualquier fuente:

| Preguntas | Una sola lista | Por separado |
|---|---|---|
| 24 sobre reportes | 0,50 | 0,96 |
| 12 de términos, sobre reportes | 0,58 | 1,00 |
| 20 sobre libros | 0,85 | 0,75 |

- Exigiendo la fuente prevista, los libros bajan de 0,45 a 0,25: varios libros responden lo mismo, y las
  preguntas se escribieron cuando no estaban indexados.
- Aceptar cualquier fuente es generoso: basta con que el fragmento contenga las palabras esperadas.
- Las preguntas ya se usaron para decidir; hacen falta otras, revisadas por un oftalmólogo.
- Algunos libros escaneados tienen palabras partidas, lo que perjudica la búsqueda por palabras.

## Un fragmento por libro (2026-12-30)
**Causa del 0,25:** exigir un libro concreto era un mal criterio, porque unos 40 documentos explican lo mismo.
Los fallos reales venían de tener solo 3 lugares para libros y de que uno solo ocupara varios.

**Cambio:** se muestra primero el mejor fragmento de cada libro, y la pantalla pide 8 resultados, 5 de libros y 3 de
reportes. La regla para aceptarlo se fijó antes de medir: no perder aciertos con 3 ni con 5 lugares.

Preguntas con la respuesta en algún libro de los mostrados:

| Preguntas | Antes en pantalla (3 libros) | Mismo cambio de lugares, sin variar (5) | Ahora (5) |
|---|---|---|---|
| 24 nuevas, escritas antes de medir | 15 | 16 | **18** |
| 20 anteriores | 15 | 17 | 18 |

- Con 24 preguntas, dos de diferencia no son concluyentes. El cambio se acepta porque no empeora y porque
  muestra 5 libros distintos en lugar de 3 o 4.
- Una de cada cuatro preguntas nuevas sigue sin respuesta en pantalla.
- En los reportes, el acierto con 8 resultados es 0,96. Con 5 baja de 0,96 a 0,92: una pregunta que antes
  respondía un segundo fragmento del mismo libro.
- Las preguntas nuevas ya se usaron para decidir. Las escribió Claude, no un oftalmólogo.
