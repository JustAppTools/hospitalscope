import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("horizontal research navigation preserves deep links and supports keyboard disclosure", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("./#financial-operational-explorer?ccn=450024");
  await expect(
    page.getByRole("heading", { name: "Provider financial profile · 450024" }),
  ).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await expect(nav.getByRole("link", { name: "Finance" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  const positions = await nav
    .getByRole("link")
    .evaluateAll((links) =>
      links.map((link) => link.getBoundingClientRect().top),
    );
  expect(new Set(positions).size).toBe(1);
  const research = nav.getByText("Research & Methods", { exact: true });
  await research.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(nav.getByRole("link", { name: "Data Sources" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(research).toBeFocused();
  await expect(nav.getByRole("link", { name: "Data Sources" })).toBeHidden();
  const axe = await new AxeBuilder({ page })
    .include(".research-header")
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(axe.violations).toEqual([]);
});

test("mobile disclosure has no page overflow and the atlas keeps its geographic list in wide mode", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 780 });
  await page.goto("./#overview");
  const menu = page.getByRole("button", { name: "Open navigation" });
  const brand = page.getByRole("link", {
    name: "HospitalScope Access & Resilience Intelligence",
  });
  const mark = await brand.boundingBox();
  const button = await menu.boundingBox();
  expect(mark!.x + mark!.width).toBeLessThan(button!.x);
  await menu.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Overview" }),
  ).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320,
  );
  await page.setViewportSize({ width: 1024, height: 850 });
  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("link", { name: "Population" })
    .click();
  const wider = page.getByRole("button", { name: "Wide map" });
  await wider.click();
  await expect(wider).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("searchbox")).toBeVisible();
});
