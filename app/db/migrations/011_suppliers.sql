-- Supplier catalog (поставщики) the bot checks the arrival supplier against.
-- Filled from the iiko «Поставщики» export through the admin panel import
-- (or python -m app.tools.import_suppliers FILE) and edited in the admin panel.
CREATE TABLE IF NOT EXISTS suppliers (
    id BIGSERIAL PRIMARY KEY,
    external_code TEXT,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    source TEXT NOT NULL DEFAULT 'manual',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_suppliers_external_code
    ON suppliers (external_code) WHERE external_code IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_suppliers_normalized_name
    ON suppliers (normalized_name);

-- Other ways people write a supplier, remembered when they pick a suggestion.
CREATE TABLE IF NOT EXISTS supplier_aliases (
    id BIGSERIAL PRIMARY KEY,
    supplier_id BIGINT NOT NULL REFERENCES suppliers (id) ON DELETE CASCADE,
    alias TEXT NOT NULL,
    normalized_alias TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (supplier_id, normalized_alias)
);

CREATE INDEX IF NOT EXISTS idx_supplier_aliases_normalized ON supplier_aliases (normalized_alias);

-- The arrival keeps supplier_name as before; these say which catalog supplier it was.
ALTER TABLE requests ADD COLUMN IF NOT EXISTS supplier_id BIGINT REFERENCES suppliers (id) ON DELETE SET NULL;
ALTER TABLE requests ADD COLUMN IF NOT EXISTS supplier_code TEXT;
ALTER TABLE requests ADD COLUMN IF NOT EXISTS supplier_in_catalog BOOLEAN;
