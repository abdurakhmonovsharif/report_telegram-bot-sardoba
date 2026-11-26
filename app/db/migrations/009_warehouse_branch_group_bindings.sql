CREATE TABLE IF NOT EXISTS warehouse_branch_group_bindings (
    warehouse_id BIGINT NOT NULL REFERENCES warehouses (id) ON DELETE CASCADE,
    branch_id BIGINT NOT NULL REFERENCES branches (id) ON DELETE CASCADE,
    group_chat_id BIGINT NOT NULL,
    group_chat_title TEXT,
    group_linked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (warehouse_id, branch_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_warehouse_branch_group_bindings_group_chat_id
    ON warehouse_branch_group_bindings (group_chat_id);
