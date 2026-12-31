-- Gasto de los proveedores externos (ADR-0012). Antes de responder guarda el maximo posible; despues, lo calculado.
ALTER TABLE ai.runs
    ADD COLUMN input_tokens   integer CHECK (input_tokens >= 0),
    ADD COLUMN output_tokens  integer CHECK (output_tokens >= 0),
    ADD COLUMN cost_usd       numeric(12, 6) CHECK (cost_usd >= 0),
    -- Un envio externo sin costo no contaria para el tope.
    ADD CONSTRAINT external_runs_have_cost CHECK (is_local OR status = 'blocked' OR cost_usd IS NOT NULL);

CREATE INDEX runs_external_created_at ON ai.runs (created_at) WHERE NOT is_local;
