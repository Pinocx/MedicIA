-- Busqueda por palabras en los fragmentos (MIA-07). La fuente puede estar en
-- espanol o en ingles, asi que se guardan las raices de ambos idiomas.
ALTER TABLE ingest.chunks ADD COLUMN tsv tsvector NOT NULL
    GENERATED ALWAYS AS (to_tsvector('spanish'::regconfig, text)
                         || to_tsvector('english'::regconfig, text)) STORED;
CREATE INDEX idx_chunks_tsv ON ingest.chunks USING gin (tsv);
