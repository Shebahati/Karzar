# Stage 1 — signing and production preflight handoff

**Status:** `STAGE1_FINANCIAL_APPROVED — SIGNING_AND_PRODUCTION_PREFLIGHT_READY`  
**Financial decision evidence:** `OWNER_FINANCIAL_DECISION_STAGE1.json`  
**Preflight snapshot:** `STAGE1_PRODUCTION_PREFLIGHT_SNAPSHOT.json`  

Owner financial approval is recorded. It does **not** replace the authenticated acceptance record and does **not** authorize Production APPLY.

## Approved bindings (immutable — do not regenerate)

| Field | Value |
|---|---|
| Engineering commit | `65fdc144d42a9f66e9c286c4d0a23d441b4be04f` |
| Stage 1 manifest SHA256 | `ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2` |
| Master UPDATE SHA256 | `7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379` |
| Stage 1 owner bundle | `49f953370267ae4bd647dba47420b7d1738710d9ce7cf645658aa313dce2ab92` |
| Acceptance template digest | `0f9adb1a135467d85cdc527181dd8e061fc39813ee26a2cb49df266819024065` |
| Product IDs | `1067, 1078, 1168, 1176, 1680` |
| Pricing policy | `AST_COOPERATION_LIST_RIAL_DIV_10` |
| Approved proposed selling total | `101010000` Toman |

## 1. Authenticated acceptance signing (owner-controlled, off-repository)

1. Copy `OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.template.json` to a **non-git** path (local draft also at `work/STAGE1_OWNER_ACCEPTANCE_RECORD_FOR_SIGNING.json` on operator machines — **never commit** the signed file).
2. Set **only** these fields (leave digests bound to approved values until recomputed):

   - `owner_acceptance_status` → `OWNER_MANIFEST_ACCEPTED`
   - `owner_acceptance_id` → unique ID from owner auth system (e.g. ticket / SSO assertion id)
   - `owner_acceptance_at` → ISO-8601 UTC timestamp of signing
   - `owner_acceptance_by` → owner identity as attested by auth channel
   - `repository_commit_sha` → `65fdc144d42a9f66e9c286c4d0a23d441b4be04f` (or newer commit **only** if owner re-approves the same manifest digests on that commit)

3. Recompute `acceptance_record_digest` over the record body **excluding** `acceptance_record_digest`:

   ```bash
   cd /path/to/Karzar && PYTHONPATH=scripts python3 -c "
   import json
   from pathlib import Path
   from catalog_target.ast_price_catalog_manifest_acceptance import acceptance_record_digest
   p = Path('/secure/off-repo/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json')
   r = json.loads(p.read_text())
   r.pop('acceptance_record_digest', None)
   d = acceptance_record_digest({**r, 'acceptance_record_digest': ''})
   # set r['acceptance_record_digest'] = acceptance_record_digest(r) with digest key removed
   body = {k: v for k, v in r.items() if k != 'acceptance_record_digest'}
   print(acceptance_record_digest(body))
   "
   ```

4. Deliver the signed record through the **owner authenticated channel** (not via operator git push). Operator stores path via `--owner-acceptance-record-file` at APPLY time only.

**Detection if operator tampers:** APPLY recomputes `acceptance_record_digest`, requires `OWNER_MANIFEST_ACCEPTED`, matches `confirm_owner_acceptance_id`, binds `manifest_bundle_sha256` / stage / master / allowlist SHA256s to live manifests, and `assert_repository_commit_sha()` must equal `git rev-parse HEAD` on the APPLY host.

## 2. Alembic migration readiness

- Revision: `d2e3f4a5b6c7` (`ast_catalog_execution_batches`), parent `a3f410b5c6d7`.
- **Production:** run only under separate owner authorization after backup; records canary batch state for stage sequencing.
- Verify head on target DB before Stage 1 APPLY: `alembic current` / `alembic upgrade head` in controlled window.

## 3. Production database identity

Before APPLY, verify (read-only):

```bash
PYTHONPATH=scripts python3 -c "
from catalog_target.taxonomy_phase1b_readonly_db import verify_production_database_identity
print(verify_production_database_identity('karzar-vps'))
"
```

Expected `pg_system_identifier`: `7664189378775347234`, database `karzar_staging`, `transaction_read_only=on` during proof query.

## 4. Backup and restore validation

1. Take a **real** Production backup; record artifact location and SHA256.
2. Perform restore validation on a non-production target; set `restore_validation_status=VERIFIED`.
3. Populate `sanitized/PRODUCTION_BACKUP_ATTESTATION.json` (or off-repo copy referenced at APPLY) with `backup_completion_status=COMPLETED`, fresh `backup_created_at`, and `production_database_identity` matching live fingerprint.
4. APPLY requires `--confirm-backup-artifact-sha256` matching attestation (not the JSON file checksum).

## 5. Fresh drift verification (re-run immediately before APPLY)

```bash
PYTHONPATH=scripts python3 <<'PY'
from decimal import Decimal
from catalog_target.taxonomy_phase1b_readonly_db import run_readonly_sql
expected = {1067: ("1051-0008", Decimal("10782000.00")), 1078: ("1310-0005", Decimal("26877600.00")),
  1168: ("1804-1130", Decimal("22405200.00")), 1176: ("1804-1405", Decimal("11832000.00")),
  1680: ("7121-0025", Decimal("19137600.00"))}
raw = run_readonly_sql("karzar-vps", "SELECT id, sku, base_price::text FROM products WHERE id IN (1067,1078,1168,1176,1680) ORDER BY id")
drift = []
for line in raw.splitlines():
    pid, sku, price = line.split("|")
    pid = int(pid); esku, ep = expected[pid]
    if sku != esku or Decimal(price) != ep: drift.append(line)
print("drift_count", len(drift))
PY
```

Last engineering attestation: **0 drift** @ `2026-10-25T08:17:37Z` (see `STAGE1_PRODUCTION_PREFLIGHT_SNAPSHOT.json`).

## 6. Stage 1 dry-run (no mutation)

From repo at commit `65fdc144…` with local `work/UPDATE_CANARY_STAGE1_5.csv` present:

```bash
export KARZAR_API_BASE=http://127.0.0.1:8000/api/v1  # local only unless Category B authorized
PYTHONPATH=scripts python3 scripts/ops/ast_price_catalog_apply_once.py \
  --apply-cohort update \
  --update-stage stage1
```

Expect JSON `status=dry_run`, `updates=5`, stage manifest SHA256 matching registry.

## 7. Post-commit verification (after authorized APPLY)

`execute_ast_apply_async` runs `verify_committed_cohort` (SKU / `base_price` / no CREATE side effects). Batch journal under `audit/.../journals/`; execution row in `ast_catalog_execution_batches` must reach `post_commit_verified=true` before Stage 2.

## 8. Recovery and rollback

- **Rollback:** `ast_price_catalog_apply_once.py --rollback --rollback-journal <journal>` using journal from failed or verified batch (owner authorization required).
- **Stage 2+:** blocked until Stage 1 batch `VERIFIED` in DB (`assert_prior_canary_stages_verified`).
- **623 manufacturer QA holds:** remain outside apply master (`UPDATE_MANUFACTURER_QA_HOLD_COHORT.json`).

## Remaining separate authorizations (owner)

| # | Authorization | Status |
|---:|---|---|
| 1 | Authenticated acceptance record (`OWNER_MANIFEST_ACCEPTED`) | **Pending** |
| 2 | Production migration `d2e3f4a5b6c7` | **Not authorized** |
| 3 | Real backup + restore validation attestation | **Pending** |
| 4 | Stage 1 Production APPLY (`--apply`, Category B, owner authorization string) | **Not authorized** |
| 5 | PR merge / deploy | **Not authorized** |
| 6 | Stage 2 / Stage 3 canary | **Not authorized** |
| 7 | CREATE missing-product cohort | **Separate workstream** |
