/**
 * e2e: the home page (/inicio) fits a phone.
 *
 * Every home block was laid out for desktop only: the hero's two-column
 * grid, the 4-up period cards, the 4-up operations row and the 12-column
 * stores table kept their widths at 390px and pushed the page sideways.
 *
 * Why e2e/mobile-topbar.spec.ts did not catch it: it measures
 * `document.documentElement.scrollWidth`, but the app scrolls inside
 * `<main class="main-content">` (overflow: auto), so the document never
 * grows. This spec measures `<main>` and each block's own box instead.
 *
 * Same real-server/real-Postgres pattern as e2e/home.spec.ts. Requires the
 * app running under DASHBOARD_LLM_PROVIDER=e2e-stub with `init-test-db.sh`
 * applied. See docs/skills/e2e-testing.md, D-041, D-044.
 */

import { test, expect, devices } from "@playwright/test";
import { execSync } from "child_process";
import * as path from "path";

function buildE2eDsn(): string {
  if (process.env.E2E_DATABASE_URL) return process.env.E2E_DATABASE_URL;
  if (process.env.POSTGRES_DSN) return process.env.POSTGRES_DSN;
  const host = process.env.POSTGRES_HOST ?? "localhost";
  const port = process.env.POSTGRES_PORT ?? "5432";
  const user = process.env.POSTGRES_USER ?? "postgres";
  const pass = process.env.POSTGRES_PASSWORD ?? "postgres";
  const db = process.env.POSTGRES_DB ?? "powershop_e2e";
  return `postgresql://${user}:${pass}@${host}:${port}/${db}`;
}

test.beforeAll(async () => {
  const dsn = buildE2eDsn();
  const scriptPath = path.resolve(__dirname, "fixtures/init-test-db.sh");
  execSync(`${scriptPath} "${dsn}"`, { stdio: "inherit" });
});

const BLOCKS = [
  "hero-today",
  "period-grid",
  "operations-section",
  "top-stores-table",
  "health-footer",
];

test.describe("home on a phone (iPhone 13 emulation, 390px)", () => {
  const { defaultBrowserType: _defaultBrowserType, ...iPhone13 } = devices["iPhone 13"];
  test.use({ ...iPhone13 });

  test("no home block is wider than the viewport", async ({ page }) => {
    await page.goto("/inicio");
    await expect(page.getByTestId("hero-today")).toBeVisible({ timeout: 30_000 });

    // <main> is the scroll container: if anything inside is too wide it
    // scrolls sideways here, not on the document.
    const mainOverflow = await page.evaluate(() => {
      const main = document.querySelector("main");
      return main ? main.scrollWidth - main.clientWidth : 0;
    });
    expect(mainOverflow).toBeLessThanOrEqual(1);

    const vw = await page.evaluate(() => document.documentElement.clientWidth);
    for (const id of BLOCKS) {
      // period-grid appears twice (sales and margin): check every instance.
      const boxes = await page.getByTestId(id).evaluateAll((els) =>
        els.map((el) => {
          const r = el.getBoundingClientRect();
          return { left: r.left, right: r.right };
        }),
      );
      expect(boxes.length, `${id} rendered`).toBeGreaterThan(0);
      for (const b of boxes) {
        expect(b.left, `${id} left edge`).toBeGreaterThanOrEqual(-1);
        expect(b.right, `${id} right edge`).toBeLessThanOrEqual(vw + 1);
      }
    }
  });

  test("hero stacks the number above the hourly chart", async ({ page }) => {
    await page.goto("/inicio");
    const hero = page.getByTestId("hero-today");
    await expect(hero).toBeVisible({ timeout: 30_000 });
    const cols = await hero.evaluate(
      (el) => getComputedStyle(el).gridTemplateColumns.split(" ").length,
    );
    expect(cols).toBe(1);
  });

  test("the stores table scrolls inside its card", async ({ page }) => {
    await page.goto("/inicio");
    const scroller = page.getByTestId("top-stores-scroll");
    await expect(scroller).toBeVisible({ timeout: 30_000 });
    const { overflowX, scrollable } = await scroller.evaluate((el) => ({
      overflowX: getComputedStyle(el).overflowX,
      scrollable: el.scrollWidth > el.clientWidth,
    }));
    expect(overflowX).toBe("auto");
    expect(scrollable).toBe(true);
  });
});
