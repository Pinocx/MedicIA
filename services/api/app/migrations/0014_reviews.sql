-- Revision del medico sobre una propuesta de la IA (MIA-18, RF-24 y RF-25).
-- Una correccion es otra fila: nada se sobrescribe.
CREATE TABLE ai.reviews (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    orden            bigint GENERATED ALWAYS AS IDENTITY,
    run_id           uuid NOT NULL REFERENCES ai.runs (id) ON DELETE RESTRICT,
    decisions        jsonb NOT NULL CHECK (jsonb_typeof(decisions) = 'array'),
    final_diagnosis  text,   -- NULL: todavia sin diagnostico
    final_eye        text CHECK (final_eye IN ('OD', 'OI', 'ambos')),
    comment          text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    CHECK ((final_diagnosis IS NULL) = (final_eye IS NULL))
);
CREATE INDEX reviews_run_idx ON ai.reviews (run_id, orden);

CREATE FUNCTION ai.rechazar_cambio() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% no se puede modificar: se conserva como registro', TG_TABLE_NAME
        USING ERRCODE = 'integrity_constraint_violation';
END $$;

CREATE TRIGGER reviews_inmutables BEFORE UPDATE ON ai.reviews
    FOR EACH ROW EXECUTE FUNCTION ai.rechazar_cambio();
-- La propuesta original no cambia una vez terminada.
CREATE TRIGGER runs_terminados_inmutables BEFORE UPDATE ON ai.runs
    FOR EACH ROW WHEN (OLD.status <> 'started') EXECUTE FUNCTION ai.rechazar_cambio();
