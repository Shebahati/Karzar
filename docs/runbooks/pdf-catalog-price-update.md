# Guarded PDF-derived customer-price update

Issue #756. See ADR-012, data-ingestion-policy §5–7, CATALOG_STAGING_ISOLATION, COMMERCE and HESABFA. This job only sends the exact `{"base_price": ...}` payload to the existing super-admin product PUT endpoint. It never writes SQL, creates products, changes availability, or calls Hesabfa. The owner operates all live steps. No deployment is required by this job-only change. The ZCC allowlist and `scripts/zcc_price_update.py` are unchanged.

## Bound scope
- Task: `KARZAR_PRICE_APPLY_20261230`
- Exact eligible product IDs: **340**
- Excluded identity-mismatch IDs: **5877**, **5878**
- Input apply-candidates SHA-256: `050ceb02fc9cb9261acdf3868c89c2274633e19c4c2d01741d48a05d950c7112`
- Retail policy: printed list Rial / 10 Toman; no cash-discount deduction; decreases included
- Private 340-row manifest SHA-256: `3e732366b38382b370bf0f4f858375e120821d6aa759ee98ad5aa8f36b06f36d`
- The job hard-pins that approved manifest SHA-256; a self-consistent alternative manifest/profile pair is rejected.
- Private profile SHA-256: `308f50888a7a855053f80ff3ce7c4e1bfef55bdc1ba47ad71174d677a173814b`

## Private inputs
Keep the JSON manifest, profile, rehearsal evidence, journals, tokens and backups **outside Git**. The private profile version 1 pins the manifest SHA-256, count, allowed brands, excluded IDs, source PDF hashes, live DB identity (including cluster identifier), approved API revision/image, compose root and all six executable source-file hashes. Pass the approved profile SHA-256 explicitly. The source manifest carries exact product ID, SKU, brand, slug, previous site price, printed Rial, new Toman price, availability flags and PDF provenance. The job rejects duplicates, excluded IDs, currency/price mismatches, cash-discount math and unexpected baselines.

## Category A
Use the existing separate catalog-staging Compose project on the local operator host (or owner-approved isolated host). Consult `docs/CATALOG_STAGING_ISOLATION.md` before provisioning; use its catalog-only seed path and never restore into CR-011 live. The guards require a loopback :8010 API, separate DB/network/volumes, matching sentinel/schema, no commerce rows, disabled Hesabfa/Postex/checkout/background workers, matched source hashes and separate cluster identifier. A missing/stale local environment is HOLD, not permission to bypass the guards. The source baseline may need a fresh catalog-only export/seed. No real credentials or customer data should be copied to staging.

In a clean reviewed Git worktree, prepare private paths and SHA. Start with `stage-preflight` (read-only):
```bash
python3 scripts/pdf_catalog_price_update.py stage-preflight \
  --profile "$PRIVATE/profile.json" --profile-sha256 "$PROFILE_SHA" \
  --manifest "$PRIVATE/manifest.json"
```
After exact matching and confirmation of paused catalog edits, a human operator executes `rehearse` with the same args, `--reviewed-git-sha "$REVIEWED_SHA" --confirm PDF-PRICE-REHEARSE --catalog-edits-paused`, and the explicit environment:
```text
KARZAR_API_BASE=http://127.0.0.1:8010/api/v1
KARZAR_DATA_PLANE=catalog_staging
KARZAR_INGESTION_CATEGORY=A
KARZAR_ALLOW_PRODUCTION_WRITE=0
```
Use a staging-only super-admin bearer token via hidden prompt (or `KARZAR_CATEGORY_A_ADMIN_TOKEN`). Do not reuse the production token. Rehearsal sends actual API PUTs in the isolated plane, checks every row/price audit log, reverses every changed price, and compares all catalog rows, full mapping row fingerprints, out-of-scope rows and restored prices. Only a genuine successful rehearsal emits REHEARSAL.json. Offline tests do not confer live approval. Preserve the rehearsal report and its SHA-256 privately.

## Category B
Owner-only, on the VPS, with approved change ticket #756, checksum-bound private inputs, clean reviewed Git SHA, pinned live API revision/image/DB identity and verified Category A report of the same code and input digests. Required environment: explicit live API, plane=live, category=B and production-write opt-in=1. The live destination is never a default: explicitly set `KARZAR_API_BASE=https://api.karzartools.com/api/v1` even for a live read-only preflight. The job obtains the established VPS maintenance/deploy lock and calls canonical `scripts/backup_db.sh` before any PUT; verify available disk and pause parallel catalog edits before execution. The operator must explicitly supply the ticket, approver, confirmation `PDF-PRICE-340` and rehearsal report/hash. **Prod DB owner/delegate approval is PENDING.** No live command should be run without separate approval of these prerequisites. First two changes are checked against the entire catalog before continuing, then each row is checked before/after; final catalog comparison is exact. Journals contain private evidence, fsynced intent and verified events. A first error stops; never retry an uncertain PUT. No automatic rollback or full DB restore.

Rollback is a separate owner-approved operation using the original run folder, exact verified current state and a fresh canonical backup. Unknown intent outcomes are HOLD pending manual reconciliation. Price logs/updated_at are necessarily new when rolling back; everything else must remain unchanged. After the DB run, independently verify public API/PDP prices and availability; until then the report labels public verification PENDING.

## Test plan
```bash
python3 -m unittest discover -s tests -p test_pdf_catalog_price_update.py -v
python3 -m unittest discover -s tests -p test_zcc_price_update.py -v
```
Offline checks: row transport/count/truncation, mapped and unmapped cases, decrease restore, live-plane/volume/worker rejection, Rial/10 binding, excluded IDs, full catalog protected rows, and no PUT after baseline drift. Full repository CI and actual Category A evidence remain independent review gates.
