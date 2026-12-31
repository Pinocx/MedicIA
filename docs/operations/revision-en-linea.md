# Revisión por un oftalmólogo

Aplicación aparte, solo en este equipo ([ADR-0011](../adr/0011-revision-en-linea.md)). No está publicada.

1. Crear el contenido:

```powershell
python services/api/app/tools/review_sheet.py reports/revision/contenido.json --casos data/eval/evaluacion-sistema-3.json --respuestas reports/evaluacion-sistema-3.json
```

2. Encenderla y abrir <http://localhost:8090>:

```powershell
docker compose --profile revision up -d --build revision
```

3. Crear una clave. Se muestra una sola vez:

```powershell
docker compose exec revision python -m app.revision.claves crear oftalmologo 1
```

Los roles son `oftalmologo`, `residente` y `pruebas`; para probar, usar `pruebas`. Para anular una clave, `revocar` en lugar de `crear`.

4. Guardar las respuestas en un archivo. Hacerlo al terminar cada revisión, porque la copia de seguridad no las incluye:

```powershell
docker compose exec -T revision python -m app.revision.exportar > reports/revision/respuestas.json
```

5. Apagarla:

```powershell
docker compose stop revision
```

Si se vuelve a crear el contenido con cambios, hay que reiniciar el servicio, y las respuestas anteriores no se mezclan con las
nuevas: exportarlas antes. No borrar el volumen `revisiondata`.
