-- Vector del texto clinico de cada caso (MIA-11). content_sha256 permite detectar
-- que el caso cambio despues de calcularlo.
CREATE TABLE clinical.case_embeddings (
    case_id         uuid PRIMARY KEY REFERENCES clinical.cases (id) ON DELETE CASCADE,
    model           text NOT NULL,
    model_digest    text NOT NULL CHECK (model_digest ~ '^[0-9a-f]{64}$'),
    content_sha256  text NOT NULL,
    embedding       vector(1024) NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);
