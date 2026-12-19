# Step 37.20 — guarded brand SEO metadata

## Pipeline declaration

- Ticket: #252; scope is Step 37.20 only. Owner: Shebahati / Karzar catalog operations. Live execution requires explicit Production DB owner or delegate approval.
- Source: `manifest.json`, reviewed `STEP37_18_BRAND_META_REVIEW.csv`; the runner pins its exact manifest SHA-256. All 31 proposed titles and descriptions were approved for rehearsal.
- Destination: Category A, explicit `http://127.0.0.1:8000/api/v1` for isolated rehearsal; Category B, explicit `https://api.karzartools.com/api/v1` for separately approved human-operated execution on VPS.
- Canon: `docs/architecture/CANON-LOCK.md:35-36,44,150,201`; `docs/architecture/adr/ADR-012-ingestion-boundary-local-vs-production.md:64-69`; `docs/architecture/data-ingestion-policy.md:127-145,190-201,225-234`; `docs/architecture/information-architecture/brand-hub-page-contract.md:66-70,97-98,150-151`. Brand meta descriptions are document metadata, not visible brand introduction text.
- Allowlist: 31 existing public brand IDs; 31 titles and 31 descriptions. No name, slug, country, logo, product, price, stock, availability, migration, deployment or direct DB writes. INSIZE (3) and SHAMS (47) are outside the target set.
- Backend contract: `app/api/endpoints/brand.py:115-127` PUT `/brands/{id}` requires an active super admin. The official API commits each request independently.
- Validation: pin source input and verify unique IDs/slugs/titles/descriptions; reject nonempty metadata, nonmatching identity, missing public active products, and unexpected live API/storefront/schema/DB identity. Verify API state and all persisted brand table columns before/after, allowing only the two targeted metadata fields and the expected audit timestamp to change. Check each GET/PUT/GET and final catalog. The API has no compare-and-swap; pause other brand-admin edits during execution. Stop at first error; do not blindly retry or auto-rollback.
- Audit: private `~/karzar-step37-20-*` run directory, snapshot, raw DB pre/expected/post snapshots, journal, ticket, Git SHA, approval name, UTC, API base, actor ID, per-row verification, backup path. Never expose backup contents or credentials.
- Rollback: only attempted rows whose current state exactly matches the expected post-apply state may be restored from original evidence; original null/empty values are restored exactly. Abort on conflict. Fresh full backup also required for rollback.
- Mandatory backup: canonical VPS `/opt/karzar/Karzar/scripts/backup_db.sh`, verified compose DB target and gzip integrity. Abort if unavailable/failing.
- Rehearsal evidence: operator-reported `FINAL_RESULT=PASS_REHEARSAL` (2026-12-19), disposable DB/API/Redis on internal Docker network, public projection of all 40 brands, real API apply and rollback of 31 targets, exact all-column brand DB checks for all 40 rows, reapply rejection, anonymous mutation rejection, `LIVE_CONTAINERS_UNCHANGED=PASS`. The rehearsal uses only public brand projection plus synthetic category/operator, not a restored full production database; no production writes were attempted.
- Local selftest: `python3 scripts/seo/step37-20/run.py --selftest`. Live approval, backup, CI, merge, actual apply, and public HTML checks are pending. CI passing does not authorize or perform live data changes.

## Operational sequence

Only from a reviewed, merged Git revision, on the production VPS, with other brand edits paused:

```bash
export KARZAR_API_BASE=https://api.karzartools.com/api/v1
python3 scripts/seo/step37-20/run.py --selftest
python3 scripts/seo/step37-20/run.py --preflight
```

With separate explicit production DB owner approval:

```bash
export KARZAR_DATA_PLANE=live KARZAR_INGESTION_CATEGORY=B KARZAR_ALLOW_PRODUCTION_WRITE=1
flock -x -w 120 /run/karzar-maintenance/operation.lock \
  python3 scripts/seo/step37-20/run.py --apply --approved-by '<actual DB owner/delegate>' --confirm STEP37-20
```

Enter actual admin credentials interactively on the operator terminal only. The runner performs the full VPS backup before any catalog write. If stopped, retain the private run directory, inspect its journal and do not rerun apply over a partial change. If appropriate, rollback with the same explicit production flags and maintenance lock, `--rollback --from-run <original-apply-run-dir> --approved-by '<actual DB owner/delegate>' --confirm STEP37-20`. Follow successful apply with public HTML/SEO verification across all 31 targets and preserved reference brands, including canonical, indexability, titles, document meta description and absence of visible metadata introduction. Do not send backup contents or credentials to chat.
