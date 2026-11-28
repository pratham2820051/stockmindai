import { chromium } from "playwright";
import fs from "fs";
import path from "path";

const BASE_URL = "http://127.0.0.1:5173";
const SCREENSHOT_DIR = path.resolve("../../docs/screenshots");
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

function assert(cond, msg) {
  if (!cond) throw new Error(`ASSERTION FAILED: ${msg}`);
}

async function run() {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  const consoleErrors = [];
  const pageErrors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(err.message));

  try {
    console.log("Test 1: Customer AI Product Recommendations...");
    await page.goto(BASE_URL, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Recommended for You");
    await page.waitForSelector("text=Trending Products");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "p5_01_recommendations_home.png") });

    await page.goto(`${BASE_URL}/products/jaipur-indigo-block-print-kurta`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Similar Products");
    await page.waitForSelector("text=Complete the Look");
    await page.waitForSelector("text=Customers Also Bought");

    console.log("Test 5: Customer AI Shopping Assistant...");
    await page.click("button[aria-label='Open StockMind Shopping Assistant']");
    const shopInput = page.locator("input[placeholder*='Ask for kurtas']");
    await shopInput.fill("Show me kurtas under 1500");
    await shopInput.press("Enter");
    const assistantAddBtn = page.locator("div.fixed button:has-text('Add to Cart')").first();
    await assistantAddBtn.waitFor({ state: "visible", timeout: 10000 });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "p5_04_shopping_assistant.png") });
    await assistantAddBtn.click();
    await page.waitForTimeout(400);
    await page.goto(`${BASE_URL}/cart`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Suggested Add-ons");

    console.log("Test 2 & 3: Customer Returns & Exchanges + Seller Resolution...");
    await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Demo Customer')");
    await page.click("button[type='submit']");
    await page.waitForURL("**/account");

    // Place a quick order as customer
    await page.goto(`${BASE_URL}/products/minimalist-brass-buckle-belt`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Add to Cart')");
    await page.waitForSelector("text=Added to Cart");
    await page.goto(`${BASE_URL}/checkout`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Place Demo Order')");
    await page.waitForURL("**/order-confirmation/**");
    const orderNumber = (await page.textContent("text=/SM-[A-Z0-9]+/")).trim();

    // Sign out customer, sign in seller, mark order delivered
    await page.click("button[title='Sign Out']");
    await page.goto(`${BASE_URL}/login?role=seller`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Demo Seller OS')");
    await page.click("button[type='submit']");
    await page.waitForURL("**/seller");
    await page.goto(`${BASE_URL}/seller/orders`, { waitUntil: "networkidle" });
    const row = page.locator("tr", { hasText: orderNumber });
    await row.locator("select").selectOption("delivered");
    await page.waitForTimeout(500);

    // Sign back in as customer -> open order detail -> submit return request
    await page.click("button:has-text('Sign Out')");
    await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Demo Customer')");
    await page.click("button[type='submit']");
    await page.waitForURL("**/account");
    await page.goto(`${BASE_URL}/account/orders`, { waitUntil: "networkidle" });
    await page.click(`a:has-text('${orderNumber}')`);
    await page.waitForSelector("text=Request Return or Exchange");
    await page.click("button:has-text('Submit Return Request')");
    await page.waitForSelector("text=Return request submitted");

    // Sign back in as seller -> Returns Management -> Approve -> Mark Received -> Inspect Resellable & Complete
    await page.click("button[title='Sign Out']");
    await page.goto(`${BASE_URL}/login?role=seller`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Demo Seller OS')");
    await page.click("button[type='submit']");
    await page.waitForURL("**/seller");
    await page.goto(`${BASE_URL}/seller/returns`, { waitUntil: "networkidle" });
    const retRow = page.locator("tr", { hasText: orderNumber });
    await retRow.locator("button:has-text('Approve')").click();
    await retRow.locator("button:has-text('Mark Received')").waitFor({ state: "visible" });
    await retRow.locator("button:has-text('Mark Received')").click();
    await retRow.locator("button:has-text('Inspect Resellable & Complete')").waitFor({ state: "visible" });
    await retRow.locator("button:has-text('Inspect Resellable & Complete')").click();
    await retRow.locator("text=Resolved").waitFor({ state: "visible" });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "p5_02_returns_management.png") });

    console.log("Test 4: AI Pricing Advisor...");
    await page.goto(`${BASE_URL}/seller/pricing`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=AI Pricing Advisor");
    await page.click("button:has-text('Simulate') >> nth=0");
    await page.waitForSelector("text=Gross Margin % (Est.)");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "p5_03_pricing_advisor.png") });

    console.log("Test 6: AI Marketing Studio...");
    await page.goto(`${BASE_URL}/seller/marketing`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=AI Marketing Studio");
    await page.click("button:has-text('Generate Campaign Draft')");
    await page.waitForSelector("text=Promotional Card Template", { timeout: 15000 });
    await page.click("button:has-text('Save Draft')");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "p5_05_marketing_studio.png") });

    console.log("Console errors:", consoleErrors.length, consoleErrors);
    console.log("Page errors:", pageErrors.length, pageErrors);
    assert(consoleErrors.length === 0, `Console errors: ${consoleErrors.join("; ")}`);
    assert(pageErrors.length === 0, `Page errors: ${pageErrors.join("; ")}`);
    console.log("ALL PHASE 5 ACCEPTANCE TESTS PASSED!");
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
