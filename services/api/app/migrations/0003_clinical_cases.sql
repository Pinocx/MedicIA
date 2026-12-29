-- Casos anteriores con diagnostico confirmado y sus imagenes (MIA-08).
CREATE SCHEMA IF NOT EXISTS clinical;

CREATE TABLE clinical.cases (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    external_id          text NOT NULL UNIQUE,
    schema_version       integer NOT NULL,
    is_synthetic         boolean NOT NULL,
    age_range            text NOT NULL,
    sex                  text NOT NULL CHECK (sex IN ('F', 'M', 'otro', 'desconocido')),
    confirmed_diagnosis  text NOT NULL CHECK (btrim(confirmed_diagnosis) <> ''),
    diagnosis_eye        text NOT NULL CHECK (diagnosis_eye IN ('OD', 'OI', 'ambos')),
    confirmation_method  text NOT NULL CHECK (btrim(confirmation_method) <> ''),
    pii_status           text NOT NULL DEFAULT 'pending'
                         CHECK (pii_status IN ('pending', 'clean', 'flagged')),
    content_sha256       text NOT NULL UNIQUE CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    data                 jsonb NOT NULL CHECK (jsonb_typeof(data) = 'object'),
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now(),
    -- ADR-0002: ningun caso real, ni por la columna ni por el JSON original.
    CONSTRAINT cases_must_be_synthetic
        CHECK (is_synthetic AND COALESCE(data -> 'synthetic' = 'true'::jsonb, false))
);

CREATE INDEX idx_cases_diagnosis ON clinical.cases (lower(confirmed_diagnosis));

CREATE TABLE clinical.case_images (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id       uuid NOT NULL REFERENCES clinical.cases (id) ON DELETE CASCADE,
    modality      text NOT NULL CHECK (modality IN ('fondo_de_ojo', 'oct')),
    eye           text NOT NULL CHECK (eye IN ('OD', 'OI')),
    object_key    text NOT NULL,
    sha256        text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    media_type    text NOT NULL CHECK (media_type IN ('image/png', 'image/jpeg')),
    size_bytes    bigint NOT NULL CHECK (size_bytes > 0),
    quality       text NOT NULL DEFAULT 'no_evaluada'
                  CHECK (quality IN ('no_evaluada', 'apta', 'no_apta')),
    relative_day  integer,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (case_id, sha256)
);
