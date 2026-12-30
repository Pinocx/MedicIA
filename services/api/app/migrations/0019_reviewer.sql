-- Quien hizo cada revision: rol y numero, nunca un nombre. Lo declara quien revisa: no prueba su identidad.
ALTER TABLE ai.reviews
    ADD COLUMN reviewer_role   text NOT NULL CHECK (reviewer_role IN ('oftalmologo', 'residente', 'pruebas')),
    ADD COLUMN reviewer_number smallint NOT NULL CHECK (reviewer_number BETWEEN 1 AND 99);
