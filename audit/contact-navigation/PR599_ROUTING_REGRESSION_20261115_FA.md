# Karzar — Contact navigation regression after PR #599 (2026-11-15)

## Evidence from live Production

Owner reports that contact-page navigation still does not work after a successful deployment of merge commit `875a317502c346dc973b76b9d88af09837a9cb5a`. The read-only source and HTML inspection show:

- `/contact` returned HTTP 200 and contained the same `href` as the deployed source:
  `https://neshan.org/maps#/dir/currentLocation/35.687073995675725,51.404335992844516`.
- Original Neshan place link remains `https://nshn.ir/71_bvEA-_xO63F`.
- Owner-confirmed location: latitude `35.687073995675725`, longitude `51.404335992844516`.
- Neshan iframe and place ID `711a38050ef9c20948d8dc88589869e0` are unchanged.
- A 200 response from the contact page or general Storefront Smoke does **not** demonstrate that a third-party route deep link works.

## Findings and decision

The deployed `maps#/dir/currentLocation/...` link is **not verified as a supported stable cross-platform Neshan web directions contract**. Multiple Neshan deeplink implementations acknowledge differences between native-app links and browser fallbacks. One implementation explicitly warns that the `nshn.ir` web redirect strips route parameters. No browser-specific direct-routing success is claimed.

Instead of swapping in another speculative deep link, expose two distinct, honestly labelled actions:

1. **مسیریابی مستقیم** — use Google's documented cross-platform directions URL with `api=1`, store coordinates as `destination`, `travelmode=driving`, `dir_action=navigate`. If device location is unavailable, Google may prompt for a starting point.
2. **مشاهده در نشان** — open the exact owner-confirmed place share link, then select the route function in Neshan.

This degrades gracefully: users without Google Maps access can still use Neshan's verified pin. The pin URL is **not** described as one-click routing. The existing interactive Neshan iframe and JSON-LD identity are unchanged.

## Reference links

- Google official Maps URLs: https://developers.google.com/maps/documentation/urls/get-started
- Google docs for directions and optional origin: https://developers.google.com/maps/architecture/maps-url
- Neshan deeplink implementation caveats: https://github.com/DeeplinkX/DeeplinkX/blob/master/doc/apps/neshan.md

## Regression tests added

`frontend/Storefront/src/lib/__tests__/store-location-directions.test.ts`:

- Guard against reintroduction of the broken hash route
- Confirm that the Neshan action references the owner-approved place URL
- Parse the Google directions URL and verify exact lat/lng, `api=1`, driving mode, navigation request and omitted origin
- Verify that original iframe coordinates were not changed

## Local gates — operator workstation (no GitHub Actions)

On a clean worktree for this branch, run:

```bash
cd frontend/Storefront
npm ci --prefer-offline --no-audit --no-fund
npx vitest run src/lib/__tests__/store-location-directions.test.ts
npm run typecheck
npx eslint src/components/contact/contact-view.tsx src/components/contact/neshan-directions-button.tsx src/lib/store-location.ts src/lib/__tests__/store-location-directions.test.ts
```

**Required acceptance:** inspect `/contact` on real Android/iOS and desktop, click both external links, verify the destination coordinates and that Google Maps opens a usable route/route preview. For Neshan the expected flow is **pin opens, user selects Route**; no automatic turn-by-turn Neshan guarantee. Repeat smoke tests when a candidate image is built.

**Safety:** This is a code PR only. **NO DB changes, NO admin/backend changes, NO deployment, NO automatic merge.** Previous validated Production version `875a3175` remains running until owner reviews and authorizes another release.

## Correction from owner — wrong business destination (2026-11-15)

**Critical new evidence:** The coordinates previously taken from the Neshan iframe, `35.687073995675725,51.404335992844516`, route Google Maps near the separate business **Abzar moghiim (ابزار مقیم)**. The owner supplied a second Google Maps listing explicitly identifying **KarZar Tools**. Its map listing provides:

- Business: `KarZar Tools`, Tehran, Imam Khomeini St
- Corrected owner-confirmed business coordinates: **`35.6873,51.40428`**
- Google Maps listing feature identifier (NOT a Maps URLs API `destination_place_id`): `0x3f8e01002501921b:0xf1af8e0b47b31b9f`
- Google Maps listing semantic ID from user URL: `/g/11ntgsmq22`

**Safeguard:** The original owner link embeds a particular user's starting location and route. Never copy that complete routing URL into public storefront navigation; instead use the officially documented `maps/dir/?api=1&destination=35.6873%2C51.40428&travelmode=driving&dir_action=navigate`, with NO fixed origin. This uses the explicitly confirmed business coordinates.

`STORE_GEO` now represents the actual KarZar Tools listing and also updates storefront LocalBusiness JSON-LD geocoordinates. The Neshan embed has a **separate** `STORE_NESHAN_EMBED_GEO` constant for the originally supplied URL: its pin may not coincide with the corrected Google listing, so we have NOT quietly rewritten the iframe, the Neshan place ID or the owner-provided Neshan share URL. An owner-confirmed corrected Neshan place share/iframe is needed before asserting Neshan's pin is the same exact shop.

The regression tests pin **both** the corrected Google coordinates and the historical Neshan iframe coordinates, forbidding their accidental conflation. An additional `json-ld.test.ts` expectation was updated to verify the corrected business geometry.

**Release gate:** Rebuild any Docker image from the NEW SHA after these corrections. The previous local package `KARZAR_STOREFRONT_600_7eb4394a` is **STALE / DO NOT DEPLOY** because it contains the wrong Google destination. The full Vitest, TypeScript, ESLint, build and candidate browser checks have NOT been executed for this corrected revision.

## Owner-requested final refinements — 2026-11-15

1. Remove the instruction paragraph below the map entirely.
2. Set exactly these two visible button labels: **«مسیریابی با گوگل‌مپ»** and **«مسیریابی با نشان»**.
3. **Block the raw-coordinate Google Maps URL even at 35.6873/51.40428**: the owner reports it still resolves to a neighboring business instead of the registered KarZar Tools listing. Use the business-specific Google Maps directions link instead.

### Correct business identity and URL contract

Business feature ID from the **owner-supplied KarZar Tools listing**, NOT the neighboring store:
`0x3f8e01002501921b:0xf1af8e0b47b31b9f`

Wrong neighboring business (Abzar moghiim) feature ID from owner's first URL:
`0x3f8e0122412edbb1:0x3c771d9d3cae8977`

Google Places API's `googleMapsLinks.directionsUri` example uses exactly this business-feature-based form:

```
https://www.google.com/maps/dir//''/data=!4m7!4m6!1m1!4e2!1m2!1m1!1s<FEATURE_ID>!3e0
```

We substitute ONLY the exact owner-provided KarZar Tools feature ID. Do NOT copy the original browser URL's embedded user-origin or route and do NOT reinterpret the `0x...:0x...` feature ID as an API `destination_place_id` (which requires a different ID format).

**Reference:** https://developers.google.com/maps/documentation/places/web-service/maps-links — `googleMapsLinks.directionsUri` business-specific directions example.

Neshan's URL still points to the owner's previously shared place. **The action labelled «مسیریابی با نشان» opens that place; the user may need to choose the Route action inside Neshan.** There is no supported one-click cross-platform Neshan route URI established here. The visible instruction paragraph was intentionally deleted per owner request.

### Release quarantine / proof requirements

- **DO NOT deploy** `KARZAR_STOREFRONT_600_7eb4394a` or the 7ab... follow-up revision; both use raw Google coordinates and risk reaching Abzar moghiim.
- New tests check business-feature identifier, exclude the neighboring business identifier, and prohibit raw destination coordinates.
- Needs: Vitest 5 new navigation tests + existing JSON-LD tests, TypeScript, lint, docker build, exact-source manual browser click checks. These checks have NOT yet run for this revision.
- This correction is code-only, Draft PR #600. Live Production stays at `875a3175` until proper release gates and owner authorization.
