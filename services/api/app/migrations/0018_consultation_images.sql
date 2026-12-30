-- Imagen que tenia a la vista el medico cuando se propusieron los diagnosticos (MIA-14, MIA-18).
-- La IA no la recibe: se guarda para que quien revise despues vea lo mismo.
CREATE TABLE clinical.consultation_images (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    consultation_id  uuid NOT NULL REFERENCES clinical.consultations (id) ON DELETE RESTRICT,
    modality         text NOT NULL CHECK (modality IN ('fondo_de_ojo', 'oct')),
    eye              text NOT NULL CHECK (eye IN ('OD', 'OI')),
    object_key       text NOT NULL,
    sha256           text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    media_type       text NOT NULL CHECK (media_type IN ('image/png', 'image/jpeg')),
    size_bytes       bigint NOT NULL CHECK (size_bytes > 0),
    created_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (consultation_id, modality, eye)
);

CREATE TRIGGER consultation_images_inmutables BEFORE UPDATE ON clinical.consultation_images
    FOR EACH ROW EXECUTE FUNCTION ai.rechazar_cambio();
