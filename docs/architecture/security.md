# Seguridad y privacidad

> El MVP es local y de un solo usuario. No tiene autenticación: no debe exponerse a una red ni usarse con datos de pacientes.

## Vigente
- Casos clínicos solo sintéticos, con restricción en configuración y base de datos.
- Imágenes públicas solo para evaluar modelos, fuera de la base y de Git (ADR-0009).
- Bibliografía real solo en local, fuera de Git.
- Rechazo de casos con posibles datos personales al cargarlos, mediante reglas; no detecta nombres sueltos.
- Detección por reglas de datos de pacientes en el texto de la bibliografía; la base impide indexar lo dudoso o sin revisar.
- Política de datos del gateway antes de cada envío a un modelo; lo no permitido se bloquea y se registra.
- Servicios accesibles únicamente desde `127.0.0.1`.
- Secretos solo en `.env`, que nunca se sube al repositorio, tampoco dentro de un ZIP.

## Pendiente en el MVP
- Decidir sobre las páginas marcadas, en `/ui/revision` (la herramienta existe; la decisión es de una persona).
- Detección de datos personales en imágenes. Ya se rechazan los metadatos y el texto visible, pero el OCR puede no ver letra pequeña o borrosa: no basta para admitir imágenes reales.
- Validación de tipo y tamaño de los archivos.
- Registros sin contenido clínico innecesario.
- Protección frente a instrucciones ocultas en documentos o casos.
- Pesos de modelos: origen oficial, SHA-256 comprobado y formato `safetensors`; un `.pth` puede ejecutar código al abrirse.

## Antes de usar casos reales anonimizados
- ADR nuevo que modifique ADR-0002.
- Procedimiento de anonimización y evaluación del riesgo de reidentificación.
- Base legal y autorización para usar los datos.
- Autenticación, permisos, auditoría, cifrado, copias de seguridad y borrado.
- Revisión de la normativa aplicable; en Perú, como punto de partida, la Ley 29733 y su reglamento.
