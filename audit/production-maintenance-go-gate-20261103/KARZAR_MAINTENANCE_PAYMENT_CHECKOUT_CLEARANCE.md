# KARZAR_MAINTENANCE_PAYMENT_CHECKOUT_CLEARANCE

**Status:** `READY_FOR_OWNER_MAINTENANCE_AUTHORIZATION`  
**Mode:** read-only (no migration, deploy, restart, nginx reload, `.env`, DB writes, payment mutation)

---

## Task A — Live Storefront (P574 / pre-attribution API)

### Container & image

| Field | Value |
|--------|--------|
| Container name | `karzar_shop` |
| Container ID | `ab4ddc17fbe2b8779ab87e75125d949a668cdf87f68171444b0f5437c0c828f6` |
| Image tag | `karzar-shop:sha-b1f28fed4159af1a4c9d05fa6882d98c7f91067c` |
| Image ID | `sha256:10f67ed45b635a154decd65ea337bafa728cd6ebd30e5ca740d9bf1d9658ce0a` |
| Source SHA | `b1f28fed4159af1a4c9d05fa6882d98c7f91067c` |
| Container created (UTC) | `2026-11-03T13:02:56Z` |
| Image created (UTC) | `2026-11-03T12:59:47Z` |

### API compatibility (live `lathe_api`)

- `CheckoutRequest` includes **`acquisition` field:** **no** (`acquisition_in_checkout False`)

### Compiled JavaScript (isolated `--network none` scan)

- Baked config: **`CHECKOUT_SEND_ACQUISITION:!1`** (false)
- Checkout submit path: **`if(!O.f.CHECKOUT_SEND_ACQUISITION)return{}`** → **`acquisition` omitted** from POST body
- Validator map still references `acquisition` for error labels only (not sent when flag false)

### `verify-storefront-checkout-in-image.mjs`

- Path: `audit/production-maintenance-go-gate-20261103/verify-storefront-checkout-in-image.mjs`
- Result on live image: **`STOREFRONT_CHECKOUT_ACQUISITION_OMIT=OK`**

### Runtime logs since recreation (~45m)

- Next.js 16.4.3 startup only; **no checkout/acquisition error bursts** in tail

**`STOREFRONT_P574_COMPATIBILITY=PASS`**

---

## Task B — Payment census classification

### Summary counts

| Metric | Value | Interpretation |
|--------|------:|----------------|
| **HISTORICAL_VERIFYING_COUNT** | **12** | `verifying` txns on orders already **`paid` or `refunded`** — ledger rows, not open checkout |
| **ACTIVE_VERIFYING_ORDERS** | **1** | `verifying` txn on order **not** `paid`/`refunded` (order **32**) |
| **OVERDUE_VERIFYING_ORDERS** | **0** | No `payment_next_verify_at <= now()` on non-terminal orders |
| **RECONCILIATION_CASES** | **1** | Order **32** (see below) |
| **pending_payment orders** | **0** | No open checkout awaiting payment |

### `verifying` transactions by linked order state (aggregate)

| Txn status | Order payment_status | Order status | Count |
|------------|---------------------|--------------|------:|
| verifying | paid | delivered / paid / processing / shipped | 5 |
| verifying | refunded | cancelled | 6 |
| verifying | reconciliation_required | cancelled | 1 |

**Age:** all 13 verifying txns are **older than 24h** (none in `lt_1h` bucket; spread up to **>7d**).

### Reconciliation case (order **32** — no PII)

| Field | Value |
|--------|--------|
| Order payment_status | `reconciliation_required` |
| Order status | `cancelled` |
| `payment_next_verify_at` | null (no outstanding scheduled retry) |
| Transaction statuses on same order | `callback_received`, `initiated`, `reconciliation_required`, **`verifying`** |
| Same payment attempt? | **Yes** — multiple txn rows on one order; terminal order state **cancelled** with recon flag |

### Contradictions / ledger vs order

- **12× `verifying` txn + `paid` order:** historical inconsistency (txn status not advanced to `verified`); **not** active SEP work — orders already fulfilled/settled.
- **6× `verifying` + `refunded`:** historical, cancelled/refunded path.
- **1× active recon cluster (order 32):** pre-existing recon + verifying txn on **cancelled** order; **no** pending_payment pipeline.

### Real pending SEP verification?

- **No** orders in `pending_payment`.
- **No** overdue `payment_next_verify_at`.
- **No** SEP `failed`/`reconciliation_required` txns in last **24h** (`gateway=sep` filter).
- **13 `verifying` txns** do **not** indicate 13 in-flight customer payments.

**`PAYMENT_CONTINUITY_RISK=LOW`** for maintenance window (freeze new init; SEP callback/verify paths preserved). **Owner awareness:** reconcile or document order **32** during/after window; do not auto-retry in this task.

---

## Task C — Pre-execution gates (read-only)

| Gate | Result |
|------|--------|
| Release image on VPS | `sha256:118527e0807a526a8bbd94326fca82a4ee58b79558ecfdb8dbbd907808f2a2b6` ✓ |
| Live Alembic | `d2e3f4a5b6c7` ✓ |
| Checkout enabled | `purchase_checkout_enabled: true` ✓ |
| Deploy freeze | `KARZAR_DEPLOY_FREEZE=true` ✓ |
| T0 backup | **Not taken** (deferred to authorized maintenance window) |
| ParsPack isolated restore evidence | **PENDING** (external Owner gate; no restore to live VPS) |

---

## Owner maintenance authorization

Proceed to **maintenance window planning** when:

1. Written Owner authorization for steps 3–12 (prior GO gate).  
2. ParsPack/offsite restore gate closed or explicitly waived.  
3. Accept **1** historical recon case (order 32) and **12** historical verifying ledger rows.  
4. T0 backup at window open.  

**Not authorized by this document:** migration, API recreate, nginx freeze reload, or payment mutations.

---

## Safety

No migration, deployment, container restart, nginx reload, `.env` edit, live DB write, checkout freeze activation, or payment retry/refund/reconcile.
