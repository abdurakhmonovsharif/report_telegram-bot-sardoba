-- Third bot operation: «Акт списания» (write-off), with its own Telegram group.
ALTER TABLE requests DROP CONSTRAINT IF EXISTS requests_operation_type_check;
ALTER TABLE requests
    ADD CONSTRAINT requests_operation_type_check
    CHECK (operation_type IN ('arrival', 'act_razbora', 'act_spisaniya'));

ALTER TABLE operation_group_bindings DROP CONSTRAINT IF EXISTS operation_group_bindings_operation_type_check;
ALTER TABLE operation_group_bindings
    ADD CONSTRAINT operation_group_bindings_operation_type_check
    CHECK (operation_type IN ('act_razbora', 'act_spisaniya'));
