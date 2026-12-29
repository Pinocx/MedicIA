-- Etiqueta corta con la que el modelo vio cada fuente (MIA-16): sin ella no se
-- puede saber a que caso o fragmento se refiere la salida guardada en ai.runs.
ALTER TABLE ai.run_sources ADD COLUMN label text;
