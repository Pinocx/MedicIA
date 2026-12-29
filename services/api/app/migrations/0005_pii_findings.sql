-- Revision de datos personales en bibliografia (MIA-04).
-- Guarda pagina y tipo para poder revisar; nunca el texto encontrado.
CREATE TABLE ingest.pii_findings (
    document_id  uuid NOT NULL,
    page_number  integer NOT NULL,
    kind         text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id, page_number, kind),
    -- Al volver a extraer el texto, los hallazgos anteriores dejan de valer.
    FOREIGN KEY (document_id, page_number)
        REFERENCES ingest.pages (document_id, page_number) ON DELETE CASCADE
);

-- Lo dudoso o sin revisar no se indexa.
ALTER TABLE ingest.documents ADD CONSTRAINT indexed_requires_clean_pii
    CHECK (stage <> 'indexed' OR pii_status = 'clean');
