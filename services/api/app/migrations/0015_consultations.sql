-- Caso en estudio que origino una propuesta de la IA (MIA-18). Sin el, no se puede
-- juzgar despues ni la propuesta ni la decision del medico. No es un caso anterior.
CREATE TABLE clinical.consultations (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id        uuid NOT NULL UNIQUE REFERENCES ai.runs (id) ON DELETE RESTRICT,
    is_synthetic  boolean NOT NULL,
    data          jsonb NOT NULL CHECK (jsonb_typeof(data) = 'object'),
    created_at    timestamptz NOT NULL DEFAULT now(),
    -- ADR-0002: ningun caso real.
    CONSTRAINT consultations_must_be_synthetic CHECK (is_synthetic)
);

CREATE TRIGGER consultations_inmutables BEFORE UPDATE ON clinical.consultations
    FOR EACH ROW EXECUTE FUNCTION ai.rechazar_cambio();
