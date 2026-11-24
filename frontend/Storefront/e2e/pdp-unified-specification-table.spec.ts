import { expect, test } from "@playwright/test";
for (const viewport of [{width:320,height:720},{width:390,height:844},{width:1440,height:900}]) {
  test("one responsive specification table at width " + viewport.width, async ({page}) => {
    await page.addInitScript(() => sessionStorage.setItem("karzar-splash-seen","1"));
    await page.setViewportSize(viewport);
    await page.goto("/product/1",{waitUntil:"domcontentloaded",timeout:120000});
    await expect(page.getByRole("heading",{level:1,name:/دریل چکشی بوش/i})).toBeVisible({timeout:30000});
    const table = page.getByRole("table",{name:"مشخصات فنی ابزار"});
    await expect(table).toHaveCount(1);
    await expect(table.getByRole("rowheader",{name:"توان موتور",exact:true})).toBeVisible();
    await expect(table.getByRole("rowheader",{name:"طول",exact:true})).toBeVisible();
    await expect(table.getByRole("rowheader",{name:"قابلیت ضربه",exact:true})).toBeVisible();
    await expect(table.getByRole("rowheader",{name:"چراغ LED",exact:true})).toHaveCount(0);
    await expect(page.locator('section[aria-labelledby="pdp-specs-heading"] [role="tab"]')).toHaveCount(0);
    await table.scrollIntoViewIfNeeded();
    const bounds = await table.boundingBox();
    expect(bounds).not.toBeNull();
    expect(bounds!.x).toBeGreaterThanOrEqual(-1);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(viewport.width + 1);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
    await test.info().attach("spec-table-"+viewport.width,{body:await table.screenshot(),contentType:"image/png"});
  });
}
