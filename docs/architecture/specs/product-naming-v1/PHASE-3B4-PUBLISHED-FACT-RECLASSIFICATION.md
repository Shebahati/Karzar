# Phase 3B4 — published-Fact reclassification contract (DESIGN ONLY)

**Status:** PROPOSED / OWNER REVIEW REQUIRED / NO APPLY
**Date:** 2026-11-03
**Scope:** Product Naming Wave 3B, exact 44 Product IDs frozen in Phase 3B3A.
**References:** Issue #577, PR #578, historical PR #465, ADR-015, app/services/product_type_assignment_service.py, app/services/knowledge_fact_service.py.

This file is a proposed engineering contract, NOT an approved Product Type mutation, Fact rewrite, Product.name APPLY, deployment, or waiver of the existing 409 guard.

## 1. Historical baseline is not today's live state

- Frozen Wave 3B: 132 products; 44 intended product_type_id reassignments.
- Phase 3B3A historical reassignment Fact gate: 44/44 have published Facts, totaling 108 published Facts; direct service-eligible = 0.
- Historical routing: 22 GEN_CALIPER to LONG_JAW_CALIPER; 9 DIVIDER to spring-caliper subtypes; 9 TAPER_GAUGE to specialized types; 3 LEVEL to digital/laser variants; 1 BORE_GAUGE to INSIDE_MICROMETER.
- These figures are NOT a fresh production census. A new live-plane READ ONLY recount is mandatory.
- assign_product_type currently blocks reassign/clear when published Facts exist (HTTP 409). Preserve this safety rule.
- knowledge_facts.product_type_definition_id pins the Definition used at publication/validation; knowledge_fact_revisions stores historical Definition IDs. Fact lifecycle code locks Fact rows on mutations and appends revisions.

## 2. Separate change concerns

A. Design and read-only reconciliation: this specification and a guarded read-only SQL census; eligible for document-only merge.
B. Guarded transition runtime: separate reviewed implementation PR + staged rehearsal. No default APPLY path.
C. Per-product owner-authorized APPLY: only after approval of exact product ID allowlist, target definitions, pre/post-state fingerprints, and recovery plan.
D. Commercial naming pilot: separate sellable-first preview with independently approved Product.name changes.

Neither A nor B authorizes changes to Product.name, manufacturer_code, SKU, slug, brand, price, availability, images, payment, SEO, orders or Hesabfa.

## 3. Owner decision that blocks any future mutation

Can each published Fact be proven semantically equivalent in its *new* active Product Type Definition, including canonical property, requiredness, constraints, unit, value, evidence, source and public visibility?

- If yes: a separately authorized runtime MAY revalidate under the new Definition and append an explicit new current Fact revision with its new Definition pin. Original revisions/provenance must remain untouched; published status must pass the full publication gate under target Definition.
- If no, or unknown: HOLD the product. Never silently repoint a published Fact, deprecate/unpublish it, delete its evidence, or preserve an incompatible stale pin.
- Independently investigate downstream public Fact reads, knowledge waves, and consumers of old pinned Definition IDs. FK validity alone is not a semantic guarantee.
- Before any transition, target Product Type and its Definition must both be active and governed. Seven proposed PTs and three revised Definitions need their own activation and proof.
- Unresolved conditional membership, canonical identity conflicts, or missing source evidence require HOLD.

## 4. Read-only preflight contract

Authorization pack must specify exact Product IDs (no brand/prefix wildcard), canonical manufacturer code, old/new PT IDs and codes, old/new active Definition IDs, every Fact ID/status/value/unit/qualifier/source/evidence/pinned Definition, actor, reason, source identity and normalized SHA-256 plan hash. Rehearsal does NOT make this authorization effective.

Preflight sequence:
1. Verify host, DB name, system_identifier, environment_identity.plane and effective data plane. Historically named karzar_staging is LIVE, not catalog-staging.
2. Re-read Product, canonical manufacturer identity, PT, active Definitions, all Facts and evidence links; compare prestate fingerprint, statuses, source/version and exact approved allowlist. Reject drift.
3. Validate target PT and active Definition; never mutate active Definition memberships. New Definitions must be independently drafted and activated.
4. Verify each Fact against target membership, active Property Definition, canonical value/unit/qualifier, constraints, applicability and evidence. The future implementation must reuse the authoritative validate_publish_candidate gate for published Facts; do not recreate a weaker duplicate.
5. Produce deterministic per-product SAFE_CANDIDATE, BLOCKED_DRIFT, BLOCKED_DEFINITION, BLOCKED_FACT_COMPATIBILITY, BLOCKED_EVIDENCE, BLOCKED_CONDITIONAL or REVIEW_REQUIRED. Any unproven detail means HOLD.
6. Freeze prestate, Fact revisions, public visibility, evidence references and proposed poststate into owner-reviewable exact plan checksum. Preflight is read-only and never applies.

The historical 44 count does NOT imply any currently safe candidates. No reclassification is authorized now.

## 5. Future atomic transition requirements (implementation deferred)

Use an explicit, independently approved runtime endpoint/command distinct from assign_product_type; keep ordinary 409 protection intact.

- Serializable transaction. Lock Product FOR UPDATE, then relevant Fact rows in ascending ID order, and revalidate Definition, evidence, identity, snapshot and owner authorization inside the lock boundary.
- No force bypass, generic bulk UPDATE or wildcard selection.
- Every published Fact with changed pinned Definition must pass the full new Definition publish gate, explicitly append a revision with new Definition ID, and preserve old append-only revisions and source provenance. Confirm public Fact read semantics remain consistent.
- Any one Fact failing aborts the entire per-product transaction, including Product, Fact, revisions and audit logs.
- Record ProductChangeLog and AdminAuditLog with actor, exact old/new PT, reason and immutable plan identity; no extra logs on idempotent replay.
- Identical authorized replay must have zero new writes; stale replay or changed Fact must fail 409, never overwrite a newer revision.
- Test incompatible evidence/property, conditional membership, expired Definition, stale Fact, missing approval, mismatched data plane, race with Fact lifecycle, injected failure before/after every write, and rollback integrity.
- No Product.name mutation, slug/SEO mutation, KB publish shortcut, external supplier sync or automatic deploy.
- Live APPLY requires an independently reviewed staging rehearsal, current live read-only snapshot and *separate explicit owner authorization*.

## 6. Sellable-first workstream in parallel

Run scripts/ops/product_naming_phase3b4_readonly.sql only in an authorized psql session. It uses REPEATABLE READ READ ONLY and fail-closed DB/sentinel/system identifier verification; it has no catalog writes. It returns the current sellable census, a historical 44-ID drift readout, and 50 triage-only sellable rows.

Sellable rule: deleted_at IS NULL AND is_active AND is_available AND base_price IS NOT NULL. No positive-price or image requirement.

The 50 rows are NOT READY_RENAME. They must be independently checked against OEM, PT naming profile, variant Fact and brand-governance authority; verify whether the 47 Phase 2F names were already changed, build natural Persian previews, check collision/SEO impact, then freeze a 25–50 exact-ID pilot for owner approval. Ranking by price is only a triage proxy, not measured sales performance.

## 7. Acceptance criteria

- [ ] Current-main code and all 44 historical IDs verified against immutable evidence.
- [ ] Live read-only reconciliation explicitly separates historical snapshot from live counts.
- [ ] Existing HTTP 409 blocker and public published-Fact paths covered by tests.
- [ ] No silent pinned Definition change, revision rewrite, hidden write, or old Definition mutation.
- [ ] Each candidate has complete target semantic/evidence proof and hashed prestate.
- [ ] Staging PostgreSQL rehearsal, rollback, failure injection and concurrency tests PASS.
- [ ] Commercial Product.name pilot remains separate and owner-approved.

**Current verdict: DESIGN_ONLY / 44_RECLASSIFICATION_APPLY_BLOCKED / LIVE_READONLY_RECOUNT_REQUIRED.**
