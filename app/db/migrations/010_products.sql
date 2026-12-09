-- Product catalog (nomenclature) the bot checks product names against.
-- Filled from an iiko export today (python -m app.tools.import_products), from the iiko API later.
CREATE TABLE IF NOT EXISTS products (
    id BIGSERIAL PRIMARY KEY,
    external_id TEXT,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    warehouse_slug TEXT CHECK (warehouse_slug IS NULL OR warehouse_slug IN ('bar', 'kitchen', 'supplies', 'meat')),
    unit TEXT,
    volume NUMERIC(10, 3),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    source TEXT NOT NULL DEFAULT 'manual',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_products_external_id
    ON products (external_id) WHERE external_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_products_warehouse_name
    ON products (COALESCE(warehouse_slug, ''), normalized_name);
CREATE INDEX IF NOT EXISTS idx_products_active_warehouse
    ON products (warehouse_slug) WHERE is_active;

-- Other ways people write a product ("Айзберг" -> "Айсберг").
CREATE TABLE IF NOT EXISTS product_aliases (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    alias TEXT NOT NULL,
    normalized_alias TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (product_id, normalized_alias)
);

CREATE INDEX IF NOT EXISTS idx_product_aliases_normalized ON product_aliases (normalized_alias);
