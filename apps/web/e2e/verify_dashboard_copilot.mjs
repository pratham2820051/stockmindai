import { chromium } from "playwright";

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:5173";

async function run() {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const consoleErrors = [];
  page.on("pageerror", (err) => consoleErrors.push(err.message));

  // 1. Login as Seller
  await page.goto(`${BASE_URL}/login?role=seller`, { waitUntil: "networkidle" });
  await page.fill('input[type="email"]', "seller@stockmind.ai");
  await page.fill('input[type="password"]', "Seller@123");
  await page.click('button[type="submit"]');
  await page.waitForURL("**/seller**", { timeout: 15000 });

  // 2. Navigate to /seller/copilot -> Default state has NO visualization panel
  await page.goto(`${BASE_URL}/seller/copilot`, { waitUntil: "networkidle" });
  await page.waitForSelector('input[placeholder*="dashboard"]', { timeout: 10000 });
  const hasCloseBtnInitially = await page.locator('button:has-text("Close Visualization")').count();
  if (hasCloseBtnInitially !== 0) {
    throw new Error("Visualization panel should NOT be open by default!");
  }

  // 3. Ask a plain text question -> Answer in chat, NO visualization opened
  await page.fill('input[placeholder*="dashboard"]', "How can I increase my product sales?");
  await page.click('button[aria-label="Send"]');
  await page.waitForTimeout(2500);
  if ((await page.locator('button:has-text("Close Visualization")').count()) !== 0) {
    throw new Error("Plain text question must NOT open visualization panel!");
  }

  // 4. Ask for an explicit bar chart -> Visualization opens
  await page.fill('input[placeholder*="dashboard"]', "Create a bar chart of top 10 products.");
  await page.click('button[aria-label="Send"]');
  await page.waitForSelector('button:has-text("Close Visualization")', { timeout: 20000 });

  // 5. Close Visualization, then ask a normal question -> stays closed!
  await page.click('button:has-text("Close Visualization")');
  await page.waitForSelector('button:has-text("Close Visualization")', { state: "hidden", timeout: 5000 });
  await page.fill('input[placeholder*="dashboard"]', "What is my revenue today?");
  await page.click('button[aria-label="Send"]');
  await page.waitForTimeout(2000);
  if ((await page.locator('button:has-text("Close Visualization")').count()) !== 0) {
    throw new Error("Closed visualization must remain closed after text-only question!");
  }

  // 6. Ask for an executive dashboard -> Dashboard opens, test Save/Open/Delete
  await page.fill('input[placeholder*="dashboard"]', "Create an executive dashboard.");
  await page.click('button[aria-label="Send"]');
  await page.waitForSelector('button:has-text("Close Visualization")', { timeout: 20000 });
  await page.click('button:text-is("Save")');
  await page.fill('input[placeholder="Dashboard name..."]', "E2E Executive Board");
  await page.click('button:has-text("Confirm Save")');
  await page.click('button:has-text("Saved Dashboards")');
  await page.waitForSelector('text=E2E Executive Board', { timeout: 10000 });
  await page.waitForSelector('button[title="Delete"]', { timeout: 10000 });
  await page.locator('button[title="Delete"]').first().click();
  await page.waitForTimeout(800);

  // 7. Out-of-scope refusal check
  await page.fill('input[placeholder*="dashboard"]', "What is ChatGPT?");
  await page.click('button[aria-label="Send"]');
  await page.waitForSelector('text=I can only help with your StockMind business data', { timeout: 15000 });

  // 8. Mobile responsiveness check
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(500);
  const hasHorizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  );
  if (hasHorizontalOverflow) {
    throw new Error("Horizontal overflow detected on mobile viewport");
  }

  if (consoleErrors.length > 0) {
    throw new Error(`Console page errors: ${consoleErrors.join("; ")}`);
  }

  console.log("E2E_DASHBOARD_COPILOT_PASSED");
  await browser.close();
}

run().catch((err) => {
  console.error("E2E_FAILED:", err);
  process.exit(1);
});
