# Copia de seguridad local

Copia la base (textos, fragmentos, vectores, casos) y los archivos de MinIO a `backups/`. No sube nada a
internet ni borra copias anteriores. La carpeta está fuera de Git porque incluye los libros.

## Hacer una copia
Con los servicios en marcha:
```powershell
docker compose --profile backup run --rm backup
```
La base se guarda en un archivo nuevo cada vez (`backups/db/`, unos 90 MB). Los archivos (`backups/files/`,
unos 1,2 GB) solo se copian si son nuevos.

## Comprobar que sirve
```powershell
docker compose --profile backup run --rm --build backup-check
```
Restaura la última copia en una base temporal, compara las filas de cada tabla con la base en uso, verifica el
SHA-256 de los originales y borra la base temporal. Falla si se cargaron datos después de la copia: en ese caso,
hacer otra y repetir.

## Qué no protege
- **Una falla del disco.** Hay que llevar `backups/` a un disco externo. No subirla a la nube sin revisar antes
  los derechos de los libros.
- **`.env`**, que tiene las contraseñas, y los modelos (`data/models/`, Ollama). `.env` se guarda aparte, en un
  lugar seguro; los modelos se pueden volver a descargar.
- La copia **no está cifrada**. Hoy solo contiene bibliografía y casos inventados.

## Restaurar
Solo en una instalación **nueva y vacía**, con el mismo `.env`. Si hay datos, no seguir: `pg_restore` falla al
encontrar tablas existentes, y nunca hay que borrar volúmenes sin tener otra copia comprobada.

1. Copiar `backups/` en la carpeta del proyecto y arrancar solo el almacenamiento:
   ```powershell
   docker compose up -d postgres minio minio-init
   ```
2. Restaurar la base, con el nombre real del archivo:
   ```powershell
   docker compose cp backups/db/ARCHIVO.dump postgres:/tmp/copia.dump
   ```
   ```powershell
   docker compose exec postgres sh -c 'pg_restore --exit-on-error --no-owner -U $POSTGRES_USER -d $POSTGRES_DB /tmp/copia.dump'
   ```
3. Devolver los archivos:
   ```powershell
   docker compose --profile backup run --rm --no-deps backup 'mc alias set local http://minio:9000 $MINIO_ROOT_USER $MINIO_ROOT_PASSWORD; mc mirror /backups/files/originals local/$MINIO_BUCKET_ORIGINALS; mc mirror /backups/files/normalized local/$MINIO_BUCKET_NORMALIZED'
   ```
4. Arrancar el resto con `docker compose up -d --build` y ejecutar la comprobación.

Los pasos 1 a 3 y la comprobación se probaron el 2026-12-30 en una instalación vacía: 13 tablas, 45.906 filas y
89 archivos iguales.
