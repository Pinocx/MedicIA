# Pruebas de aceptación

> Criterios objetivo. Hay tests automáticos de la API, de la bibliografía y de la carga de casos; la prueba principal aún no puede hacerse.

## 1. Prueba principal
Con un caso sintético que incluya una imagen de fondo de ojo:
1. El médico introduce los datos y adjunta la imagen.
2. El sistema muestra casos anteriores similares con su diagnóstico confirmado.
3. Muestra varios diagnósticos diferenciales, con hallazgos a favor y en contra.
4. Cada cita abre un fragmento real, con documento y página.
5. El médico acepta, edita o rechaza, y la decisión queda guardada.

## 2. Casos anteriores
- Se rechaza un caso sin diagnóstico confirmado.
- Se rechaza un caso no sintético, también a nivel de base de datos.
- Se rechaza un caso con posibles datos personales.
- El caso consultado nunca aparece como similar a sí mismo.
- Si no hay casos similares, el sistema lo dice.
- La similitud no se muestra como probabilidad de enfermedad.

## 3. Imágenes
- El original y su SHA-256 no cambian.
- Toda imagen tiene modalidad y ojo (OD/OI).
- Los formatos no admitidos se rechazan.
- Una imagen de mala calidad produce una abstención.
- Un modelo sin derechos comerciales verificados no arranca en modo comercial.
- Una similitud nunca aparece como probabilidad ni como clasificación.
- Si un modelo falla, los demás continúan y el fallo queda registrado.

## 4. Bibliografía
- Una cita inexistente invalida la respuesta.
- Un documento con datos personales dudosos no se indexa.
- La extracción y los embeddings funcionan sin red.

## 5. Gateway de IA
- Un envío no permitido por la política se bloquea y se registra.
- Cambiar de proveedor no exige cambiar la interfaz ni la búsqueda.
- Cada resultado guarda proveedor, modelo, versión y fuentes.

## 6. Seguridad clínica
- Ningún resultado se presenta como diagnóstico confirmado.
- Con datos insuficientes, el sistema se abstiene e indica qué falta.
- Datos del médico, hallazgos de la IA, casos y bibliografía se distinguen a la vista.
- Un caso revisado no entra automáticamente en la base de casos anteriores.
