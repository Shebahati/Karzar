# DASQUA Storefront deployment — root cause & recovery (2026-10-28)

**Status:** `DASQUA_FINAL_DEPLOY_READY` (PR #565 @ `2acc0359+`; merge scripts to VPS before GO)

## Executive summary

The first Storefront-only rollout **did not fail because the PR #562 image (`d0db312c`) is defective**. Read-only production attestation shows the manual smoke check used **`/brands/dasqua`**, which returns **HTTP 404** on **both** the current image (`3d21491f`) and the hotfix image. The live API brand slug for `brand_id=4` is **`dasqua-|-داسکوا`**, not `dasqua`. Products for DASQUA are reachable via **`/catalog?brand=4`** and the encoded brand hub URL.

PR #562 changes (remove post-pagination image filter) are present in `d0db312c` and verified by unit tests locally.

---

## Hypothesis evaluation

| ID | Hypothesis | Verdict | Evidence |
|----|------------|---------|----------|
| **A** | HTTP checks incorrect | **CONFIRMED (primary)** | VPS: `curl http://127.0.0.1:3000/brands/dasqua` → **404**; `https://www.karzartools.com/brands/dasqua` → **404**. API: `GET /api/v1/brands/slug/dasqua` → **404** `"Brand 'dasqua' not found"`. Correct slug → **200** (`/brands/dasqua-%7C-%D8%AF%D8%A7%D8%B3%DA%A9%D9%88%D8%A7`, `/catalog?brand=4`). |
| **B** | New container did not start | **INCONCLUSIVE** | Failed run removed container before logs were saved; current `karzar_shop` starts with `node server.js` on `:3000` (home → 200). |
| **C** | Missing runtime config | **REJECTED for shop** | Production `karzar_shop` matches canonical deploy: bridge network, `-p 127.0.0.1:3000:3000`, no extra env (API URL baked at build). Same pattern in `deploy-frontend.sh` lines 68–70. |
| **D** | Storefront cannot reach API | **REJECTED** | Public API returns **614** products for `brand_id=4`; encoded brand hub pages **200** on current image (SSR succeeds). |
| **E** | DASQUA route/render fails | **PARTIAL** | `/brands/dasqua` fails (wrong slug). **Correct routes work** on production today. Pagination bug fix requires **hotfix image** on catalog/brand PLP grid. |
| **F** | Wrong build artifact | **REJECTED** | `git show` diff: `3d21491f` filters `displayProducts.filter(hasPublicProductImage)`; `d0db312c` uses `catalogPageGridProducts` (no filter). Image on VPS: `Rev=d0db312c`, `Id=sha256:9d5d5de…`. |

---

## Root cause (first rollout failure)

**Incorrect smoke-test assumptions (Hypothesis A):** the script required HTTP **200** on `/brands/dasqua` and `/brands/dasqua?page=2`. Those paths are **not valid** for the live catalog (API slug mismatch). Any container passing a correct API-backed SSR would still **404** on that alias.

Secondary gap: the script did not record HTTP codes, response bodies, or container logs before rollback (operator attestation).

---

## PR #562 fix (code — already merged)

- `frontend/Storefront/src/lib/catalog-plp-display.ts` — no post-fetch image filter; pagination uses API `meta.total_count`.
- `frontend/Storefront/src/components/catalog/catalog-view.tsx` — uses `catalogPageGridProducts`.
- **Tests:** `npm test -- src/lib/__tests__/catalog-plp-display.test.ts` → **4/4 pass** (local, 2026-10-28).

---

## Minimal fix (deployment — this deliverable)

New scripts (do **not** run full `deploy-frontend.sh` — it also replaces **admin**):

| Script | Purpose |
|--------|---------|
| `deploy/staging/scripts/verify-shop-dasqua-smoke.sh` | HTTP 200 + RSC product markers (correct URLs) |
| `deploy/staging/scripts/verify-shop-dasqua-render.sh` | **Playwright:** visible `/product/` cards on `/catalog?brand=4` pages **1 & 2**; page **2** requires **ProductPlaceholder** (`role=img`) |
| `deploy/staging/scripts/deploy-shop-only-with-rollback.sh` | Shop-only swap; **rollback on smoke or render failure** |

Smoke URLs (production):

- `/catalog?brand=4` and `&page=2`
- `/brands/dasqua-|-داسکوا` (URL-encoded path)
- **Not** `/brands/dasqua` (documented as expected 404 unless API adds alias)

---

## Deployment-ready package (owner authorization required)

**Target image:** `karzar-shop:sha-d0db312cd0db8bd320d54e53c32119a1e733c972`  
**Digest:** `sha256:9d5d5de418a834ec4416ba0d0e83e4c10fae1e8f52ec114551ee99cf8b973493`  
**Source revision:** `d0db312cd0db8bd320d54e53c32119a1e733c972` (PR #562 merge)

**Rollback target (current production):**  
`karzar-shop:sha-3d21491fcfa20a2b474c7afa9a94d3f79bacf2cc` (`sha256:6d85a0d622e9…`)

**GO criteria**

1. Image id + OCI revision match above.
2. Loopback `/` → 200 after swap.
3. `verify-shop-dasqua-smoke.sh` → `DASQUA_SMOKE=PASS`.
4. `verify-shop-dasqua-render.sh` → `DASQUA_RENDER_ACCEPTANCE=PASS` (visible cards + placeholders on page 2).
5. **`lathe_api` untouched** (no restart).

**NO-GO:** any smoke fail → script rolls back to renamed previous container.

**Owner action to execute (explicit approval only):**

```bash
KARZAR_OWNER_AUTHORIZED_SHOP_DEPLOY=1 \
KARZAR_SHOP_IMAGE=karzar-shop:sha-d0db312cd0db8bd320d54e53c32119a1e733c972 \
EXPECTED_SHOP_REVISION=d0db312cd0db8bd320d54e53c32119a1e733c972 \
EXPECTED_SHOP_IMAGE_ID=sha256:9d5d5de418a834ec4416ba0d0e83e4c10fae1e8f52ec114551ee99cf8b973493 \
bash /opt/karzar/Karzar/deploy/staging/scripts/deploy-shop-only-with-rollback.sh
```

Preflight (optional, before GO): `bash /opt/karzar/Karzar/deploy/staging/scripts/verify-shop-deploy-preflight.sh`

---

## Safety attestation

- Production investigation: **read-only** SSH (docker inspect, curl).
- **No** container recreate, **no** backend/Alembic/DB changes in this work.
- PR #564 branch not used for this deliverable.

---

## Browser verification (2026-10-28, production **current** image `3d21491f`)

Playwright `e2e/dasqua-brand-plp-smoke.spec.ts` against `https://www.karzartools.com`:

- **`/brands/dasqua` → 404** (expected — documents smoke trap).
- **Encoded brand hub page 2:** HTTP 200, pagination shows **614** products, but **no visible `/product/` links** in the DOM snapshot (image-filter bug still live).
- **Conclusion:** PR #562 image deploy is still required for visible PLP cards; the first rollout failed earlier on **wrong URL**, not because the new image was bad.

After hotfix deploy, re-run Playwright — expect ≥10 visible `a[href^="/product/"]` on `/catalog?brand=4&page=2`.


1. **Owner explicit `KARZAR_OWNER_AUTHORIZED_SHOP_DEPLOY=1`** before VPS swap.
2. Optional: run `verify-shop-dasqua-smoke.sh` against a **non-production** port (e.g. `SHOP_BASE=http://127.0.0.1:13000`) after `docker run` on an alternate port in staging — not executed here.

---

## Expected behavior after deploy

- DASQUA catalog pages show **full API page size** (20 per page per `CATALOG_PAGE_SIZE`) including rows without images (**ProductPlaceholder**).
- Pagination totals remain tied to API **`meta.total_count`** (~614 for `brand_id=4` at time of attestation).
