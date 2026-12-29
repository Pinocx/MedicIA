-- Agrega doc_profile a bases antiguas y admite 'case_report' (ADR-0004).
ALTER TABLE ingest.documents
    ADD COLUMN IF NOT EXISTS doc_profile text NOT NULL DEFAULT 'textbook';

ALTER TABLE ingest.documents DROP CONSTRAINT IF EXISTS documents_doc_profile_check;
ALTER TABLE ingest.documents ADD CONSTRAINT documents_doc_profile_check
    CHECK (doc_profile IN ('textbook', 'chapter', 'guideline', 'slides', 'atlas',
                           'formulary', 'case_report'));
