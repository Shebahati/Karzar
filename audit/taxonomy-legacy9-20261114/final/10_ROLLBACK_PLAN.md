# Fail-closed rollback of authorized category moves

Rollback SQL generation is available in `scripts/catalog_target/legacy9_rollback.py`. Must use **separate** owner authorization with matching original apply `approval_reference` and a distinct `rollback_approval_reference`.

It checks exact SKU, product name SHA256, current target category, active+non-deleted state, and **most recent** `product_change_logs` category change receipt from this release. Any drift stops the entire SERIALIZABLE transaction. It writes a reversal audit entry and checks protected columns. It leaves newly created category records intact for SEO and historical URL continuity. Never run before a staged database dry-run, operator identity check and an explicit owner rollback instruction.
