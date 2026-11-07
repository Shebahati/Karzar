# 09 — Owner handoff (PR #586)

- **Branch:** `fix/admin-brand-bulk-pricing-release-readiness-20261107`
- **HEAD:** `1121d3e39a8a03f3af15aaa4693c976b8946ef70`
- **Draft PR:** https://github.com/Shebahati/Karzar/pull/586
- **Audit:** `audit/brand-bulk-pricing-release-readiness-20261107/`

## CI remediation (confirmed)

GitHub Actions run `42379857975` failed `registry` + full `test` early-stop:

1. Nine audit markdown files unregistered → **fixed** in `aods/registry/document-registry.yaml`
2. `09_FINAL_HANDOFF.md` reserved token `final` → **renamed** `09_OWNER_HANDOFF.md`

Local reproduction: `test_registered_markdown_passes_without_on_main` **PASS** after fix.

## Frontend safety

- In-flight preview/confirm invalidated via `interactionGenerationRef` on brand/direction/percent change
- Percent form/preview matching uses `normalizePercentAmountString` (backend-aligned)
- CSV formula injection guard on exports
- Vitest regression coverage in `brand-bulk-pricing-utils.test.ts`

## Build

After `npm ci`: typecheck, vitest (93), **production build PASS**.

## PostgreSQL concurrency

**NOT_RUN** locally — first production APPLY remains blocked until Owner runs disposable PG suite in CI or approved lab env.

## Safety attestation

No production writes, deploy, merge, or feature-flag change in this workstream.

## CI (verified)

| Workflow | Run | Result |
|----------|-----|--------|
| Backend CI | https://github.com/Shebahati/Karzar/actions/runs/42381989257 | **success** (lint, aods, test) |
| Frontend CI | https://github.com/Shebahati/Karzar/actions/runs/42381989261 | **success** (admin-panel build + e2e) |

**Status:** `READY_FOR_OWNER_REVIEW_ALL_GATES_GREEN` for merge/deploy review.

**Apply blocker (unchanged):** disposable PostgreSQL concurrency suite **NOT_RUN** in this session — keep production `BRAND_BULK_PRICE_APPLY_ENABLED` off until Owner runs/accepts PG evidence.
