# Medic IA

Apoyo al diagnostico oftalmologico (RAG). **Solo datos sinteticos.**

## Arranque

    cp .env.example .env        # PowerShell: Copy-Item .env.example .env
    docker compose up -d --build

## Verificacion

    curl.exe http://localhost:8000/health/live
    curl.exe http://localhost:8000/health/ready

Documentacion interactiva: http://localhost:8000/docs
Consola MinIO: http://localhost:9001

## Tests (opcional, fuera de Docker)

    cd services/api
    pip install -r requirements-dev.txt
    pytest

## Parar / reiniciar desde cero

    docker compose down        # conserva datos
    docker compose down -v     # borra volumenes (BD y buckets)