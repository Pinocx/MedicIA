-- Los datos numerados tal como los vio el modelo (D1, D2...). Su salida los senala por numero:
-- recalcularlos con otra version del programa podria atribuir un argumento al dato equivocado.
ALTER TABLE clinical.consultations
    ADD COLUMN numbered_data jsonb NOT NULL CHECK (jsonb_typeof(numbered_data) = 'object');
