# Arquitectura del sistema

> Diseño del MVP. Lo que ya existe está marcado; el resto está pendiente.

## Componentes

| Componente | Función | Estado |
|---|---|---|
| API FastAPI | Punto de entrada único | Solo endpoints de salud |
| PostgreSQL + pgvector | Documentos, casos, fragmentos, vectores y revisiones | Documentos, páginas, casos e imágenes de casos |
| MinIO | PDF, OCR e imágenes | Buckets para originales y normalizados |
| Ingesta de bibliografía | Inventario, registro, OCR, texto e indexación | Hasta vectores |
| Ingesta de casos | Validar y cargar casos anteriores e imágenes | Casos sin imágenes |
| Búsqueda | Casos similares y bibliografía | Existe, sin imágenes |
| Gateway de IA | Proveedores, política de datos y registro | Existe, solo con Ollama local |
| Asistente | Reunir el contexto y generar diferenciales | Pendiente |
| Interfaz | Carga del caso y revisión médica | Pendiente |

Es una sola aplicación modular. No se separan servicios sin un ADR.

## Flujo de una consulta
1. El médico introduce los datos y las imágenes.
2. Se comprueban formato, calidad y datos personales.
3. El gateway obtiene hallazgos descriptivos de las imágenes, si la política lo permite.
4. Se buscan casos similares y bibliografía.
5. El asistente reúne solo el contexto necesario.
6. El gateway genera los diagnósticos diferenciales.
7. Se comprueban las citas y los casos mencionados.
8. El médico revisa y decide.

## Reglas
- La interfaz nunca llama directamente a un proveedor de IA.
- Toda llamada a un modelo pasa por el gateway.
- Las imágenes y los PDF se guardan en MinIO; la base guarda su referencia y SHA-256.
- Casos y bibliografía son colecciones separadas.
- Los servicios locales solo escuchan en `127.0.0.1`.
