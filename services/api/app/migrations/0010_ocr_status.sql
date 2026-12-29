-- Estado del OCR de cada documento (MIA-02). Lo actualiza app.ingest.ocr.
ALTER TABLE ingest.documents ADD COLUMN ocr_status text NOT NULL DEFAULT 'unknown'
    CHECK (ocr_status IN ('unknown',      -- aun no evaluado con el inventario
                          'not_needed',   -- el original ya tiene texto
                          'pending', 'done', 'failed'));
