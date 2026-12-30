# Datos sintéticos

Todo lo que hay aquí es **inventado** y se puede commitear. Sirve para probar el sistema
y para compartir ejemplos en chats sin exponer nada real.

- `casos/`: casos anteriores ficticios con diagnóstico confirmado (JSON). No los ha revisado un oftalmólogo.
- `casos/imagenes/`: dibujos hechos por `app.tools.draw_case_images`. No son fotos ni sirven para diagnosticar. El cargador solo admite los que figuran en `SHA256SUMS`: nunca agregar ahí una imagen de una persona.
- `manifest.json`: lista los archivos. En cada caso, `tipo` es `tipico`, `normal` o `dudoso`; `condicion` es la confirmada; y `confunde_con`, en los dudosos, la condición a la que se parecen. Son etiquetas de prueba: no se cargan en la base.
- `bibliografia/`: texto de referencia ficticio y simplificado (no es contenido clínico válido).
- `pii_negative_tests/`: textos con datos personales FALSOS para probar el detector (`services/api/app/privacy/pii.py`).

## Dónde va lo real
- Bibliografía real: `data/incoming_originals/` (ignorada por Git, procesamiento local).
- Historias clínicas e imágenes de pacientes: no se admiten (ADR-0002).
