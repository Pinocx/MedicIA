-- Jerarquia documento > seccion > subseccion > fragmento (MIA-05).
-- Todo depende de ingest.pages: al volver a extraer el texto se borra y se rehace.
CREATE TABLE ingest.sections (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id  uuid NOT NULL,
    ordinal      integer NOT NULL CHECK (ordinal >= 0),
    parent_id    uuid,
    level        integer NOT NULL CHECK (level >= 0),  -- 0 = el documento
    title        text NOT NULL CHECK (btrim(title) <> ''),
    page_number  integer NOT NULL,
    origin       text NOT NULL CHECK (origin IN ('documento', 'marcador', 'encabezado')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, ordinal),
    UNIQUE (id, document_id),
    CHECK ((level = 0) = (parent_id IS NULL)),
    FOREIGN KEY (parent_id, document_id) REFERENCES ingest.sections (id, document_id) ON DELETE CASCADE,
    FOREIGN KEY (document_id, page_number)
        REFERENCES ingest.pages (document_id, page_number) ON DELETE CASCADE
);
CREATE INDEX idx_sections_parent ON ingest.sections (parent_id);

CREATE TABLE ingest.chunks (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id  uuid NOT NULL,
    section_id   uuid NOT NULL,
    ordinal      integer NOT NULL CHECK (ordinal > 0),
    page_start   integer NOT NULL,
    page_end     integer NOT NULL,
    text         text NOT NULL CHECK (btrim(text) <> ''),
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, ordinal),
    CHECK (page_end >= page_start),
    FOREIGN KEY (section_id, document_id) REFERENCES ingest.sections (id, document_id) ON DELETE CASCADE,
    FOREIGN KEY (document_id, page_start)
        REFERENCES ingest.pages (document_id, page_number) ON DELETE CASCADE,
    FOREIGN KEY (document_id, page_end)
        REFERENCES ingest.pages (document_id, page_number) ON DELETE CASCADE
);
CREATE INDEX idx_chunks_section ON ingest.chunks (section_id);
