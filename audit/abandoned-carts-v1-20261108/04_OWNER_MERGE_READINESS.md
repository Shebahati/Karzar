# PR #587 — Owner merge readiness (Abandoned Carts V1)

| Field | Value |
|-------|--------|
| PR | https://github.com/Shebahati/Karzar/pull/587 |
| Branch | `fix/abandoned-carts-v1` |
| Attested HEAD | `ddd6b6165b1970151705fe6f5f3116b48fec4748` |
| Base | `64d748733cbdf3f5fedd6b370015bf791bf8ebf9` |
| Draft | yes until Owner undrafts |

## Acceptance (Owner FIX 1–4)
- Expandable full product list with SKU + manufacturer code
- Newest-first ordering with `cart_id DESC` tie-breaker
- Guest privacy; no misleading edit links for missing products
- `cart_value_is_complete` for partial valuations
- Backend + Admin vitest coverage

## Post-merge deploy
See `03_RELEASE_AND_ROLLBACK.md` — coordinated API + Admin; preserve production flags.

**No production mutation in this PR.**
