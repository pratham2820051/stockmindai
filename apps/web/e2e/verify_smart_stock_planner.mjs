import { chromium } from "playwright";

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:5173";

async function run() {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));

  await page.goto(`${BASE_URL}/login?role=seller`, { waitUntil: "networkidle" });
  await page.fill('input[type="email"]', "seller@stockmind.ai");
  await page.fill('input[type="password"]', "Seller@123");
  await page.click('button[type="submit"]');
  await page.waitForURL("**/seller**", { timeout: 15000 });

  await page.goto(`${BASE_URL}/seller/recommendations`, { waitUntil: "networkidle" });
  await page.waitForSelector('h1:has-text("Smart Stock Planner")', { timeout: 10000 });

  // 1. Live Product Data mode is default
  await page.waitForSelector('text=Which product do you want to plan stock for?', { timeout: 10000 });
  await page.waitForSelector('text=Units Sold — Last 7 Days', { timeout: 10000 });
  await page.waitForSelector('text=Expected Sales — Next 7 Days', { timeout: 10000 });
  await page.waitForSelector('text=How was this calculated?', { timeout: 10000 });

  // 2. Click a different product row in the table -> updates selected product above
  const secondRow = page.locator("tbody tr").nth(1);
  const secondRowSku = (await secondRow.locator("td").first().innerText()).split("\n")[1]?.trim();
  await secondRow.click();
  if (secondRowSku) {
    await page.waitForSelector(`text=${secondRowSku}`, { timeout: 8000 });
  }

  // 3. Switch to What-If Simulator mode -> verify 120 / 45 / 10 -> 65 and Check My Calculation
  await page.click('button[role="tab"]:has-text("What-If Simulator")');
  await page.waitForSelector('text=Hypothetical Scenario', { timeout: 5000 });
  await page.waitForSelector('text=Order 65 New Units', { timeout: 5000 });
  await page.fill("#expected-sales-input", "150");
  await page.waitForSelector('text=Order 95 New Units', { timeout: 5000 });
  await page.click('button:has-text("Check My Calculation")');
  await page.waitForSelector('text=Verified with StockMind backend: Order 95 new units.', { timeout: 10000 });

  // 4. Mobile layout check
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(400);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2);
  if (overflow) throw new Error("Horizontal overflow on mobile!");

  if (errors.length) throw new Error(`Page errors: ${errors.join("; ")}`);
  console.log("E2E_SMART_STOCK_PLANNER_PASSED");
  await browser.close();
}

run().catch((err) => {
  console.error("E2E_FAILED:", err);
  process.exit(1);
});
