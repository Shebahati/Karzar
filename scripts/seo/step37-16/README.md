# Step 37.16 — guarded category SEO metadata

## Pipeline declaration

- Ticket: #252; this change request is limited to Step 37.16 only. Owner: Shebahati / Karzar catalog operations; live run requires explicit approval from the Production DB owner or delegate.
- Source: `manifest.json`, reviewed STEP37_15_CATEGORY_META_REVIEW.csv (SHA-256 recorded inside manifest; runner pins exact manifest bytes).
- Destination: Category A, explicit `http://127.0.0.1:8000/api/v1` for local rehearsal; Category B, explicit `https://api.karzartools.com/api/v1` for approved live execution on VPS.
- Allowlist: 39 existing category IDs, 39 titles, 27 descriptions. Preserve existing empty description value (including null vs empty string) for 12 curated-intro fallbacks. No name, slug, parent, other category fields, prices, products, availability, migrations, deployment or direct database writes.
- Backend contract: `app/api/endpoints/category.py` PUT `/categories/{id}` requires active super-admin. `app/services/category_service.py` and `app/crud/category.py` only mutate fields explicitly supplied; each request commits independently.
- Validation: unique IDs/slugs/titles/descriptions; exact category name/slug and absent metadata baseline; capture all categories, compare stable category fields and exact old/new metadata; read before and after each PUT; compare final categories. Ignore computed product_count only. Verify current live storefront/API/schema/DB identity. Stop on first failure, never blindly retry or auto-rollback. No parallel category-admin edits while running (API has no compare-and-swap). Public HTML verification follows separately, after caching settles.
- Audit: private ~/karzar-step37-16-* run directory, snapshot.json and journal.jsonl, ticket, Git SHA, approval name, UTC, API base, actor ID, per-row verification; full backup path on live. No credentials in artifacts. Keep the directory private; it may include accounting category codes and full database dump.
- Rollback: identify the original apply run; only attempted rows whose current state exactly matches the expected post-apply state may be restored; original null/empty values are restored exactly. Abort on a conflicting change. A successful rollback takes a fresh full backup too.
- Mandatory backup: canonical VPS `/opt/karzar/Karzar/scripts/backup_db.sh` (verified compose DB target; gzip integrity check). Abort if unavailable/failing. No emergency full restore as a routine rollback.
- Current preflight evidence: user-provided PASS_READONLY 39 baseline; storefront revision 580364d296d53d642b25abb7a20e5bba1a3054b6; metadata present and not rendered as visible intro, curated intro retained.
- Self-test: `python3 scripts/seo/step37-16/run.py --selftest`. In-memory apply/rollback and negative drift tests; no access to production. Real local baseline DB rehearsal still required by ingestion policy before live approval.
- Approval, full backup path, UTC start/end/result: recorded at execution; pending human approval.

## Operational sequence

From reviewed, committed repository revision, run self-test. Rehearse on a restored local **development** baseline with Category A enabled and a local super admin (never production credentials). Run `--preflight`, then `--apply --approved-by <local-operator> --confirm STEP37-16`, and optionally verify rollback using `--rollback --from-run <local-run-dir> --approved-by <local-operator> --confirm STEP37-16` with local variables:

```bash
export KARZAR_API_BASE=http://127.0.0.1:8000/api/v1
export KARZAR_DATA_PLANE=development KARZAR_INGESTION_CATEGORY=A
unset KARZAR_ALLOW_PRODUCTION_WRITE
python3 scripts/seo/step37-16/run.py --preflight
```

Only after review, local rehearsal and explicit production owner approval, run on the production VPS from a separate reviewed Git checkout without changing the deployed code, with exclusive maintenance lock and category edits paused:

```bash
export KARZAR_API_BASE=https://api.karzartools.com/api/v1
export KARZAR_DATA_PLANE=live KARZAR_INGESTION_CATEGORY=B KARZAR_ALLOW_PRODUCTION_WRITE=1
python3 scripts/seo/step37-16/run.py --preflight
flock -x -w 120 /run/karzar-maintenance/operation.lock python3 scripts/seo/step37-16/run.py --apply --approved-by '<actual DB owner/delegate>' --confirm STEP37-16
```

Enter actual admin credentials interactively on the operator terminal only; no secrets on command line. The program performs the full VPS backup before any category change. If stopped, retain run directory; do not rerun apply over a partial change. Review the audit journal. If appropriate, rollback with the same explicit production opt-ins and maintenance lock, `--rollback --from-run <original-apply-run-dir> --approved-by '<actual DB owner/delegate>' --confirm STEP37-16`. Follow with public HTML/SEO verification. Do not send backup contents or credentials in chat.
