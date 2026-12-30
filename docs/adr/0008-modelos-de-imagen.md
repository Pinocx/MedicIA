# ADR-0008: Modelos de imagen y uso comercial previsto

- Estado: Propuesto. La base común y los adaptadores están programados; FLAIR funciona solo en modo investigación
- Fecha: 2026-12-29
- Relacionado con: D-02 y D-04, que siguen abiertas; ADR-0002 y ADR-0007

## Contexto
Se evaluó aprovechar modelos de oftalmología ya entrenados, en lugar de entrenar uno desde cero.
El uso futuro de Medic IA será comercial, y eso limita qué modelos y datos pueden emplearse.

## Decisión propuesta
1. **Uso previsto.** Comercial en el futuro. No cambia el alcance: SaaS y facturación siguen fuera
   (ADR-0003), y no autoriza ningún uso con pacientes.
2. **Licencias.** En modo comercial solo arranca un modelo con derechos comerciales verificados.
   Se revisan por separado código, pesos, datos de entrenamiento y dependencias.
3. **Primer candidato para fondo de ojo: FLAIR.** En modo investigación ya
   puede usarse con imágenes sintéticas; el uso comercial espera la revisión legal.
4. **OCT: sin modelo elegido.** DINOv2 es el candidato base; necesita un clasificador entrenado.
5. **RETFound y VisionFM quedan bloqueados** hasta tener autorización escrita. RET-CLIP se descarta.
6. **Un adaptador por modelo**, con un contrato común y su propio preprocesamiento. Un orquestador
   elige el modelo según la configuración y un registro versionado, no según el código.
7. **Los modelos reales correrán en un servicio local aparte**, sin red, para no cargar PyTorch en
   la API. El contrato, el registro, el orquestador y un adaptador simulado viven en la API.
8. **La política de datos del gateway se aplica igual** antes de cada ejecución, que queda registrada.

## Tipos de salida
No son intercambiables y nunca se convierten uno en otro.

| Tipo | Significado | Regla |
|---|---|---|
| Características | Vector de la imagen | Sin puntuación; no se comparan entre modelos |
| Similitud | Parecido entre imagen y texto | Nunca se muestra como probabilidad |
| Clasificación | Clase de un clasificador | Solo si se entrenó para esa tarea; indica si está calibrada |

Cada resultado lleva un nivel: investigación, experimental, validado técnicamente o validado
clínicamente. Todo modelo empieza en investigación. La conclusión del médico es un registro aparte:
ningún modelo puede asignarla.

El análisis de imágenes sigue sin emitir diagnósticos. Una clasificación es un hallazgo experimental
que alimenta los diagnósticos diferenciales. La similitud entre imágenes sigue fuera del MVP.

## Factibilidad

### Licencias, consultadas el 2026-12-29

| Modelo | Código | Pesos | Modalidades del MVP | Uso comercial |
|---|---|---|---|---|
| [FLAIR](https://github.com/jusiro/FLAIR) | Apache 2.0 | Apache 2.0 | Fondo de ojo | Posible, con revisión legal |
| [DINOv2](https://huggingface.co/facebook/dinov2-base) (general) | Sin revisar | Apache 2.0 | Ninguna sin ajuste | Posible, con revisión legal |
| [RETFound](https://github.com/rmaphoh/RETFound) | CC BY-NC 4.0 | Acceso con formulario | Fondo de ojo y OCT | No |
| [VisionFM](https://github.com/ABILab-CUHK/VisionFM) | CC BY-NC 4.0 | No declarada aparte | Fondo de ojo y OCT | No |
| [RET-CLIP](https://github.com/sStonemason/RET-CLIP) | CC BY-NC 4.0 | CC BY-NC 4.0 | Fondo de ojo, texto en chino | No |

### Medición
Python 3.12.16 y PyTorch 2.16.0 para CPU, 4 hilos de un Ryzen 5 5625U, contenedor sin red, con la
indexación de libros en marcha. Se usaron las **arquitecturas con pesos al azar**, sin descargar
ningún modelo: mide compatibilidad, tiempo y memoria, no la calidad de los resultados.

| Arquitectura | Parámetros | Mediana de 5 | RAM máxima |
|---|---|---|---|
| ResNet-50 + BERT, 512 px, 8 textos (FLAIR) | 133 M | 1,21 s | 1,03 GB |
| ViT-B/16, 224 px (VisionFM) | 86 M | 0,45 s | 0,76 GB |
| ViT-L/16, 224 px (RETFound MAE) | 303 M | 1,76 s | 1,61 GB |
| ViT-B/14, 224 px (DINOv2 base) | 86 M | 0,86 s | 0,76 GB |
| ViT-L/14, 224 px (DINOv2 large) | 303 M | 2,16 s | 1,62 GB |

PyTorch y sus dependencias ocupan 1,3 GB. Los pesos de FLAIR pesan 533 MB, en `safetensors`.

### Resultado

| Criterio | FLAIR |
|---|---|
| Funciona con Python 3.12 y sin GPU | Sí, su arquitectura; faltan sus pesos |
| Entra en memoria | Sí |
| Menos de 10 s por imagen | Sí |
| Permite uso comercial | Según su licencia, sí; falta la revisión legal |
| Trabaja sin conexión | Sí, con un adaptador propio y todos los archivos en local |

El código de FLAIR descarga otros modelos al iniciarse. El adaptador debe evitarlo, incluido el
vocabulario del texto.

### Adaptadores (2026-12-30)
`services/vision/` carga FLAIR, RETFound (fondo de ojo y OCT) y VisionFM (fondo de ojo y OCT). Se
probó con **pesos al azar en el formato de cada modelo**; después, FLAIR con los reales:

- Los 520 tensores de FLAIR coinciden en nombre y forma con la cabecera del archivo publicado.
  En RETFound y VisionFM el formato se dedujo del código de sus autores: falta confirmarlo.
- Rechaza pesos con otro SHA-256 o que no encajen por completo, y no ejecuta código de los `.pth`.
- El contenedor no tiene salida a internet. Guarda un solo modelo en memoria y lo libera tras 2
  minutos sin uso.
- RETFound tardó de 18 a 24 s por imagen de API a servicio, con la indexación en marcha, casi todo
  en cargar los pesos. No se volvió a medir desde que el modelo queda en memoria.
- RETFound no publica la normalización final de su vector, que se aprende al ajustar. Su vector
  sirve como base para un clasificador, no como hallazgo.

### FLAIR con sus pesos reales (2026-12-30)
- Da **exactamente los mismos números que el código original** en tres imágenes sin contenido clínico
  y cuatro textos.
- Con la indexación en marcha: 12,4 s la primera imagen, con la carga, y de 1,0 a 1,3 s las
  siguientes; 0,9 GB. **La primera supera el límite de 10 s.**
- En tres dibujos sintéticos de un fondo de ojo, el texto con más parecido fue siempre "a cat", y las
  lesiones dibujadas no subieron como se esperaría. Son dibujos esquemáticos: **no mide su calidad**.
  Sí muestra que **no rechaza textos ni imágenes ajenos a lo que aprendió**, y que un coseno suelto
  no significa nada. Antes de mostrarlo hacen falta un control de calidad de la imagen, textos
  cerrados y versionados, y una evaluación con imágenes adecuadas (D-02).

**RETFound y VisionFM siguen bloqueados**: tener el adaptador no cambia su licencia.

## Evidencia publicada
- [FOCUS](https://arxiv.org/pdf/2609.33158) evalúa los cuatro modelos de retina. Ninguna familia
  gana siempre, y el glaucoma es la tarea más floja.
- En ese estudio, cambiar solo la redacción llevó el AUROC de FLAIR de 0,720 a 0,822: los textos
  deben quedar versionados.
- Ningún resultado se comprobó en este proyecto.

## Límites y riesgos
- **Sin imágenes no se puede medir la calidad.** Los conjuntos públicos vienen de pacientes reales:
  exigen resolver D-02 y modificar ADR-0002.
- FLAIR se entrenó con conjuntos públicos, algunos no comerciales, y su codificador de texto deriva
  de Bio_ClinicalBERT, entrenado con notas clínicas de MIMIC-III. Es parte de la revisión legal.
- Sus datos incluyen Messidor-2, IDRiD, APTOS y PAPILA: evaluarlo con ellos puede inflar el resultado.
- La bibliografía `personal_use` necesita una licencia que cubra el uso comercial, o quedar fuera
  del producto.

## Alternativas
- Negociar una licencia comercial de RETFound o VisionFM: sumaría OCT con un modelo de retina.
- Usar solo el modelo multimodal del ADR-0007: evita otro servicio, pero es mucho más lento y tampoco
  está evaluado con imágenes.
- Integrar los tres modelos desde el inicio: descartado por licencia y complejidad.

## Para aceptarlo
Revisión legal de FLAIR y decisión sobre D-02.
