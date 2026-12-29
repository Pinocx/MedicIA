-- Texto extraido de cada pagina de un documento (MIA-03).
CREATE TABLE ingest.pages (
    document_id  uuid NOT NULL REFERENCES ingest.documents (id) ON DELETE CASCADE,
    page_number  integer NOT NULL CHECK (page_number > 0),  -- posicion en el PDF, desde 1
    text         text NOT NULL,                             -- '' si la pagina no tiene texto
    text_source  text NOT NULL CHECK (text_source IN ('original', 'ocr')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, page_number)
);
