# API changelog

Karzar uses **path versioning** (`/api/v1`). Breaking changes to request/response shapes require a new major path (`/api/v2`) or an explicit deprecation window documented here.

Non-breaking additions (new optional fields, new endpoints, new error codes) are recorded under the current minor line.

## Versioning rules

| Change type | Version bump | Example |
|-------------|--------------|---------|
| Remove/rename required field | Major (`v2`) | `checkout.status` renamed |
| Change field type | Major | `order_id` string → int |
| New optional response field | Minor (same `v1`) | `payment_url` on checkout |
| New endpoint | Minor | `GET /categories/spec-labels` |
| New `error_code` | Minor | `GUEST_ORDER_NOT_PAYABLE` |
| Stricter validation | Minor* | `category_id` required on create |

\* Document in this file; frontend should handle new validation errors.

## Current baseline: API v1.0

**Status:** Active  
**Contract references:** [API_CONTRACT.md](API_CONTRACT.md), [`../openapi/v1.json`](../openapi/v1.json)

### 2026-12-29 — Torob Product API v3 (minor; disabled by default)

- Candidate authenticated read-only endpoint: `POST /api/v1/integrations/torob/products`.
- Uses the Torob v1 Ed25519 JWT headers, configured API hostname, and public product data only.
- Supports URL and stable page_unique lookup, 100-row page pagination, and internal ID cursor pagination. Preserves 12 reviewed historical shop identities in both the API and webhook; all other products use their database ID.
- Prices are exact whole Toman; unpriced, nonpositive, fractional, or unavailable offers are returned with availability false and price zero (never advertised as free).
- Proposed marketplace eligibility: active, not soft-deleted, valid non-placeholder/non-family image, valid canonical URL and timestamps. Activation requires existing-listing identity and eligibility verification with Torob.
- Durable webhook/capture/reconciliation infrastructure remains disabled by default; no production activation or change to Emalls behavior.

### 2026-12-05 — Product image roles (minor)

- Product images expose optional `image_role`: `legacy_unknown`, `exact_model`, or `family_representative`.
- Product summaries and details expose optional `thumbnail_image_role`.
- Image creation accepts optional `image_role` in JSON and multipart requests.
- Omitted roles preserve legacy behavior; invalid roles are rejected.
- Representative family images are disclosed in the storefront and excluded from Emalls image exports and Product JSON-LD.
- Alembic revision `f03dec26img1` preserves existing image records and prevents unsafe downgrade after reviewed roles exist.
- Regenerated `openapi/v1.json`.

### 2026-11-08 — Admin abandoned carts V1 (minor)

- `GET /api/v1/abandoned-carts`: guest carts included; removed lifetime paid-order exclusion; ordering `updated_at` DESC.
- `AbandonedCartSummary`: `is_guest`, `product_line_count`, `cart_value_is_estimate`, `cart_value_is_complete`.
- `AbandonedCartItemResponse`: `product_sku` (catalog SKU) distinct from `manufacturer_code`.
- `AbandonedCartItemResponse`: `manufacturer_code`, `unit_price_estimate`, `line_total_estimate`, `is_available`, `is_missing_product`, `thumbnail_url`.
- Regenerated `openapi/v1.json` (schemas).

### 2026-11-07 — Admin brand bulk pricing preview (minor)

- `BrandBulkPricingPreviewLine`: optional `product_name` for admin preview table display.
- `BrandBulkPricingPreviewResponse`: optional `inactive_count`, `unavailable_count` (informational; does not narrow apply scope).



### 2026-10-24 — Hero Studio PR1 owner review corrections

- `POST /api/v1/cms/hero-design/rollback` body now requires `expected_current_revision_id` (409 on stale pointer; pointer-only rollback per PR1 contract).
- `validate_pack` enforces canonical Storefront R0 H01–H05 desktop/mobile asset mapping and structured errors for malformed dock/slide fields.
- Regenerated `openapi/v1.json`.

### 2026-10-22 — Hero Studio PR1 revision foundation (Issue #550)

- New read APIs: `GET /api/v1/storefront/hero-design`, `GET /api/v1/cms/hero-design/published`, revision history, draft read, validate.
- Publish/rollback CMS endpoints exist but return **403** unless `HERO_STUDIO_API_PUBLISH=true` (default off); require super-admin step-up when enabled.
- `PUT /api/v1/cms/hero-design/draft` returns **501** (deferred PR2).
- Regenerated `openapi/v1.json`.

### 2026-10-19 — Website publication no longer requires product images

- Public catalog visibility (`storefront_public_product_filters`, PDP guards, category/brand counts, related products) uses **active + not soft-deleted** only. Missing or placeholder-only images do not hide products.
- Removed `STOREFRONT_HIDE_IMAGELESS_PRODUCTS` (env var ignored via `extra=ignore`; cannot re-enable image gating).
- Emalls adapters keep a **separate** export image rule via `app/services/emalls/eligibility.py` (see [`integrations/emalls/API-CONTRACT.md`](integrations/emalls/API-CONTRACT.md)).
- Response shapes unchanged; storefront uses existing placeholder rendering for imageless PDP/cards.

### 2026-09-30 — Product naming preview + identity search (Phase 2B)

- New admin endpoint: `GET /api/v1/products/{id}/naming-preview` — read-only Naming Standard preview (super-admin). Zero Product writes.
- Catalog `search` query becomes multi-token AND-of-ORs across name, SKU, `manufacturer_code`, brand, Product Type identity, and active PT-linked taxonomy synonyms.
- Synonym search requires canonical `node_type=product_type` + string-element-only JSON array matching.
- No ProductCreate/ProductUpdate manufacturer_code field (unchanged). No rename APPLY.

### 2026-09-30 — Storefront product sort `id_asc`

- `GET /api/v1/products/` accepts optional `sort=id_asc` (stable ascending `id` order).
- Intended for deterministic read-only consumers (e.g. sitemap sharding); storefront PLP defaults unchanged.

### 2026-09-30 — Public product `on_sale` discount facet

- `GET /api/v1/products/` accepts optional boolean `on_sale`.
- When `on_sale=true`, SQL filters to active storefront sales:
  `base_price IS NOT NULL AND original_price IS NOT NULL AND original_price > base_price AND original_price > 0`.
- Filter composes with existing brand/category/country/search/price/`in_stock`/spec filters and applies **before** pagination (`meta.total_count` is authoritative).
- When `on_sale=true` and `sort` is omitted, default sort is `discount_desc`.
- No new `discount_percent` column — percent remains derived from `base_price` / `original_price`.
- Composes with Phase 2B identity search (search ∩ on_sale; both SQL-side before pagination).

### 2026-09-30 — Product manufacturer identity (Phase 2A, read)

- `ProductDetailResponse` gains optional nullable `manufacturer_code` and `product_type_id`.
- Presenter populates these for **admin/internal** audience only; storefront responses leave them null.
- Intentionally **absent** from `ProductCreate` / `ProductUpdate` — first canonical writer deferred to Phase 2C (must use `record_product_change`).
- Schema: nullable `products.manufacturer_code` via Alembic `u4v5w6x7y8z9` (no backfill, no unique constraint).

### 2026-09-30 — Emalls direct PDF feed contract (read-only)

- New endpoints: `GET` and `POST /api/v1/integrations/emalls/feed` — query params `page`, `item_per_page` (PDF contract). No request body required; no invented token auth (PDF silent on auth).
- Response root: `success`, `products`, `total_items`, `pages_count`, `item_per_page`, `page_num`. Product surface: `title`, `id` (string), `price`/`old_price` (integer TOMAN), `category`, `image`, `color`, `guarantee`, `is_available` (bool), `url`.
- Pagination: `total_items` / `pages_count` / page slicing use one final eligible set (no post-pagination eligibility drop).
- Intentionally separate from WordPress-compatible `POST /api/v1/integrations/emalls/products` (unchanged).
- Contract: [`integrations/emalls/PDF-FEED-CONTRACT.md`](integrations/emalls/PDF-FEED-CONTRACT.md).

### 2026-09-29 — Purchase kill switch also blocks payment init

- `POST /api/v1/payments/init` returns **HTTP 503** `PURCHASE_CHECKOUT_TEMPORARILY_DISABLED` when `PURCHASE_CHECKOUT_ENABLED=false`, before idempotency reservation, order/expiry mutation, or any gateway call. Same Persian message as purchase checkout.
- `GET /api/v1/commerce/purchase-status` is a public read of that flag (`purchase_checkout_enabled`, optional `message`). It does not mutate orders, payments, or catalog.
- Unchanged: `GET /api/v1/payments/callback`, `POST /api/v1/payments/callback/sep`, `POST /api/v1/payments/verify`, inquiry checkout.

### 2026-09-28 — Final customer price is tax-inclusive (commerce)

- **Binding (customer):** `Product.base_price` / snapshotted `OrderItem.unit_price` is the final customer-facing gross sale price. `tax_percent` must not be added on top at cart/checkout/payment.
- Checkout `estimated_total` no longer adds `tax_percent` on merchandise. Receiver-due SEP = merchandise only; sender-prepaid SEP = merchandise + shipping.
- **Accounting:** `tax_percent` is **not** proven authoritative embedded-VAT metadata (create/admin default 9 vs ORM/DB 0). Hesabfa sale invoices currently send gross `unitPrice` with `tax=0` so invoice merchandise equals paid total; inclusive net/tax extraction is Owner-gated follow-up (`docs/HESABFA.md`).
- Response shapes unchanged (no new fields). Docs: `COMMERCE.md`, `HESABFA.md`, Postex shipping payable wording.

### 2026-09-28 — Emalls product extraction adapter (read-only)

- New endpoint: `POST /api/v1/integrations/emalls/products` — Emalls-compatible product feed.
- Request encodings: `application/json` and `application/x-www-form-urlencoded` (plus query-param merge) for WP plugin parity.
- Auth: Emalls-supplied `token` validated against `emalls.ir` with exact message `the token is valid` (positive Redis/in-memory cache TTL 1h). Fail closed on validator outage without cache.
- `NeedSession=true` after fresh remote validation; `NeedSession=false` on cache hit. Response `Version` / validator `version` use `EMALLS_COMPAT_VERSION` (default `1.3.0`).
- Eligibility uses `emalls_export_product_filters()` (active, not deleted, valid public image). Availability maps `product_is_available` → `instock`/`outofstock`. Prices pass through site TOMAN (`base_price` / `original_price`) with no ×10/÷10 conversion. Emalls `old_price` falls back to `base_price` when `original_price` is null (WooCommerce regular-price parity; adapter-only).
- Does **not** change `GET /api/v1/products/` or storefront ProductSummary/Detail shapes.
- Contract detail: [`integrations/emalls/API-CONTRACT.md`](integrations/emalls/API-CONTRACT.md).

### 2026-09-27 — Knowledge Wave Evidence sources are manifest-driven (Prompt 141)

- Wave Evidence Artifact authorization is sealed in `policy_json.evidence_artifacts`: each pin is `{artifact_pk, artifact_id, checksum_sha256}` and must match the DB Artifact row on all three axes.
- Pins live inside existing `policy_json` (already part of the canonical Wave manifest payload) — no manifest schema / migration change. Changing pins changes `manifest_sha256`.
- New Waves with `require_evidence=true` must pin sources before seal (no silent fallback). Historical already-sealed Waves without the field keep Artifact pk=1 / `insize-108a-catalogue-v1` / 108A checksum compatibility fallback at execute / resume / Evidence Validate.
- Multi-Artifact allowlists are supported (authorization only; Facts still use one `FACT_SUPPORTED_BY` source). Wave path no longer hardcodes Artifact pk=1. Historical non-Wave `kb-batch-assert` Batch-1 GEN_CALIPER / Artifact-1 contract is unchanged when `wave_context` is absent.
- OpenAPI: no request/response shape change (`policy_json` remains a generic object).

### 2026-09-27 — Knowledge Wave Fact scope is Definition-driven (Prompt 138)

- Wave assert / evidence validate / publish derive required Fact `definition_id`s from the sealed `wave.definition_id` → Product Type Definition → `required` attribute memberships (ordered by `display_order ASC NULLS LAST`, then membership `id`).
- Removes the Wave-path hardcode that required exactly `def.measurement_range` / `def.resolution` / `def.accuracy` (exactly 3 Facts). Historical non-Wave `kb-batch-assert` (Batch-1 GEN_CALIPER triad) is unchanged when `wave_context` is absent.
- Evidence locator `property` is matched to the Property Definition canonical `key` (not a hardcoded triad map). Wave Evidence Artifact sources are governed separately (Prompt 141: manifest/policy pins).
- Optional / conditional / forbidden memberships are **not** Wave-required Facts in this change. OpenAPI list cardinality for `facts` / `evidence_links` was already unbounded (no `minItems`/`maxItems=3`).
- Active Product Type Definitions remain immutable after activation (new draft version required for membership changes) — Wave seal safety depends on this.

### 2026-09-24 — Knowledge Wave execute failure harden + interrupted resume (Prompt 117)

- Failure finalization after assert errors uses an immutable `actor_user_id` captured before commit/rollback (avoids SQLAlchemy `MissingGreenlet` on expired ORM `User`).
- Canonical `kb-batch-assert` no longer rejects products solely for `is_active=false` (KB vs storefront orthogonality). Soft-delete, SKU identity, Product Type, allowlist, manifest, and environment pins remain fail-closed.
- `POST /api/v1/knowledge/wave-runs/{run_id}/resume` now also accepts an **interrupted** assert run (`run.status=running` + `wave.status=Executing`): continues the **same** `run_id`, skips prior `success`/`skipped` items, idempotently resumes existing Facts/links, and must not leave orphan `running` runs. Failed-run resume (new `run_id` after re-Seal) unchanged.
- OpenAPI request/response shapes unchanged (behavior + summary only).

### 2026-09-24 — Knowledge Wave Registry PR3-B.3 (Publish orchestration)

- `POST /api/v1/knowledge/waves/{wave_id}/publish` — EvidenceValidated → Publishing → Published (super-admin); body `{ change_reason, stop_on_first_failure? }`.
- Orchestrates existing `knowledge_fact_service.publish_fact` over sealed Wave Fact scope derived from the Wave's Product Type Definition required memberships (historically the length triad; Prompt 138 generalizes); already-`published` Facts are skipped (no duplicate revisions).
- Run ledger: `knowledge_wave_runs.run_type=publish` + per-product run items (reuse PR3-A schema; **Migration: NONE**).
- Resume: Failed after a prior publish run may call publish again (Failed → Publishing); asserts still re-seal via PR3-A. Partial success is not rolled back.
- Audit: `wave.publish`, `wave.publish.start`, `wave.publish.complete`, `wave.publish.fail`.
- **Wave Published means:** all Facts in the governed Wave scope are confirmed published under Wave orchestration; already-published Facts may be safely resumed/skipped without creating duplicate revisions.
- Sync HTTP loop over Wave allowlist only (not catalog-wide); same scale boundary as execute — suitable for pilot/~50 SKUs; larger Waves need a future worker on this ledger.

### 2026-09-24 — Wave environment_pins.alembic lineage compatibility

- Behavioral clarification (no OpenAPI shape change): sealed `environment_pins.alembic` is a **minimum compatible Alembic lineage pin**. Runtime must equal the sealed revision or be a descendant of it in the Alembic revision graph (via `is_runtime_revision_compatible`). Plane and `freeze_required` remain exact. Shared SSOT: `assert_environment_gates` (execute, evidence validate, batch assert).

### 2026-09-24 — Knowledge Wave Registry PR3-B.2 (Evidence validation)

- `POST /api/v1/knowledge/waves/{wave_id}/validate-evidence` — Asserted → EvidenceValidated (super-admin); read-only Fact/Evidence/assert-run checks; SHA + env pins; deny-by-default via `knowledge_wave_lifecycle.assert_transition`.
- Audit: `wave.evidence_validate`, `wave.evidence_validate.fail`.
- No publish orchestration; no Fact/Evidence mutation on success path beyond wave status.

### 2026-09-23 — Knowledge Wave Registry PR3-B.1 (lifecycle foundation)

- Additive Alembic `s2t3u4v5w6x7`: wave `status` CHECK expands to include `EvidenceValidated|Publishing|Published|Superseded|Archived` (no new endpoints).
- Single-source transition map in `app/services/knowledge_wave_lifecycle.py` (deny-by-default); review/seal/execute call `assert_transition`.
- Response schema status Literal widened to `WaveStatusPR3B` (OpenAPI enum). No validate-evidence / publish APIs in this change.

### 2026-09-23 — Knowledge Wave Registry PR3-A (Execute)

- Additive status vocabulary (Alembic `q0r1s2t3u4v5`): wave `Executing|Asserted|Failed|Aborted`; run `created|running|completed|failed|aborted`; item `pending|running|success|failed|skipped` + ledger columns.
- `POST /api/v1/knowledge/waves/{wave_id}/execute` — Sealed only; freeze/plane/alembic/SHA gates; sync SKU loop via `kb-batch-assert`; Sealed→Executing→Asserted|Failed.
- `GET /api/v1/knowledge/wave-runs/{run_id}` — run ledger.
- `POST /api/v1/knowledge/wave-runs/{run_id}/resume` — failed runs (new run_id) or interrupted Executing+running assert runs (same run_id); no Fact duplication.
- Audit: `wave.execute`, `wave.run.start|complete|fail|resume`, `wave.item.success|fail`.

### 2026-09-23 — Knowledge Wave Registry PR2 (Seal + validate)

- Additive CHECK: wave `status` may be `Draft|Reviewed|Sealed` (Alembic `p9q0r1s2t3u4`).
- `POST /api/v1/knowledge/waves/{id}/seal` — Reviewed → Sealed; stores deterministic `manifest_sha256` from canonical manifest payload; rejects Draft and mutation after seal.
- `POST /api/v1/knowledge/waves/{id}/validate` — tiered validation (`basic` / `pre_seal` / `execution_readiness`); no execution.
- Audit actions: `wave.seal`, `wave.validate`.

### 2026-09-23 — Knowledge Wave Registry PR1 (Draft/Review)

- Additive schema only: `knowledge_waves`, `knowledge_wave_products`, `knowledge_wave_runs`, `knowledge_wave_run_items` (Alembic `o8p9q0r1s2t3`). No Fact/Evidence/Product/JSONB mutation; no Sealed/execute/publish orchestration.
- Super-admin endpoints under `/api/v1/knowledge/waves`:
  - `POST /waves` — create Draft
  - `GET /waves`, `GET /waves/{id}`
  - `PATCH /waves/{id}` — Draft fields only
  - `POST /waves/{id}/review` — Draft↔Reviewed (`to_status` + `change_reason`)
- Audit actions: `knowledge_wave.create`, `knowledge_wave.update_draft`, `knowledge_wave.review`.

### 2026-09-13 — Manual Postex portal receiver-due MVP

- `POSTEX_FULFILLMENT_MODE`: `api` (default) | `manual_portal`. Snapshotted on new shipments as `provider_data.fulfillment_mode` (no migration).
- `GET /shipping/status` adds `fulfillment_mode`.
- Admin (super-admin, no Postex HTTP): `POST …/manual-portal/register`, `…/handoff`, `…/deliver`, `…/correct` (step-up on correct).
- Generic Postex admin paths (`book`, `ready`, `label`, `refresh-tracking`, `edit`, `cancel`) return **409** for `manual_portal` shipments and for **invalid** `provider_data.fulfillment_mode` snapshots (zero provider HTTP; workers exclude ineligible snapshots before batch `LIMIT`).
- `POST …/manual-portal/correct` uses partial-update semantics: omitted optional fields preserve stored registration; explicit JSON `null` clears a field.
- `POSTEX_FULFILLMENT_MODE=manual_portal` requires effective receiver-due payment mode at config validation (derived from `POSTEX_SHIPPING_PAYMENT_MODE` / legacy `POSTEX_DEFAULT_PAYMENT_TYPE` only — no module-global settings during bootstrap).
- Generic `PATCH /orders/{id}/status` rejects `shipped`/`delivered` when an active manual-portal shipment exists (409 `SHIPMENT_STATE_INVALID`).
- Manual-portal **local abandon/cancel** is **deferred** (no API route in this MVP); use operational handoff/deliver paths and support playbooks for edge cases.
- Definitive SEP verify failure after accepted callback moves the order to `reconciliation_required` (not silent `failed` limbo).
- Shipment admin view adds `fulfillment_mode`, `registration_source`.
- Order expiry sweep cancels expired `pending_payment` with `payment_status=failed` when authority expired, without cancelling verified/callback orders.

### 2026-09-12 — Postex receiver-paid shipping (پس‌کرایه)

- Provider-neutral `shipping_payment_mode`: `sender_prepaid` | `receiver_due` (persisted on order + shipment). Maps to Postex `SENDER` / `RECEIVER`. **COD unsupported.**
- `GET /shipping/status` adds `shipping_payment_mode`, `checkout_quote_required`, `booking_enabled`.
- Checkout: optional `shipping_payment_mode` from client is **forbidden**; server policy (`POSTEX_SHIPPING_PAYMENT_MODE` / default) is sole authority. `GET /shipping/status` exposes mode for presentation only.
- Receiver prepare action moves to `ready_to_book` (worker never claims). Explicit admin `/book` is required for Postex create.
- `POSTEX_BOOKING_ENABLED` (default false) gates parcel create / mark-ready / cancel / edit. Error `SHIPPING_BOOKING_DISABLED`.
- Additive Alembic `j3k4l5m6n7o8` (not applied in this change).

### 2026-09-10 — Postex logistics domain (safe-disabled)

- New provider-neutral shipping endpoints: `GET /shipping/status`, `GET /shipping/cities`, `POST /shipping/quotes`.
- Admin shipment actions under `/orders/{order_id}/shipments*` (book, ready, label PDF, refresh-tracking, edit, cancel).
- Admin `GET /admin/shipping/health` and optional read-only wallet.
- Checkout: optional `shipping.location_code` and `shipping_quote_token` (required when `POSTEX_ENABLED` and `sender_prepaid`).
- Order detail / public track: `shipments` plus shipping cost snapshots. `estimated_total` is SEP payable total (items + tax [+ shipping for sender_prepaid]).
- Product: optional `package_*_cm` (must be `> 0` when set); `shipping_is_fragile` / `shipping_is_liquid` / `shipping_class` nullable (**NULL = UNKNOWN**, not defaulted to false/parcel).
- New error codes: `SHIPPING_DATA_INCOMPLETE`, `SHIPPING_FREIGHT_REQUIRED`, `SHIPPING_UNAVAILABLE`, `SHIPPING_QUOTE_*`, `SHIPPING_QUOTE_STALE`, `SHIPMENT_*`, `SHIPPING_PROVIDER_CUTOFF`.
- Shipment statuses include `cancellation_pending` (Postex cancel-request is not a confirmed cancel) and event status `provider_unknown` (unknown provider text is persisted, never inferred as in-transit/delivered).
- Admin shipment view may include `cancellation_requested_at`.
- Default `POSTEX_ENABLED=false`. No live Postex mutation in this change.

### 2026-08-02 — KB-REMEDIATION-11A Property Dictionary admin read (CR-012)

- Regenerated committed `openapi/v1.json` from `app.openapi()` (paths → 90).
- Adds super-admin-only GETs under `/api/v1/knowledge/dictionary/{units,properties,aliases}` (Prompt 11A). No HTTP import/write routes.
- Import remains CLI: `scripts/seed_property_dictionary.py`.

### 2026-07-30 — CR-022 availability semantics (docs)

- **Binding model:** site inventory is **binary** (`is_available` / storefront `availability`). Warehouse counts live only in Hesabfa (`README.md`, `docs/HESABFA.md`, `app/crud/product.py`). Closes AODS `CR-022` Option A (**D19**).
- **`FRONTEND_INTEGRATION.md`:** corrected stale claims (`low_stock` when qty&lt;10; `availability` from `stock_quantity > 0`).
- **Deprecated / legacy (still returned for compatibility — do not use as inventory truth):**
  - `stock_quantity` on product/stock payloads — not a real count (typically `"0"`).
  - `low_stock` — always `false` at runtime; no site threshold.
  - `GET /api/v1/products/{id}/stock` — prefer product fields / availability updates via `is_available`.
  - `POST /api/v1/products/{id}/stock/adjust` — raises; use `is_available` / availability endpoint instead.
- **Follow-up (not this change):** migrate admin bulk path off deprecated stock adjust (advisory node 3).

### 2026-07-30 — CR-012 OpenAPI snapshot sync (EPIC-1 slug)

- Regenerated committed `openapi/v1.json` from `app.openapi()` (81 → 82 paths).
- Adds missing `GET /api/v1/products/slug/{slug}` (live since PR #126; snapshot had lagged since PR #111).
- `python3 aods/tools/aods_validate.py --gate openapi` now PASSes with zero findings for this drift.
- Durable CI wiring of the gate remains a Phase-4 follow-up (`OI-GOV-05`); this change closes the *current* contract drift only.

### 2026-07-27 — BE-001 OpenAPI snapshot sync

- Regenerated committed `openapi/v1.json` from `app.openapi()` so product schemas document `short_description`, `meta_title`, `meta_description`, and `slug` (detail/summary as applicable).
- Runtime contract unchanged vs #66/#68; snapshot drift fixed for offline typegen.

### 2026-07 — product SEO descriptions (P0)

- Added nullable `products.short_description` (separate from long `description`).
- Public product detail (+ list summary) now expose `slug`, `short_description`, `meta_title`, `meta_description` (detail); summary includes `slug` + `short_description`.
- Admin create/update accept the same SEO fields. No URL migrate to `/product/[slug]` in this change.

### 2026-07 — P0 payment & checkout

- Checkout (`POST /checkout`) returns `payment_url` for purchase mode (authenticated users).
- Payment fields moved to `payment_authority` / `payment_ref_id` on orders (no longer parsed from `note`).
- Public `GET /payments/callback` for gateway redirect; verify accepts authority without JWT on callback path.
- OTP codes stored hashed; guest purchase checkout requires authentication.

### 2026-07 — P1/P2 contracts & platform

- Standard error envelope on all endpoints (`error_code`, `message`, `details`).
- Cart merge on login; refresh token rotation; audit log for admin mutations.
- Idempotency keys on checkout and payment init.
- Order soft-delete; inquiry quote endpoint; refund via mock/Zarinpal provider.

### 2026-07 — P3 security

- Request throttles on contact, checkout, PLP search, and public tracking.
- SSRF guard on product image URLs; security middleware (body size, optional HTTPS, trusted hosts).
- Production config validators (Redis, CORS, OTP echo, weak PIN).

### 2026-07 — P4 data quality & ops

- `admin_note` separated from customer `note` on orders.
- `category_id` required on product create; category tree max depth **3** (strict).
- Docker bridge network; metrics (`/metrics`), structured logging, staging env template.

### 2026-07 — P5 testing & CI

- No API shape changes; coverage gate **68%** (enforced), ruff/mypy in CI, expanded test suite (160+ tests).

### 2026-07 — structure refactor + OTP hash column fix

- Internal only: split product/storefront endpoints and kitchen-sink CRUD modules; **no URL or payload changes**.
- Fix: `otp_codes.code` widened to `VARCHAR(64)` so SHA-256 hashed OTPs persist (restores `POST /auth/otp/request`).
- Docs moved: `BACKEND_CHANGES.md`, `ARCHITECTURE.md` under `docs/`.

### 2026-07 — contract drift fixes (post audit A)

- Docs: `GET /categories/tree` documented as **raw array** (was incorrectly `{data:[]}` in INTEGRATION/HANDOVER).
- OpenAPI: optional-auth routes use `HTTPBearer` with anonymous alternative `{}` in `security`.
- Snapshot: committed `openapi/v1.json` for offline typegen.
- Cart `base_price` serialized via `decimal_to_api_string` (aligned with PLP/order money strings).

### 2026-07 — security audit C hardening

- Production config: `APP_ENV=production` cannot be bypassed with `DEBUG=True`; requires `TRUSTED_HOSTS`, `ENFORCE_HTTPS`, non-mock payment, non-console SMS, docs off.
- Added regression tests: refresh-token reuse, step-up single-use, customer authz matrix (`tests/test_c_security_authz.py`).

### 2026-07 — catalog audit D

- Added `tests/test_d_catalog_audit.py` (inactive PDP, slug lookups, stock PUT guard, admin stats/change-log, SEO field exposure).
- Product detail/create responses now include `slug`, `short_description`, `meta_title`, `meta_description` (see product SEO P0).

### 2026-07 — commerce audit E

- Added `tests/test_e_commerce_audit.py` (cart lane isolation, short cart token, merge-on-login, inquiry_review status, purchase shipping required, paid-cancel blocked until refund).

### 2026-07 — payment audit F

- Added `tests/test_f_payment_audit.py` (payment init ownership, callback failure redirect, refund ledger + cancelled status, toman→rial ROUND_HALF_UP).

### 2026-07 — content audit G

- Added `tests/test_g_content_audit.py` (published-only blog, active/sorted heroes, unique contact tickets, comment auth/inactive guards, CMS auth, soft-fail order SMS, upload extension guards).

### 2026-07 — quality/ops audit H

- CI hygiene: ruff import fix (`test_g_content_audit.py`); mypy-safe Redis ping in `app/core/health.py`.
- Docker: create `appuser` before `chown` in `Dockerfile`.
- Dependencies: bump `python-dotenv` to `1.2.2` (pip-audit); note accepted `ecdsa` transitive advisory via `python-jose`.
- Confirmed ops surface: `/health`, `/ready`, `/metrics`, `X-Request-ID`, backup/restore scripts, env templates, performance smoke.

### 2026-07 — CI Postgres suite stabilization

- Test harness: `NullPool` + engine dispose across event loops; Postgres isolation via `TRUNCATE … CASCADE` (Alembic owns schema).
- Default suite clears `REDIS_HOST` (preserves `KARZAR_TEST_REDIS_HOST` for opt-in Redis tests) to avoid fail-closed 429s.
- Contact ticket placeholder shortened to fit `ticket_code` `String(32)` on Postgres.
- Readiness test mocks DB down instead of assuming unreachable production DSN.

### 2026-07 — staging VPS deploy kit

- Added `deploy/staging/` runbook + scripts (bootstrap, backend/frontend deploy, backup cron, restore, smoke).
- Staging compose binds API/DB/Redis to `127.0.0.1` (`!override` ports) for Nginx TLS termination.
- Provider swap later documented in `deploy/staging/PROVIDERS_LATER.md` (mock/console → Zarinpal/Kavenegar).

## Deprecations

| Item | Deprecated | Removal | Migration |
|------|------------|---------|-----------|
| `skip`/`limit` on admin lists | 2026-06 | TBD | Prefer `page`/`page_size` |
| Parsing payment data from `order.note` | 2026-07 | Removed | Use `payment_authority` / `payment_ref_id` |

## Exporting OpenAPI for clients

When `ENABLE_API_DOCS=false` in production, generate the contract from a dev/staging instance:

```bash
curl -s http://localhost:8000/api/openapi.json -o openapi/v1.json
npx openapi-typescript openapi/v1.json -o src/types/api.ts
```

Commit exported `openapi/v1.json` in the frontend repo or CI artifact when cutting a release.
