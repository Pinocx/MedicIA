-- Registro de cada uso de un modelo de imagen (MIA-23, ADR-0008).
CREATE TABLE ai.vision_runs (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    status              text NOT NULL CHECK (status IN ('blocked', 'started', 'failed', 'completed')),
    reason              text,             -- sin contenido clinico
    data_type           text NOT NULL,
    output_type         text NOT NULL CHECK (output_type IN ('caracteristicas', 'similitud', 'clasificacion')),
    modality            text NOT NULL CHECK (modality IN ('fondo_de_ojo', 'oct')),
    eye                 text NOT NULL CHECK (eye IN ('OD', 'OI')),
    image_sha256        text CHECK (image_sha256 ~ '^[0-9a-f]{64}$'),
    task                jsonb,
    model               text,
    model_version       text,
    checkpoint_sha256   text CHECK (checkpoint_sha256 ~ '^[0-9a-f]{64}$'),  -- vacio en el simulado
    preprocess_version  text,
    validation_level    text CHECK (validation_level IN
                            ('investigacion', 'experimental', 'validado_tecnicamente', 'validado_clinicamente')),
    cache_key           text,
    output              jsonb,
    vector              vector,           -- la dimension depende del modelo: no se comparan entre modelos
    duration_ms         integer,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'completed') = (output IS NOT NULL)),
    CHECK (status NOT IN ('blocked', 'failed') OR reason IS NOT NULL),
    CHECK (output IS NULL OR COALESCE(output ->> 'tipo' = output_type, false)),
    CHECK ((vector IS NOT NULL) = (status = 'completed' AND output_type = 'caracteristicas')),
    -- De lo bloqueado no se guarda nada que identifique la imagen.
    CHECK (status <> 'blocked' OR (image_sha256 IS NULL AND task IS NULL)),
    CHECK (status = 'blocked' OR (image_sha256 IS NOT NULL AND task IS NOT NULL AND model IS NOT NULL
           AND model_version IS NOT NULL AND preprocess_version IS NOT NULL
           AND validation_level IS NOT NULL AND cache_key IS NOT NULL)),
    -- ADR-0002: una imagen real nunca se analiza, tampoco en local.
    CONSTRAINT only_synthetic_images_are_analyzed
        CHECK (status = 'blocked' OR data_type = 'imagen_sintetica')
);

CREATE INDEX idx_vision_runs_cache ON ai.vision_runs (cache_key, created_at DESC) WHERE status = 'completed';
