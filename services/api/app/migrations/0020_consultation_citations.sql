-- Bibliografia que el sistema busco para cada diagnostico propuesto, por su nombre: una lista de
-- fragmentos por hipotesis, en orden. NULL en las propuestas anteriores a la version 4 de las
-- instrucciones, donde las citas las elegia el modelo y estan en ai.run_sources.
ALTER TABLE clinical.consultations
    ADD COLUMN citations jsonb CHECK (jsonb_typeof(citations) = 'array');
