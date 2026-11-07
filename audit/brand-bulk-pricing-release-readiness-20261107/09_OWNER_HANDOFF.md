# 09 — Owner handoff (PR #586)

- **Branch:** `fix/admin-brand-bulk-pricing-release-readiness-20261107`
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

**Target status after CI green:** `READY_FOR_OWNER_REVIEW_ALL_GATES_GREEN`
