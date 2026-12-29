-- Registro de cada uso de un modelo (MIA-12 y MIA-13, RF-22 y RF-23).
CREATE SCHEMA IF NOT EXISTS ai;

CREATE TABLE ai.runs (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    task            text NOT NULL,
    prompt_version  text NOT NULL,
    provider        text NOT NULL,
    model           text NOT NULL,
    model_version   text,
    is_local        boolean NOT NULL,
    data_types      text[] NOT NULL,  -- tipos de dato incluidos, nunca su contenido
    status          text NOT NULL CHECK (status IN ('blocked', 'started', 'failed', 'completed')),
    reason          text,             -- por que se bloqueo o fallo, sin contenido clinico
    output          jsonb,
    duration_ms     integer,
    created_at      timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'completed') = (output IS NOT NULL)),
    CHECK (status NOT IN ('blocked', 'failed') OR reason IS NOT NULL),
    -- ADR-0002: un caso real nunca se envia, tampoco a un modelo local.
    CONSTRAINT real_cases_are_always_blocked
        CHECK (status = 'blocked' OR NOT data_types && ARRAY['caso_real', 'imagen_real'])
);

-- Sin claves foraneas a proposito: volver a dividir un documento borra sus
-- fragmentos, y el registro debe conservar que se uso.
CREATE TABLE ai.run_sources (
    run_id     uuid NOT NULL REFERENCES ai.runs (id) ON DELETE CASCADE,
    kind       text NOT NULL,
    reference  text NOT NULL,
    PRIMARY KEY (run_id, kind, reference)
);
