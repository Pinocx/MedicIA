-- Vectores de los fragmentos (MIA-06, ADR-0005).
CREATE EXTENSION IF NOT EXISTS vector;

-- Un solo vector por fragmento: no conviven modelos distintos para el mismo texto.
-- Sin indice aproximado: con decenas de miles de filas la busqueda exacta basta.
CREATE TABLE ingest.chunk_embeddings (
    chunk_id      uuid PRIMARY KEY REFERENCES ingest.chunks (id) ON DELETE CASCADE,
    model         text NOT NULL,
    model_digest  text NOT NULL CHECK (model_digest ~ '^[0-9a-f]{64}$'),
    embedding     vector(1024) NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);
