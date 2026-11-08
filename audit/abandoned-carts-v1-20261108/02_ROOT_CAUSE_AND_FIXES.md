# Root cause and corrections

## Bug A — Lifetime paid-order exclusion
**Was:** `user_id NOT IN (SELECT users with any paid purchase order)`  
**Fix:** Removed. Returning customers with new carts qualify.

## Bug B — Parent `updated_at`
**Was:** `CartItem` mutations did not update `Cart.updated_at` (SQLAlchemy `onupdate` only on cart row UPDATE).  
**Fix:** `touch_cart_activity()` on add/update/remove/clear/merge in `cart_persistence.py`.

## Bug C — Guest coverage
**Was:** `Cart.user_id IS NOT NULL` only.  
**Fix:** Include guest carts; API returns `is_guest=true`, display name `مهمان ناشناس`; no `guest_token` in API.

## Bug D — Pagination / ordering
**Was:** `ORDER BY updated_at ASC`, join `COUNT DISTINCT`, post-filter dropped rows vs total.  
**Fix:** `EXISTS` non-empty filter, `COUNT(*)` on carts, `ORDER BY updated_at DESC, id DESC`.

## Bug E — Valuation
**Fix:** Decimal sum of active catalog `base_price × qty`; `cart_value_is_estimate=true`; per-line availability flags.

## Admin UI (FIX 1–3)
Expandable full item list, estimates, thumbnails when available, server pagination + inactivity filter, newest cart first.

## Out of scope
SMS recovery, discounts, marketing automation.
