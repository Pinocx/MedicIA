FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng ghostscript \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Imagen para el servicio 'test' de Compose.
FROM runtime AS test
COPY requirements-dev.txt pytest.ini ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests ./tests
CMD ["python", "-m", "pytest", "-q"]

# Revision en linea (ADR-0011): solo su codigo, sin el de la base, los archivos ni la bibliografia.
FROM python:3.12-slim AS revision
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN pip install --no-cache-dir "fastapi>=0.115,<1.0" "uvicorn>=0.30,<1.0"
COPY app/__init__.py ./app/__init__.py
COPY app/privacy ./app/privacy
COPY app/revision ./app/revision
RUN useradd --system revision && mkdir /datos && chown revision /datos
USER revision
EXPOSE 8090
CMD ["uvicorn", "--factory", "app.revision.main:crear_app", "--host", "0.0.0.0", "--port", "8090"]
