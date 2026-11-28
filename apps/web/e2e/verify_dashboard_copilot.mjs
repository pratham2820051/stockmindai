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

  // 2. Navigate to StockMind AI BI Workspace (/seller/copilot)
  await page.goto(`${BASE_URL}/seller/copilot`, { waitUntil: "networkidle" });
  await page.waitForSelector('input[placeholder*="dashboard"]', { timeout: 10000 });

  // 3. Create a revenue dashboard from a prompt
  await page.fill('input[placeholder*="dashboard"]', "Show my sales for the last 30 days.");
  await page.click('button[aria-label="Send"]');
  await page.waitForSelector('h2:has-text("Sales"), h2:has-text("Revenue")', { timeout: 25000 });
  await page.waitForSelector('select[aria-label="Dashboard Date Range"]', { timeout: 10000 });

  // 4. Follow-up modification: change chart to bar chart
  await page.fill('input[placeholder*="dashboard"]', "Change this chart to a bar chart");
  await page.click('button[aria-label="Send"]');
  await page.waitForSelector('text=Updated your dashboard', { timeout: 20000 });

  // 5. Change date filter to Last 7 Days
  await page.selectOption('select[aria-label="Dashboard Date Range"]', "last_7_days");
  await page.waitForTimeout(1200);

  // 6. Save and reopen dashboard, then delete test dashboard
  await page.click('button:text-is("Save")');
  await page.fill('input[placeholder="Dashboard name..."]', "E2E Revenue Board");
  await page.click('button:has-text("Confirm Save")');
  await page.waitForSelector('button:has-text("Saved Dashboards")', { timeout: 10000 });
  await page.click('button:has-text("Saved Dashboards")');
  await page.waitForSelector('text=E2E Revenue Board', { timeout: 10000 });
  await page.click('button:has-text("Open")');
  await page.waitForSelector('h2:has-text("Saved Dashboards")', { state: "hidden", timeout: 10000 });

  // Delete the saved test dashboard so we leave DB clean
  await page.click('button:has-text("Saved Dashboards")');
  await page.waitForSelector('button[title="Delete"]', { timeout: 10000 });
  await page.locator('button[title="Delete"]').first().click();
  await page.waitForTimeout(800);

  // 7. Build inventory + returns + forecast dashboard
  await page.fill(
    'input[placeholder*="dashboard"]',
    "Create a dashboard showing returns, inventory and forecast demand."
  );
  await page.click('button[aria-label="Send"]');
  await page.waitForSelector('text=Inventory', { timeout: 25000 });

  // 7b. Verify strict business-only refusal on out-of-scope prompt
  await page.fill('input[placeholder*="dashboard"]', "Who is the president of India?");
  await page.click('button[aria-label="Send"]');
  await page.waitForSelector('text=I can only help with your StockMind business data', { timeout: 15000 });

  // 8. Responsive mobile layout check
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
