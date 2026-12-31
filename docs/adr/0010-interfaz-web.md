# ADR-0010: Interfaz web servida por FastAPI, sin framework

- Estado: Propuesto
- Fecha: 2026-12-30
- Propone resolver: D-06

## Contexto
Todo se usa por la API, y un oftalmólogo no puede revisar así el trabajo. D-06 pide la opción más
simple compatible con FastAPI.

## Decisión
1. HTML, CSS y JavaScript sin framework ni compilación, servidos por la misma API en `/ui`.
2. Sin dependencias nuevas y sin recursos de internet; una política de contenido (CSP) lo impone.
3. Todo texto se inserta como texto, nunca como HTML.
4. El caso no se guarda en el navegador. En la base, solo si la IA hizo una propuesta (cambio del 2026-12-30, abajo).
5. **No ofrece por defecto los diagnósticos diferenciales** (cambio del 2026-12-30, abajo) mientras ningún modelo sea apto (ADR-0007). Lo dice en
   pantalla, igual que el estado de los signos de alarma.
6. Si cambian los datos, los resultados anteriores se retiran: nunca se ven junto a otro caso.

## Alternativas

| Opción | A favor | En contra |
|---|---|---|
| **HTML y JavaScript propios** | Costo cero, nada que compilar ni actualizar | Incómodo si crece mucho |
| Plantillas Jinja2 con HTMX | Poca lógica en el navegador | Dos dependencias más y respuestas HTML además de la API |
| React o Angular | Mejor para una aplicación grande | Compilación, Node y muchas dependencias para una sola pantalla |
| Streamlit | Muy rápido para prototipos | Otro servicio y poco control sobre lo que se muestra |

## Consecuencias
- No hay usuarios ni contraseñas: solo escucha en este equipo (`127.0.0.1`). Abrirla a la red exige
  autenticación y otro ADR. La revisión en línea es una aplicación aparte (ADR-0011).
- Conviene revisar la decisión cuando se agreguen imágenes o la revisión médica (MIA-14 y MIA-18).

## Diagnósticos por IA y revisión del médico (2026-12-30)
`DIFFERENTIALS_DRAFT=true` los muestra **solo para pruebas con casos inventados**. Por defecto están apagados y la
pantalla sigue diciendo por qué. Encenderlo no hace confiable al modelo.
- Primero se muestra lo que va en contra. Cada explicación se presenta como dicha por la IA, junto al dato real.
- Ninguna decisión viene elegida: hay que aceptar, corregir o rechazar cada hipótesis antes de guardar.
- Si cambia un dato del caso, la propuesta desaparece, también si estaba en camino.
- Una revisión guardada no se borra; para corregirla se guarda otra (`ai.reviews`).
- El caso, siempre inventado, se guarda junto a la propuesta (`clinical.consultations`): sin él no se puede juzgar
  después ni la propuesta ni la decisión. La pantalla lo avisa. Buscar casos o bibliografía no guarda nada, y tampoco
  una consulta que falla o que se detiene por falta de examen.
- «Casos guardados» muestra cada caso con su propuesta y todas sus revisiones, y permite revisarla después con
  los mismos argumentos y citas. Va en una sección aparte, que avisa que no corresponde al caso del formulario.
- Los datos numerados se guardan como los vio el modelo: recalcularlos podría atribuir un argumento al dato equivocado.
- Cada revisión exige un rol (oftalmólogo, residente o pruebas) y un número, y se ven en el historial: una prueba posterior
  no debe parecer la opinión del médico. Es una lista cerrada, sin nombres, porque el detector de datos personales no
  reconoce un nombre suelto. **Lo declara quien revisa y no prueba su identidad**: eso exige usuarios y otro ADR.
  **Decisión automática del 2026-12-30**: el usuario no respondió en 2 minutos y se siguió la opción recomendada.

## Hoja clínica en PDF (2026-12-30)
«Cargar una hoja en PDF» completa el formulario (`POST /cases/sheet`, `app/cases/sheet.py`). Pedido del usuario.
- **Solo casos inventados.** El PDF se lee en este equipo y en memoria: no se guarda. Si tiene posibles datos personales
  se rechaza entero, pero el detector no reconoce un nombre suelto. Después de cargar hay que volver a confirmar que el
  caso es inventado.
- Reglas fijas, sin IA: reconoce rótulos y no adivina. Lo que no reconoce, o no dice de qué ojo es, se muestra aparte.
- El diagnóstico y el plan no se cargan, para no influir en la consulta. No detecta un diagnóstico escrito en otro campo.
- La edad pasa a un rango de diez años.
- No lee escaneos, fotos ni campos rellenables, y en una tabla no separa los textos por ojo. Hasta 5 páginas y 5 MB.

## Imagen del fondo de ojo (2026-12-30)
Cada ojo tiene su botón «Agregar imagen» (`POST /cases/image`), así el ojo queda siempre indicado.
- **Solo admite los dibujos de `data/synthetic/casos/imagenes/SHA256SUMS`.** El SHA-256 se comprueba antes de abrir el
  archivo: una foto ajena, que podría ser de un paciente, ni se decodifica. Después pasa los controles de los casos y
  el de calidad (RF-07), que no detecta fotos borrosas.
- Rechaza un dibujo cargado en el otro ojo, según el nombre de la lista. Con otra imagen no podría saberlo.
- **No interviene en los resultados**: ningún modelo de imagen está validado para mostrarse (ADR-0008, ADR-0009). La
  pantalla lo dice.
- Si se pide una propuesta a la IA, la imagen se guarda con el caso (`clinical.consultation_images`) y se ve en «Casos
  guardados», para que quien revise vea lo mismo. La IA no la recibe, y la propuesta lo avisa. Se guarda en MinIO antes
  de llamar al modelo: si después no hay propuesta, queda el dibujo sin un caso que lo cite.
  **Decisión automática del 2026-12-30**: el usuario no respondió en 2 minutos y se siguió la opción recomendada.
- Al cambiar de caso, la imagen se retira.
- La CSP admite `blob:` solo en imágenes, para mostrar el archivo elegido sin guardarlo en el servidor.

## Página original de cada cita (2026-12-30)
Cada fragmento tiene un botón que muestra la página citada, dibujada desde el PDF guardado en MinIO local.

- Solo se pueden pedir las páginas del fragmento citado, y solo de documentos revisados (`clean`): no es un lector
  de libros.
- El PDF se comprueba con su SHA-256. El contenedor guarda hasta 4 PDF en su carpeta temporal para no copiarlos cada vez.
- La imagen se envía con `no-store`, para que no quede en el navegador, y nada sale del equipo.
