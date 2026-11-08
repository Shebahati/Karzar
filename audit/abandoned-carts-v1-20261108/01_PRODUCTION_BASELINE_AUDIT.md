# Production baseline — abandoned carts (read-only)

**Host:** `srv5944957438`  
**PostgreSQL SID:** `7664189378775347234`  
**Database:** `karzar_staging`  
**Date:** 2026-11-08 (UTC)  
**Merge baseline:** `64d748733cbdf3f5fedd6b370015bf791bf8ebf9`

No writes. No PII exported (aggregate counts only).

| Metric | Count |
|--------|------:|
| Purchase carts (total) | 117 |
| Non-empty purchase carts | 59 |
| Registered non-empty | 14 |
| Guest non-empty | 45 |
| Inactive ≥24h (proposed logic) | 59 |
| Inactive ≥24h (legacy admin API logic) | 13 |
| Carts owned by users with any historical paid purchase (would be excluded by old rule) | 1 |
| Missing/deleted product lines | 0 |
| Invalid quantity lines (≤0) | 0 |

**Legacy vs proposed @ 24h:** Admin API under-counted by lifetime paid-order exclusion and by omitting guest carts.

**Cart–order conversion:** Schema has no `cart_id` on `orders`; abandonment cannot prove per-checkout conversion. Checkout clears purchase cart items; empty carts excluded by `EXISTS` line quantity &gt; 0.

**Activity timestamp:** Historical rows may have stale `carts.updated_at` if items changed before this fix; no backfill.
