# Datos sinteticos

Todo lo que hay aqui es **inventado** y se puede commitear. Sirve para probar
el pipeline (Etapa 01) y para compartir ejemplos en chats sin exponer nada real.

- `casos/`: historias clinicas ficticias (JSON).
- `bibliografia/`: texto de referencia ficticio y simplificado (no es contenido clinico valido).
- `pii_negative_tests/`: textos con datos personales FALSOS reservados para pruebas futuras del detector de PII. Ese detector todavía no está implementado.

## Donde va lo real
- Bibliografia real: `data/incoming_originals/bibliography/` (ignorada por git, procesamiento local).
- Historias clinicas reales: no se admiten por ahora.
