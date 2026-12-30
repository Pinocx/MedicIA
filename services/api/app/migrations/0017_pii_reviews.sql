-- Decision de una persona sobre cada pagina marcada por posibles datos de un paciente.
-- Cambiar de opinion agrega otra fila; vale la ultima.
CREATE TABLE ingest.pii_reviews (
    orden        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id  uuid NOT NULL REFERENCES ingest.documents (id) ON DELETE CASCADE,
    page_number  integer NOT NULL,
    text_sha256  text NOT NULL CHECK (text_sha256 ~ '^[0-9a-f]{64}$'),
    kinds        text[] NOT NULL,  -- lo que se vio marcado al decidir
    decision     text NOT NULL CHECK (decision IN ('no_es_paciente', 'excluir')),
    created_at   timestamptz NOT NULL DEFAULT now()
);

-- Solo valen mientras el texto de la pagina sea el mismo que se reviso.
CREATE VIEW ingest.page_decisions AS
    SELECT DISTINCT ON (r.document_id, r.page_number) r.document_id, r.page_number, r.decision, r.kinds
    FROM ingest.pii_reviews r
    JOIN ingest.pages p ON p.document_id = r.document_id AND p.page_number = r.page_number
        AND r.text_sha256 = encode(sha256(convert_to(p.text, 'UTF8')), 'hex')
    ORDER BY r.document_id, r.page_number, r.orden DESC;
