# Karzar hero dock overlap — read-only geometry audit

**Branch:** fix/hero-dock-geometry-audit-20261112

## Goal

Measure where the six category-orb icons (including oversized artwork extending beyond the circles) begin to cover hero photographs. Do not assume a 10% or 20% zoom-out is needed until inspecting the measured geometry.

## Scope and protections

- This commit **only adds** \`e2e/hero-dock-geometry.audit.spec.ts\`.
- No CSS, campaign assets, hero JSON, DB, API, production config, deployment script, or main branch changed.
- No GitHub Actions are needed. All runs are local.
- No production URL is visited. The existing Playwright configuration starts localhost with \`NEXT_PUBLIC_USE_MOCK=true\`.
- Visual inspection of photographed tools is required; image pixels have no DOM rectangles, so a screenshot is not automatically proof of subject clearance.

## Run from a separate local worktree (Ubuntu)

Paste this block in the terminal on the user's Ubuntu laptop:

\`\`\`bash
set -euo pipefail
REPO="$HOME/Projects/Karzar"
BRANCH="fix/hero-dock-geometry-audit-20261112"
WT="$HOME/Projects/Karzar-worktrees/hero-dock-geometry-audit-20261112"

git -C "$REPO" rev-parse --is-inside-work-tree
git -C "$REPO" fetch origin "$BRANCH"

if [ ! -d "$WT" ]; then
  git -C "$REPO" worktree add -b "$BRANCH" "$WT" "origin/$BRANCH"
fi

cd "$WT/frontend/Storefront"
if [ ! -d node_modules ]; then
  npm ci
fi
npx playwright install chromium
npx playwright test e2e/hero-dock-geometry.audit.spec.ts --project=chromium --reporter=html
\`\`\`

If the local branch already exists, use \`git worktree add "$WT" "$BRANCH"\` rather than \`-b\` again.

## Screenshots and measurements

The test covers all H01–H05 in:

- 390×844 (phone; separate image/copy, no overlay dock)
- 820×1180 (compact tablet)
- 1024×768, 1366×768, 1440×900, 1920×1080 (desktop)
- 2560×1080 (ultrawide)

For each viewport/slide:

1. Checks that the decoded hero image exists and uses \`object-fit: cover\`.
2. Measures the hero stage, copy column, dock navigation, and visible icon-image rectangles.
3. Computes how much source width/height the browser crops.
4. Adds a **red dashed line 30px above the topmost category art** plus a translucent shaded keep-out area, for screenshot analysis.
5. Attaches the annotated screenshot and JSON geometry to the Playwright report.

Open the local report after the test:

\`\`\`bash
npx playwright show-report
\`\`\`

**Important**: On smaller screens the compact hero moves copy *below* the artwork; category dock is intentionally absent. The red line is not shown there.

## Decision gate

**First determine the real cause of obscured subjects**:

- If moving only the dock downward by up to its previous 20px lift creates adequate clearance *without colliding with header, viewport edge, or browser navigation*, prefer a separate minimal dock-only change.
- Otherwise consider a per-slide **focal point adjustment** if the photograph has enough internal margin.
- Only if neither is sufficient, request Gemini to extend the original scene and make the subject **at most ~10% smaller initially**. Recompose to the exact required crop geometry, never apply \`transform: scale(0.9)\` to an edge-to-edge image.
- Keep H01/H02 Gemini replacements separate from this audit; no image paths are switched in this branch.

All proposed changes need a follow-up test and owner approval before merge or production deployment.
