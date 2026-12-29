# Datos sintéticos

Todo lo que hay aquí es **inventado** y se puede commitear. Sirve para probar el sistema
y para compartir ejemplos en chats sin exponer nada real.

- `casos/`: casos anteriores ficticios con diagnóstico confirmado (JSON).
- `bibliografia/`: texto de referencia ficticio y simplificado (no es contenido clínico válido).
- `pii_negative_tests/`: textos con datos personales FALSOS para el futuro detector de datos personales, aún no implementado.

## Dónde va lo real
- Bibliografía real: `data/incoming_originals/` (ignorada por Git, procesamiento local).
- Historias clínicas e imágenes de pacientes: no se admiten (ADR-0002).
