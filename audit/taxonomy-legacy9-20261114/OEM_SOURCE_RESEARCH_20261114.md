# PR #598 — OEM evidence extensions (2026-11-14)

**Research-only / no automated classification changes.** Snapshot references 2026-11-12. Existing SKU rows remain exactly as locked until product-level evidence is attached.

## Official CHUMPOWER sources

- Official model-family page: https://www.chumpowerchuck.com/en/products_sub_Drill-Chuck.html
- Official downloads index: https://www.chumpowerchuck.com/en/support_download.html
- OEM Chuck System catalogue: https://www.chumpower.com/UserFiles/down/D2019082200002_6503c83adba04_en.pdf

The manufacturer's **#123** is keyless taper-mount drill chuck; **#126** a titanium-collet keyless *arbor-type complete drill chuck*; **#127** a tool-shank type *complete drill chuck*. **#116** lists the key, and other model families cover wrench, adapters and collets. A model with an integrated taper/arbor is not necessarily a *standalone arbor*. This invalidates any mass rule assigning a whole CHUMPOWER family to `TOOL_DRILL_ARBOR` by the word "shank".

An OEM family classification alone is insufficient to resolve the 279 CHUMPOWER HOLD rows from the original census. The next evidence step must extract the exact `sku -> manufacturer's full order number -> OEM page/image -> tool vs accessory` crosswalk.

## Official SANOU sources

- Official K11 three-jaw self-centering series: https://en.sanouchuck.com/productshow.aspx?id=10
- Official K11 separated-jaw series: https://en.sanouchuck.com/productshow.aspx?id=7

K11 identifies a *lathe workholding chuck*. However, a marketplace SKU like `SO-13523` appearing with the title "K11-160 آچار" is an **accessory key** and not the entire K11 chuck. Do not classify "K11" alone as the product kind.

The 51 SANOU HOLD records in category 116 and three Q-series records in category 117 should not be bulk-moved solely from model prefixes. Category 117 already semantically fits four-jaw assemblies even when precise actuation mechanism remains uncertain; any reclassification to KEEP still requires an evidence review note.

## What this resolves

- Confirms the *technical distinction* between drill chuck, shank-type integrated chuck, standalone arbor, chuck key and lathe chuck.
- Provides official source URLs for a future exact-SKU crosswalk.
- **Does not authorize** any new MOVE nor remove the 367 HOLD / 262 HOLD_POLICY gates.

For each resolved HOLD, record the precise source URL/page, the original product name, matching full manufacturer model, a specific category destination, confidence and reviewer decision. Never populate `products.manufacturer_code` without the separate OEM identity contract.
