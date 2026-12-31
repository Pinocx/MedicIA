# Revisión por un oftalmólogo

Aplicación aparte, solo en este equipo ([ADR-0011](../adr/0011-revision-en-linea.md)). No está publicada.

1. Crear el contenido:

```powershell
python services/api/app/tools/review_sheet.py reports/revision/contenido.json --casos data/eval/evaluacion-sistema-3.json --respuestas reports/evaluacion-sistema-3.json
```

2. Encenderla y abrir <http://localhost:8090>:

```powershell
docker compose --profile revision up -d --build revision puente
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

## Hojas clínicas que carga el médico
Arriba de todo puede cargar en PDF la hoja de un caso **inventado**; hay una de ejemplo para descargar. El servicio `puente` la pasa
a la IA de este equipo, así que Ollama debe estar abierto. Tarda varios minutos (7 en la primera prueba) y atiende de a una; el médico puede cerrar la página y
volver. Para ver si está trabajando: `docker compose logs --tail 20 puente`.

Decirle antes, con estas palabras: «no cargue la hoja de un paciente real, aunque le quite el nombre».

## Abrirla al oftalmólogo por internet
Preparado, **sin usar todavía**. Se elige el túnel temporal de Cloudflare, gratis y sin cuenta: la PC tiene que quedar encendida.

1. Una sola vez, descargar el programa del túnel (imagen oficial `cloudflared` 2026.12.2, 30 MB). Usarlo implica aceptar las
   [condiciones de Cloudflare](https://www.cloudflare.com/website-terms/):

```powershell
docker pull cloudflare/cloudflared@sha256:1984c699f48667554b8249e4f4953bf3d217ec20a9f6974a3770fb79712087e4
```

2. Crear la clave del oftalmólogo (paso 3 de arriba).
3. Abrir el túnel con su correo. Cloudflare lo recibe para enviarle un código de entrada:

```powershell
.\infrastructure\publicar-revision.ps1 -Correo medico@ejemplo.com
```

4. Enviarle la dirección que aparece y, **por otro medio**, la clave. Entra con el código del correo y después con la clave.
5. Al terminar, Ctrl+C: cierra el túnel y copia las respuestas en `reports/revision/respuestas.json`. También las copia cada 10
   minutos. Si la ventana se cerró de otra forma, el túnel **sigue abierto**: cerrarlo con `-Cerrar` en lugar de `-Correo`.

Mientras esté abierto: PC enchufada, tapa abierta y Docker en marcha. El comando evita la suspensión por inactividad, no la de la
tapa ni la del botón. Si se corta, lo respondido no se pierde, pero la dirección nueva es otra y hay que volver a enviarla.

## Apagarla

```powershell
docker compose stop revision puente
```

Si se vuelve a crear el contenido con cambios, hay que reiniciar el servicio, y las respuestas anteriores no se mezclan con las
nuevas: exportarlas antes. No borrar el volumen `revisiondata`.
