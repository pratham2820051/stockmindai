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

  await page.goto(`${BASE_URL}/seller/pricing`, { waitUntil: "networkidle" });
  await page.waitForSelector('h1:has-text("Smart Price Advisor")', { timeout: 10000 });
  await page.waitForSelector('text=Which product would you like to price?', { timeout: 10000 });
  await page.waitForSelector('text=Current Selling Price', { timeout: 10000 });

  // Toggle Advanced Details
  await page.click('button:has-text("Advanced Details")');
  await page.waitForSelector('text=Current Gross Margin:', { timeout: 5000 });

  // Competitor Price Intelligence: verify free Google Shopping link + Paste Link + manual fallback
  await page.waitForSelector('text=How Much Are Similar Products Selling For?', { timeout: 10000 });
  const googleLink = page.locator('a:has-text("Open Google Shopping Results")');
  await googleLink.waitFor({ timeout: 10000 });
  const href = await googleLink.getAttribute("href");
  if (!href || !href.includes("google.com/search?tbm=shop")) {
    throw new Error(`Invalid Google Shopping link: ${href}`);
  }
  await page.waitForSelector('#paste-competitor-url', { timeout: 10000 });
  await page.click('button:has-text("Or Add Manually")');
  await page.fill('input[placeholder*="Fabindia Cotton"]', "Linen Resort Shirt Classic");
  await page.locator('input[placeholder*="https://www.amazon.in"]').last().fill("https://www.amazon.in/dp/B0E2ETEST");
  await page.fill('input[placeholder="1499"]', "1650");
  await page.click('button:has-text("Save Competitor Listing")');
  await page.waitForSelector('text=Linen Resort Shirt Classic', { timeout: 15000 });
  await page.locator('button[title="Confirm comparable match"]').first().click();
  await page.waitForSelector('text=Market Median Price', { timeout: 10000 });
  while ((await page.locator('button[title="Delete listing"]').count()) > 0) {
    await page.locator('button[title="Delete listing"]').first().click();
    await page.waitForTimeout(500);
  }

  // Test negative margin warning in simulator
  await page.fill("#new-selling-price", "100");
  await page.fill("#discount-pct", "0");
  await page.fill("#expected-units-sold", "30");
  await page.click('button:has-text("Calculate Estimated Profit")');
  await page.waitForSelector('text=Negative margin warning', { timeout: 10000 });

  // Test realistic price with 10% discount
  await page.fill("#new-selling-price", "1500");
  await page.fill("#discount-pct", "10");
  await page.fill("#expected-units-sold", "30");
  await page.click('button:has-text("Calculate Estimated Profit")');
  await page.waitForSelector('text=Final Selling Price', { timeout: 10000 });
  await page.waitForSelector('text=your estimated product revenue could be', { timeout: 5000 });

  // Verify Apply New Price requires confirmation dialog (and cancel without mutating)
  await page.click('button:has-text("Apply New Price")');
  await page.waitForSelector('#confirm-price-title:has-text("Confirm New Selling Price")', { timeout: 5000 });
  await page.click('button:has-text("Cancel")');
  await page.waitForSelector('#confirm-price-title', { state: "hidden", timeout: 5000 });

  // Expand table "Why?" and click "Try New Price" on second row
  await page.locator('button:has-text("Why?")').first().click();
  await page.waitForSelector('button:has-text("Show Advanced Details")', { timeout: 5000 });

  // Mobile layout check
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(400);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2);
  if (overflow) throw new Error("Horizontal overflow detected on mobile!");

  if (errors.length) throw new Error(`Page errors: ${errors.join("; ")}`);
  console.log("E2E_SMART_PRICE_ADVISOR_PASSED");
  await browser.close();
}

run().catch((err) => {
  console.error("E2E_FAILED:", err);
  process.exit(1);
});
