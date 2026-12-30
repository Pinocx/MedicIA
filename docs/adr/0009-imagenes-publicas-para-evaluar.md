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
2. **Solo para evaluar modelos.** No se usan para entrenar, ni como casos, ni en la búsqueda de casos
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

## Alternativas
- Solo imágenes sintéticas: sin riesgo de privacidad, pero no mide la calidad.
- Messidor-2 y APTOS: no permiten uso comercial. PAPILA: no declara licencia.
- Un conjunto de retinopatía diabética que FLAIR no haya visto: sigue pendiente.
