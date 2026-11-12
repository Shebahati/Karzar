import { expect, test } from "@playwright/test";

/**
 * READ-ONLY VISUAL AUDIT.
 *
 * Captures the real storefront hero and the visible top edge of the
 * category dock, including oversized category artwork protruding out of
 * circular icon containers. It does not change product data or the layout.
 *
 * Important: the browser cannot identify the silhouette of a tool inside a
 * raster photograph from DOM geometry alone. Review the annotated screenshots
 * to decide if the photographed tools overlap the red 30px keep-out region.
 */

const HEROES = [
  { id: "H01", title: "تخفیف‌های ویژه‌ی کارزار" },
  { id: "H02", title: "ابزار اندازه‌گیری" },
  { id: "H03", title: "اینسرت و ابزارهای اینسرتی" },
  { id: "H04", title: "فرز انگشتی" },
  { id: "H05", title: "دستگاه‌های صنعتی" },
] as const;

const VIEWPORTS = [
  { label: "phone-390x844", width: 390, height: 844, compact: true },
  { label: "tablet-820x1180", width: 820, height: 1180, compact: true },
  { label: "desktop-1024x768", width: 1024, height: 768, compact: false },
  { label: "desktop-1366x768", width: 1366, height: 768, compact: false },
  { label: "desktop-1440x900", width: 1440, height: 900, compact: false },
  { label: "desktop-1920x1080", width: 1920, height: 1080, compact: false },
  { label: "wide-2560x1080", width: 2560, height: 1080, compact: false },
] as const;

const HERO_SELECTOR = 'section[aria-label="هیرو کارزار"]';
const ACTIVE_SELECTOR = '[data-testid="campaign-hero-active-slide"]';
const ANNOTATION_ID = "hero-dock-audit-boundary";

for (const viewport of VIEWPORTS) {
  test("hero dock visual geometry: " + viewport.label, async ({ page }, testInfo) => {
    test.setTimeout(180_000);
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/", { waitUntil: "domcontentloaded" });

    const heroSection = page.locator(HERO_SELECTOR);
    await expect(heroSection).toBeVisible({ timeout: 30_000 });
    await heroSection.hover();

    for (let index = 0; index < HEROES.length; index++) {
      const expected = HEROES[index]!;
      const active = heroSection.locator(ACTIVE_SELECTOR).last();

      await expect(active).toContainText(expected.title, { timeout: 20_000 });

      const photo = active.locator(
        '[data-testid="campaign-hero-fullbleed"] img, ' +
        '[data-testid="campaign-hero-compact-media"] img',
      ).first();

      await expect(photo).toBeVisible({ timeout: 20_000 });
      await expect.poll(
        () => photo.evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0),
        { timeout: 25_000 },
      ).toBe(true);

      const geometry = await page.evaluate((slideId) => {
        const root = document.querySelector<HTMLElement>(
          'section[aria-label="هیرو کارزار"]',
        );
        const activeSlides = root?.querySelectorAll<HTMLElement>(
          '[data-testid="campaign-hero-active-slide"]',
        );
        const current = activeSlides?.item(activeSlides.length - 1) ?? null;
        if (!root || !current) throw new Error("Missing active hero");

        const photo = current.querySelector<HTMLImageElement>(
          '[data-testid="campaign-hero-fullbleed"] img, ' +
          '[data-testid="campaign-hero-compact-media"] img',
        );
        if (!photo || !photo.complete || !photo.naturalWidth) {
          throw new Error("Missing decoded hero photo for " + slideId);
        }

        const dock = root.querySelector<HTMLElement>(
          'nav[aria-label="دسته‌های پاور هیرو"]',
        );
        const copy = current.querySelector<HTMLElement>(
          '[data-testid="campaign-hero-desktop-copy-column"]',
        );

        function rect(el: Element | null) {
          if (!el) return null;
          const r = el.getBoundingClientRect();
          return {
            x: Math.round(r.x),
            y: Math.round(r.y),
            top: Math.round(r.top),
            right: Math.round(r.right),
            bottom: Math.round(r.bottom),
            width: Math.round(r.width),
            height: Math.round(r.height),
          };
        }

        // DOM rectangles include transforms: the 2.62x overflow assets
        // can start substantially higher than the icon-circle or nav top.
        const dockArt = Array.from(dock?.querySelectorAll("img") ?? []).filter(
          (img) => {
            const r = img.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
          },
        );
        const dockVisualTop = dock
          ? Math.min(
              dock.getBoundingClientRect().top,
              ...dockArt.map((img) => img.getBoundingClientRect().top),
            )
          : null;
        const safeTop = dockVisualTop === null ? null : dockVisualTop - 30;

        const photoRect = photo.getBoundingClientRect();
        const scale = Math.max(
          photoRect.width / photo.naturalWidth,
          photoRect.height / photo.naturalHeight,
        );
        const visibleSourceWidth = photoRect.width / scale;
        const visibleSourceHeight = photoRect.height / scale;

        return {
          slideId,
          viewport: { width: innerWidth, height: innerHeight },
          photo: {
            src: photo.currentSrc || photo.src,
            naturalWidth: photo.naturalWidth,
            naturalHeight: photo.naturalHeight,
            objectFit: getComputedStyle(photo).objectFit,
            objectPosition: getComputedStyle(photo).objectPosition,
            rect: rect(photo),
            sourceCropWidthPercent: Math.round(
              10000 * (1 - visibleSourceWidth / photo.naturalWidth),
            ) / 100,
            sourceCropHeightPercent: Math.round(
              10000 * (1 - visibleSourceHeight / photo.naturalHeight),
            ) / 100,
          },
          stage: rect(root),
          copy: rect(copy),
          dock: rect(dock),
          dockArtworkTop: dockVisualTop === null ? null : Math.round(dockVisualTop),
          keepOutTop: safeTop === null ? null : Math.round(safeTop),
          dockImageCount: dockArt.length,
          notes: [
            "Keep photographed tools above keepOutTop when feasible.",
            "Tool silhouette cannot be inferred from the DOM; inspect screenshots.",
            "This audit does not modify the site's styling or production content.",
          ],
        };
      }, expected.id);

      expect(geometry.photo.objectFit).toBe("cover");
      expect(geometry.photo.naturalWidth).toBeGreaterThan(0);
      if (viewport.compact) {
        expect(geometry.dock).toBeNull();
      } else {
        expect(geometry.dock).not.toBeNull();
        expect(geometry.keepOutTop).not.toBeNull();
      }

      if (geometry.keepOutTop !== null) {
        await page.evaluate(
          ({ id, top }) => {
            const previous = document.getElementById(id);
            previous?.remove();
            const line = document.createElement("div");
            line.id = id;
            line.setAttribute("aria-hidden", "true");
            line.style.position = "fixed";
            line.style.left = "0";
            line.style.right = "0";
            line.style.top = Math.max(0, top) + "px";
            line.style.bottom = "0";
            line.style.zIndex = "2147483647";
            line.style.pointerEvents = "none";
            line.style.borderTop = "2px dashed #f43f5e";
            line.style.background = "rgba(244,63,94,0.10)";
            document.body.appendChild(line);
          },
          { id: ANNOTATION_ID, top: geometry.keepOutTop },
        );
      }

      const label = viewport.label + "-" + expected.id;
      const screenshotPath = testInfo.outputPath(label + ".png");
      await page.screenshot({
        path: screenshotPath,
        animations: "disabled",
        fullPage: false,
      });
      await testInfo.attach(label + "-screenshot", {
        path: screenshotPath,
        contentType: "image/png",
      });
      await testInfo.attach(label + "-geometry", {
        body: Buffer.from(JSON.stringify(geometry, null, 2)),
        contentType: "application/json",
      });

      await page.evaluate((id) => document.getElementById(id)?.remove(), ANNOTATION_ID);

      if (index < HEROES.length - 1) {
        await heroSection.getByRole("button", { name: "اسلاید بعدی" }).dispatchEvent("click");
      }
    }
  });
}
