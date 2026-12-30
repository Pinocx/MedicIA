# ADR-0009: Imágenes públicas de pacientes, solo para evaluar modelos

- Estado: Aceptado. El responsable del proyecto delegó la decisión en la opción recomendada
- Fecha: 2026-12-30
- Modifica: ADR-0002. Resuelve: D-02, solo para evaluar modelos

## Contexto
FLAIR funciona, pero con dibujos sintéticos no se puede saber si acierta. Las imágenes que permiten
medirlo proceden de pacientes, y ADR-0002 solo admite datos clínicos sintéticos.

## Decisión
1. Se admiten **conjuntos públicos de imágenes de ojo, publicados por sus autores sin datos que
   identifiquen a los pacientes**, con una licencia que permita este uso.
2. **Solo para evaluar modelos.** No se usan para entrenar (salvo el clasificador de prueba, abajo), ni como casos, ni en la búsqueda de casos
   similares, ni en demostraciones.
3. Cada conjunto se aprueba por separado y se añade a la tabla. Hoy están IDRiD y HYGD.
4. Las historias clínicas, los casos y las imágenes propias **siguen siendo solo sintéticos**. No
   cambian `CLINICAL_DATA_MODE`, las restricciones de la base ni la política del gateway.

| Conjunto | Contenido | Licencia | Fuente | Archivo |
|---|---|---|---|---|
| IDRiD | Fondo de ojo; 103 imágenes de prueba con grado de retinopatía diabética | CC BY 4.0 | [IEEE DataPort](https://ieee-dataport.org/open-access/indian-diabetic-retinopathy-image-dataset-idrid), con cuenta gratuita | `B. Disease Grading.zip`, 202,57 MB |
| HYGD 1.1.0 | Fondo de ojo; 747 imágenes de 288 pacientes, con o sin neuropatía óptica glaucomatosa | ODC-By 1.0 | [PhysioNet](https://physionet.org/content/hillel-yaffe-glaucoma-dataset/1.1.0/), sin cuenta | `hygd-1.1.0.zip`, 118,5 MB |

## Revisión de privacidad

| Riesgo | Control |
|---|---|
| Reidentificar a un paciente por su retina | No se cruza con otros datos ni se buscan coincidencias |
| Datos personales en metadatos o nombres | Los metadatos no se leen ni se guardan; el informe solo lleva resultados agregados |
| Salida del equipo | El servicio `vision` no tiene internet; ninguna imagen va a proveedores externos |
| Publicación accidental | `data/eval_images/` está en `.gitignore` |
| Mezcla con los casos | La herramienta no escribe en la base de datos ni guarda vectores |
| Conservación | El archivo se lee sin descomprimir y se borra cuando deja de hacer falta |

Es una revisión técnica, no legal. No se verificó de forma independiente cómo obtuvieron los autores
el consentimiento ni la anonimización.

## Evaluación de FLAIR, fijada antes de ver resultados
- Las 103 imágenes de prueba, y los nombres de clase que publican los autores de FLAIR. No se ajustan
  textos ni umbrales con estas imágenes.
- Medida principal: AUROC para detectar retinopatía diabética de grado 2 o más, con intervalo del
  95 %. Secundaria: cualquier grado.
- **Descarta** a FLAIR para esta tarea si el límite inferior del intervalo no supera 0,70.
- **Superarlo no lo valida.** FLAIR incluyó IDRiD en su entrenamiento, así que el resultado puede ser
  mejor que el real. Harán falta imágenes que no haya visto y la revisión de un oftalmólogo.

El 0,70 es un criterio propio para descartar pronto, no un umbral clínico.

## Resultado de FLAIR (2026-12-30)
103 imágenes, 1,3 s por imagen con la indexación en marcha.

| Medida | Con / sin | AUROC | Intervalo del 95 % |
|---|---|---|---|
| Grado 2 o más (principal) | 64 / 39 | 0,934 | 0,889 a 0,973 |
| Cualquier grado | 69 / 34 | 0,920 | 0,864 a 0,964 |

**No se descarta.** Límites:
- Es un resultado optimista: FLAIR incluyó IDRiD en su entrenamiento, y no se comprobó si vio estas
  mismas 103 imágenes.
- Son pocas imágenes, y casi dos tercios tienen la enfermedad: no representa una consulta habitual.
- El AUROC mide si ordena bien, no si acierta en un paciente. No hay un umbral elegido ni medida de
  cuántos enfermos dejaría pasar.
- Solo cubre retinopatía diabética. No dice nada de glaucoma, otras enfermedades, OCT ni fotos de
  mala calidad. Sigue en nivel de investigación.

Archivo medido: SHA-256 `8a9f4752b35d74cc35ff48b21ad44f295a6f800110ec218fc2d1c264803e4d8c`.
Datos: P. Porwal y otros, *Indian Diabetic Retinopathy Image Dataset (IDRiD)*, IEEE DataPort, 2018,
doi 10.21227/H25W98, CC BY 4.0.

## Evaluación de FLAIR en glaucoma, fijada antes de ver resultados
HYGD no figura entre los conjuntos con los que se entrenó FLAIR. El responsable autorizó sumarlo y
descargarlo el 2026-12-30.
- Las 747 imágenes, sin excluir ninguna por calidad.
- Textos: `no glaucoma` y `glaucoma`, los nombres de clase que publican los autores de FLAIR. No se
  prueban otros.
- **Se mide por paciente:** la puntuación es la media de sus imágenes, porque varias fotos de una misma
  persona no son datos independientes. Son 186 pacientes con glaucoma y 102 sin él; ninguno tiene ambas
  etiquetas.
- Medida única: AUROC por paciente con intervalo del 95 %. **Descarta** a FLAIR para glaucoma si el
  límite inferior no supera 0,70, igual que antes.
- Superarlo no lo valida: es un solo hospital y casi dos tercios tienen la enfermedad.

## Resultado de FLAIR en glaucoma (2026-12-30)
747 imágenes, menos de medio segundo por imagen.

| Medida | Con / sin | AUROC | Intervalo del 95 % |
|---|---|---|---|
| Glaucoma, por paciente | 186 / 102 | 0,756 | 0,702 a 0,813 |

**No se descarta, pero por muy poco:** el límite inferior supera el corte por 0,002, menos que la
precisión del propio método. Se interpreta como un resultado débil:
- Al comparar un paciente con glaucoma y otro sin él, ordena mal alrededor de uno de cada cuatro pares.
- **No es suficiente para mostrar al médico una señal de glaucoma.** Esa función sigue sin habilitarse.
- Es muy inferior al 0,934 de retinopatía diabética, pero no son comparables: cambian la enfermedad y
  los pacientes, y FLAIR sí se entrenó con IDRiD.
- Es un solo hospital, y no se estudió si influye la calidad de las fotos.
- Repetir la medición con otros textos hasta que mejore invalidaría el criterio. Cualquier ajuste
  necesita otras imágenes para comprobarlo.

Archivo medido: SHA-256 `a2b57611b4fb26e10c35c96de383be9ba28dc210f86090ae95c9ef00656bd8c8`; las 750
sumas publicadas por los autores coinciden.
Datos: O. Abramovich y otros, *Hillel Yaffe Glaucoma Dataset (HYGD)*, versión 1.1.0, PhysioNet, 2026,
doi 10.13026/m92s-0z95, ODC-By 1.0.

## Excepción: clasificador de prueba (2026-12-30)
VisionFM y RETFound entregan un vector, no un hallazgo. Para saber si ese vector contiene información útil hay que
entrenar un clasificador encima, y eso contradecía la decisión 2. El responsable no respondió en el plazo que él mismo
fijó y se siguió la opción recomendada, según su regla permanente. Se permite con estas condiciones:
- Es lineal, vive en memoria durante la medición y se pierde al terminar. No se guardan ni él ni los vectores.
- Cada paciente se puntúa con un clasificador que no vio ninguna de sus fotos.
- Nada de esto pasa al producto. Un clasificador para usar de verdad requiere otro ADR y otros datos.

## Evaluación de vectores en glaucoma, fijada antes de ver resultados
- HYGD completo: 747 imágenes, 288 pacientes. Los pacientes se reparten en 5 partes, con la misma proporción de
  enfermos; el reparto es siempre el mismo.
- Clasificador ridge con la regularización fijada de antemano. No se ajusta nada con los resultados.
- Medida: AUROC por paciente con intervalo del 95 %. **Descarta** al modelo si el límite inferior no supera 0,70.
- **FLAIR se mide igual**, con su vector y el mismo clasificador. Su 0,756 anterior no sirve para comparar: no
  aprendió de estas fotos. Solo se dice que un modelo es mejor si el intervalo de la diferencia no incluye el 0.
- El intervalo no refleja la variación por entrenar con otros pacientes: es algo más angosto que el real.
- Son fotos de un solo hospital: el clasificador puede aprender rasgos de sus cámaras y no de la enfermedad.
  Superar el corte no valida a ningún modelo.

## Resultado de los vectores en glaucoma (2026-12-30): no concluyente

| Qué recibe el clasificador | AUROC por paciente | Intervalo del 95 % |
|---|---|---|
| Vector de VisionFM | 0,984 | 0,972 a 0,994 |
| Vector de FLAIR | 0,990 | 0,980 a 0,997 |
| **Control:** la foto reducida a 8 x 8 colores | **0,945** | 0,914 a 0,973 |
| **Control:** solo el ancho de la foto, sin clasificador | **0,781** | 0,728 a 0,830 |

Según el criterio previo ningún modelo se descarta, y la diferencia entre ambos (-0,005; de -0,016 a 0,004) no
permite decir que uno sea mejor. **Pero el resultado no demuestra que reconozcan el glaucoma:**
- Los controles se agregaron **después** de ver un resultado demasiado bueno. En 8 x 8 píxeles no se distingue la
  excavación de la papila, y aun así casi alcanza a los modelos.
- El ancho de la foto no es un signo clínico: casi todas las de más de 1.910 píxeles son de pacientes con glaucoma.
  Las fotos de los dos grupos no se tomaron o no se recortaron igual.
- No se sabe cuánto del resultado es enfermedad y cuánto es ese atajo. **HYGD no sirve para entrenar ni para
  comparar clasificadores de glaucoma.**
- El 0,756 de FLAIR con textos no aprendió de estas fotos, pero pudo verse afectado por la misma diferencia, y es
  menor que el del ancho solo. Refuerza no habilitar una señal de glaucoma.

Desde ahora toda medición con clasificador lleva estos controles (`evaluate_vectors`).

## Evaluación de vectores en retinopatía diabética, fijada antes de ver resultados
- IDRiD, con el reparto de sus autores: el clasificador aprende con las 413 imágenes de ajuste y se mide solo en las
  103 de prueba. Rige la misma excepción: clasificador en memoria, que no se guarda.
- Medida: AUROC por imagen para grado 2 o más, con intervalo del 95 %. Mismo clasificador, sin ajustar nada.
- **Primero los controles** (miniatura de 8 x 8 y ancho). Si el límite inferior de alguno supera 0,70, el conjunto
  tiene un atajo y **no se miden los modelos**.
- Si no, se descarta al modelo cuyo límite inferior no supere 0,70. Además, para decir que aporta algo, el intervalo
  de su diferencia con la miniatura no debe incluir el 0.
- Límites conocidos: FLAIR se entrenó con IDRiD, y VisionFM pudo hacerlo; el resultado sería optimista. IDRiD no
  identifica a los pacientes, así que no se puede comprobar si alguno está en ambos grupos.

## Resultado de los vectores en retinopatía diabética (2026-12-30)
Los controles no superaron el corte, así que se midieron los modelos.

| Qué recibe el clasificador | AUROC, grado 2 o más | Intervalo del 95 % |
|---|---|---|
| Vector de FLAIR | 0,948 | 0,910 a 0,981 |
| Vector de VisionFM | 0,890 | 0,821 a 0,944 |
| Control: miniatura de 8 x 8 | 0,720 | 0,615 a 0,808 |
| Control: ancho de la foto | 0,500 | Todas miden lo mismo |

- **Ninguno se descarta, y los dos superan a la miniatura:** FLAIR por 0,228 (0,137 a 0,330) y VisionFM por 0,170
  (0,075 a 0,274). Sus vectores contienen información que no está en el color general de la foto.
- **FLAIR supera a VisionFM por 0,058** (0,015 a 0,109). No es una comparación limpia: FLAIR se entrenó con IDRiD,
  y no se sabe si VisionFM también.
- Son 103 fotos de un solo origen. El intervalo no incluye la variación por entrenar con otras imágenes.
- **Para fondo de ojo no hay motivo para cambiar FLAIR por VisionFM**, que además no permite uso comercial. Su posible
  aporte es OCT, que FLAIR no cubre y que todavía no se midió.

## Evaluación del control de calidad, fijada antes de ver resultados
`app/vision/quality.py` avisa si una foto es chica, oscura, clara, borrosa o no parece un fondo de ojo (RF-07). Sus
límites se fijaron **con dibujos sintéticos**; estas fotos solo lo evalúan y no se usarán para ajustarlos.
- Conjuntos: HYGD (747 fotos) e IDRiD (516), por separado.
- **Fotos originales rechazadas:** 5 % como máximo. Son fotos que sus autores consideraron utilizables.
- **Fotos arruinadas a propósito** (borrosas, oscuras, claras o sin color): debe detectar al menos el 90 % de cada tipo.
- Una regla que no cumpla en ambos conjuntos no se usa para bloquear.
- Informativo: rechazos según el puntaje de calidad de HYGD. Ese puntaje lo asignó una red neuronal de sus autores
  (FundusQ-Net), no un oftalmólogo.
- No mide si la foto alcanza para diagnosticar. En OCT no hay con qué evaluarlo todavía.

### Resultado (2026-12-30)

| Regla | Fotos originales rechazadas, HYGD / IDRiD | Arruinadas que detecta, HYGD / IDRiD | ¿Bloquea? |
|---|---|---|---|
| Oscura | 0,8 % / 0 % | 100 % / 100 % | Sí |
| Sin color | 0 % / 0 % | 100 % / 100 % | Sí |
| Chica | 0 % / 0 % | No se midió con fotos: es una comparación directa | Sí |
| Borrosa | 29,0 % / 14,7 % | 100 % / 100 % | **No**: rechaza demasiadas |
| Clara | 0 % / 0 % | 45,4 % / 89,0 % | **No**: deja pasar demasiadas |

- **Una foto borrosa todavía no se detiene.** Es la falla más frecuente en la práctica: queda pendiente.
- La nitidez no es ruido: marcó 31 de las 46 fotos con peor puntaje y 86 de las 434 con mejor. Pero el límite elegido
  con dibujos no sirve para fotos, y ajustarlo con estas incumpliría la decisión 2. Harían falta fotos propias
  autorizadas para eso, o el criterio de un oftalmólogo.
- Las fotos se arruinaron con filtros simples, más extremos que un defecto real.

## Evaluación de vectores en OCT, fijada antes de tener las imágenes
**Pendiente: el conjunto OCTDL está propuesto, no aprobado ni descargado.**
- OCTDL, versión 4: 2.064 imágenes de 821 pacientes, CC BY 4.0, [Mendeley Data](https://data.mendeley.com/datasets/sncdhf53xc/4).
  Sus autores declaran consentimiento escrito y aprobación de un comité de ética.
- Solo se usaría `OCTDL.zip` (399 MB, SHA-256 `637a72ff3319645aac30408d4d838189337ac0b8b0f9faabf7c8156d271f46f7`).
  El CSV de etiquetas no hace falta: trae sexo y año, y la enfermedad y el paciente ya están en el nombre del archivo.
- Medida: AUROC por paciente, cualquier enfermedad frente a normal, con intervalo del 95 %. Los pacientes se reparten
  en 5 partes; quien tenga un ojo sano y otro enfermo queda en una sola parte y cuenta una vez en cada grupo.
- Mismo clasificador, sin ajustar nada, en memoria y sin guardarlo.
- **Primero los controles:** miniatura, ancho y, nuevo, un clasificador con el ancho y el alto. Si el límite inferior de
  alguno supera 0,70, no se miden los modelos.
- Se descarta al modelo cuyo límite inferior no supere 0,70. Para decir que aporta algo, el intervalo de su diferencia
  con la miniatura no debe incluir el 0.
- Límites: un solo equipo de OCT, seis de cada diez imágenes son de degeneración macular y no se sabe si VisionFM ya vio
  este conjunto.

## Evaluación de FLAIR con un corte fijo, fijada antes de ver resultados (2026-12-30)
El AUROC dice si ordena bien, no cuántos enfermos dejaría pasar. Es lo que hace falta saber antes de pensar en mostrar
una señal de retinopatía diabética.
- IDRiD, grado 2 o más, con los mismos textos. **El corte se elige con las 413 imágenes de ajuste**: el más alto que
  señale al menos al 90 % de los enfermos. Se mide una sola vez en las 103 de prueba, que no intervienen en elegirlo.
- **Se descarta** si en prueba la sensibilidad es menor del 85 % o la especificidad menor del 82,5 %. Son cifras propias,
  del orden de las que se exigieron a sistemas autónomos de cribado; no son un umbral clínico acordado con un médico.
- Se informa cuántos ojos de cada grado quedan sin señalar. Importan sobre todo los grados 3 y 4.
- **Superarlo no autoriza a mostrarlo:** FLAIR se entrenó con IDRiD. Sería el motivo para buscar imágenes que no haya
  visto. El corte no se usa en el producto.

### Resultado (2026-12-30): se descarta con este corte

| Medida, en las 103 de prueba | Resultado | Intervalo del 95 % | Mínimo |
|---|---|---|---|
| Enfermos que señala (sensibilidad) | 53 de 64, el 82,8 % | 71,8 a 90,1 % | 85 % |
| Sanos o leves que no señala (especificidad) | 36 de 39, el 92,3 % | 79,7 a 97,3 % | 82,5 % |

- **Deja pasar 11 de 64 enfermos:** 9 de 32 en grado 2, 2 de 19 en grado 3 y ninguno de 13 en grado 4.
- Quedó a 2 aciertos del mínimo. No se prueba otro corte: elegirlo mirando la prueba invalidaría la medición.
- Con 64 enfermos el intervalo es amplio: no se puede afirmar que el valor real esté por debajo del 85 %, pero tampoco
  que lo supere. Y es un resultado optimista, porque FLAIR se entrenó con IDRiD.
- **Consecuencia:** Medic IA no muestra ninguna señal obtenida de la imagen, ni la usa en los diagnósticos.
- Lo que falta es otro tipo de pieza: un clasificador entrenado para la tarea, con imágenes autorizadas para eso. Requiere
  otro ADR y decisión del responsable.

## Alternativas
- Solo imágenes sintéticas: sin riesgo de privacidad, pero no mide la calidad.
- Messidor-2 y APTOS: no permiten uso comercial. PAPILA: no declara licencia.
- Un conjunto de retinopatía diabética que FLAIR no haya visto: sigue pendiente.
