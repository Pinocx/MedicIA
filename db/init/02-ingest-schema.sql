CREATE SCHEMA IF NOT EXISTS ingest;

CREATE TABLE IF NOT EXISTS ingest.documents (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_kind         text NOT NULL
                        CHECK (source_kind IN ('bibliography', 'formulary', 'clinical_record')),
    doc_profile         text NOT NULL DEFAULT 'textbook'
                        CHECK (doc_profile IN ('textbook', 'chapter', 'guideline', 'slides', 'atlas', 'formulary')),
    original_object_key text NOT NULL,
    sha256              text NOT NULL UNIQUE,
    source_path         text,
    size_bytes          bigint,
    stage               text NOT NULL DEFAULT 'original'
                        CHECK (stage IN ('original', 'normalized', 'indexed', 'rejected')),
    pii_status          text NOT NULL DEFAULT 'pending'
                        CHECK (pii_status IN ('pending', 'clean', 'flagged')),
    is_synthetic        boolean NOT NULL,
    rights_status       text NOT NULL DEFAULT 'unreviewed'
                        CHECK (rights_status IN ('unreviewed', 'personal_use', 'open_access', 'licensed')),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    -- Las historias clinicas solo pueden ser sinteticas hasta que exista un ADR que lo cambie.
    CONSTRAINT clinical_records_must_be_synthetic
        CHECK (source_kind <> 'clinical_record' OR is_synthetic)
);

CREATE INDEX IF NOT EXISTS idx_documents_stage ON ingest.documents (stage);