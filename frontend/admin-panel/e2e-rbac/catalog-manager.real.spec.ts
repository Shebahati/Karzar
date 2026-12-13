import { expect, test } from "@playwright/test";

const API = "http://127.0.0.1:8000/api/v1";
const CATALOG = API + "/admin/catalog-content";
const STAFF = {
  phone_number: "09127773494",
  full_name: "RBAC CI Staff",
  password: "CI-only-staff-password-123!",
};

test("real staff lifecycle, content editing and restricted access", async ({ page, playwright }) => {
  const admin = await playwright.request.newContext();
  try {
    const login = await admin.post(API + "/auth/login", {
      form: { username: "09127773495", password: "CI-only-admin-password-123!" },
    });
    expect(login.status(), "synthetic super-admin login").toBe(200);
    const adminHeaders = { Authorization: "Bearer " + (await login.json()).access_token };
    async function stepUp() {
      const response = await admin.post(API + "/auth/verify-pin", {
        headers: adminHeaders,
        data: { pin: "93827461" },
      });
      expect(response.status(), "real step-up authentication").toBe(200);
      return { ...adminHeaders, "X-Step-Up-Token": (await response.json()).secure_token };
    }

    const created = await admin.post(API + "/users/catalog-managers", {
      headers: await stepUp(),
      data: STAFF,
    });
    expect(created.status()).toBe(201);
    const account = await created.json();
    expect(account).toMatchObject({ role: "catalog_manager", is_active: false });

    async function setActive(active: boolean) {
      const response = await admin.patch(API + "/users/catalog-managers/" + account.id, {
        headers: await stepUp(),
        data: { is_active: active },
      });
      expect(response.status()).toBe(200);
      expect(await response.json()).toMatchObject({ is_active: active });
    }

    const inactiveLogin = await page.request.post(API + "/auth/login", {
      form: { username: STAFF.phone_number, password: STAFF.password },
    });
    expect(inactiveLogin.status()).toBe(403);
    await setActive(true);

    // Refuse browser network traffic outside the two disposable loopback servers.
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      return url.hostname === "127.0.0.1" && ["3001", "8000"].includes(url.port)
        ? route.continue()
        : route.abort();
    });

    await page.goto("/login?next=%2Forders");
    await page.locator("#phone").fill(STAFF.phone_number);
    await page.locator("#password").fill(STAFF.password);
    const loginResponse = page.waitForResponse((response) =>
      response.url() === API + "/auth/login" && response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "ورود", exact: true }).click();
    const staffLogin = await loginResponse;
    expect(staffLogin.status()).toBe(200);
    const tokens = await staffLogin.json();
    const headers = { Authorization: "Bearer " + tokens.access_token };
    await expect(page).toHaveURL(/\/catalog-workspace$/, { timeout: 60_000 });
    await expect(page.getByRole("heading", { name: "داشبورد کاتالوگ" })).toBeVisible();
    await expect(page.getByText("کل محصولات حذف‌نشده", { exact: true })).toBeVisible();

    const nav = page.getByRole("navigation", { name: "منوی مدیریت کاتالوگ" });
    await expect(nav.getByRole("link")).toHaveCount(3);
    expect(await nav.getByRole("link").evaluateAll((links) => links.map((link) => link.getAttribute("href"))))
      .toEqual(["/catalog-workspace", "/catalog-workspace/products", "/catalog-workspace/articles"]);

    await nav.getByRole("link", { name: "محصولات", exact: true }).click();
    const productLink = page.getByRole("link", { name: "RBAC CI test product", exact: true });
    await expect(productLink).toBeVisible();
    const href = await productLink.getAttribute("href");
    expect(href).toMatch(/^\/catalog-workspace\/products\/\d+$/);
    const productId = href!.split("/").pop();
    const productUrl = CATALOG + "/products/" + productId;
    const before = await page.request.get(productUrl, { headers });
    expect(before.status()).toBe(200);
    const original = await before.json();
    expect(original.public_price).not.toBeNull();
    for (const key of ["base_price", "original_price", "stock_quantity", "specifications"]) {
      expect(original).not.toHaveProperty(key);
    }

    await productLink.click();
    await expect(page.getByRole("heading", { name: "RBAC CI test product", exact: true })).toBeVisible();
    const description = page.getByRole("textbox", { name: "توضیحات", exact: true });
    await expect(description).toHaveValue("Original synthetic description");
    await description.fill("Edited in real Chromium");
    await page.getByRole("button", { name: "ذخیره محتوا" }).click();
    await expect(page.getByText("تغییرات محتوا ذخیره شد.", { exact: true })).toBeVisible();

    const after = await page.request.get(productUrl, { headers });
    expect(after.status()).toBe(200);
    expect(await after.json()).toMatchObject({
      description: "Edited in real Chromium",
      public_price: original.public_price,
    });
    expect((await page.request.patch(productUrl, { headers, data: { base_price: 1 } })).status()).toBe(422);
    expect((await page.request.put(API + "/products/" + productId, {
      headers, data: { base_price: 1 },
    })).status()).toBe(403);

    await nav.getByRole("link", { name: "پیش‌نویس مقالات" }).click();
    await expect(page.getByRole("heading", { name: "پیش‌نویس مقالات" })).toBeVisible();
    await page.getByRole("button", { name: "پیش‌نویس جدید" }).click();
    await page.getByLabel("نامک مقاله").fill("rbac-ci-draft");
    await page.getByLabel("عنوان مقاله").fill("RBAC CI draft");
    await page.getByLabel("خلاصه مقاله").fill("Synthetic article for the isolated rehearsal.");
    await page.getByRole("button", { name: "افزودن پاراگراف" }).click();
    await page.getByLabel("متن بخش 1").fill("Only an unpublished draft.");
    await page.getByRole("button", { name: "ذخیره پیش‌نویس" }).click();
    await expect(page.getByText("پیش‌نویس ذخیره شد.", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "بازگشت به فهرست" }).click();
    await expect(page.getByRole("button", { name: "RBAC CI draft" })).toBeVisible();

    for (const path of [
      "/orders", "/orders/me", "/abandoned-carts", "/products/statistics",
      "/hesabfa/sales-summary", "/users", "/payments/capabilities",
      "/admin/catalog-content/categories", "/admin/catalog-content/technical-properties",
      "/admin/catalog-content/products/" + productId + "/asserted-facts",
      "/cms/contact-submissions",
    ]) {
      expect((await page.request.get(API + path, { headers })).status(), path).toBe(403);
    }

    for (const path of ["/orders", "/abandoned-carts", "/finance", "/categories", "/knowledge"]) {
      await page.goto(path);
      await expect(page).toHaveURL(/\/catalog-workspace$/, { timeout: 60_000 });
      await expect(nav).toBeVisible();
    }

    await setActive(false);
    expect([401, 403]).toContain((await page.request.get(API + "/auth/me", { headers })).status());
    await page.goto("/catalog-workspace");
    await expect(page).toHaveURL(/\/login(?:\?|$)/, { timeout: 60_000 });
    await expect(page.locator("#phone")).toBeVisible();
  } finally {
    await admin.dispose();
  }
});
