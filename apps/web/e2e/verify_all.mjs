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
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
  });

  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const consoleErrors = [];
  const pageErrors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => {
    pageErrors.push(err.message);
  });

  try {
    console.log("1. Testing Homepage & Images...");
    await page.goto(BASE_URL, { waitUntil: "networkidle" });
    await page.waitForSelector("h1");
    const heroText = await page.textContent("h1");
    assert(heroText.includes("Thoughtful Styles"), "Homepage hero missing");

    // Wait for all images to finish loading
    await page.evaluate(async () => {
      await Promise.all(
        Array.from(document.querySelectorAll("img")).map((img) =>
          img.complete
            ? Promise.resolve()
            : new Promise((res) => {
                img.addEventListener("load", res, { once: true });
                img.addEventListener("error", res, { once: true });
                setTimeout(res, 5000);
              })
        )
      );
    });
    const imgStats = await page.evaluate(() => {
      const imgs = Array.from(document.querySelectorAll("img"));
      return {
        total: imgs.length,
        loaded: imgs.filter((i) => i.complete && i.naturalWidth > 0).length,
        failed: imgs.filter((i) => !i.complete || i.naturalWidth === 0).map((i) => i.src),
      };
    });
    console.log("   Images:", imgStats);
    assert(imgStats.total >= 4 && imgStats.loaded === imgStats.total, `Some homepage images failed: ${JSON.stringify(imgStats)}`);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "01_storefront.png") });

    console.log("2. Testing Catalog, Search & Category Filters...");
    await page.goto(`${BASE_URL}/shop`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Catalog");
    const searchInput = page.locator('input[placeholder*="Filter by name"]');
    await searchInput.fill("SM-ETH-1001");
    await page.waitForTimeout(600);
    await page.waitForSelector("text=Jaipur Indigo Block-Print Kurta");

    // Reset search & test category filter
    await searchInput.fill("");
    await page.waitForTimeout(400);
    await page.locator("select").first().selectOption("sarees-drapes");
    await page.waitForTimeout(600);
    await page.waitForSelector("text=Kanchipuram Soft Silk-Blend Saree");

    console.log("3. Testing Product Detail & Initial Stock...");
    await page.goto(`${BASE_URL}/products/jaipur-indigo-block-print-kurta`, { waitUntil: "networkidle" });
    await page.waitForSelector("h1:has-text('Jaipur Indigo Block-Print Kurta')");
    const stockBadge = await page.textContent("text=/\\d+ units in stock/");
    const initialStock = parseInt(stockBadge.match(/(\d+)/)[1], 10);
    console.log("   Initial stock for Jaipur Kurta:", initialStock);

    console.log("4. Testing Customer Registration & Login...");
    const uniqueEmail = `e2e_${Date.now()}@test.in`;
    await page.goto(`${BASE_URL}/register`, { waitUntil: "networkidle" });
    const regForm = page.locator("main form");
    await regForm.locator("input").nth(0).fill("E2E Shopper");
    await regForm.locator("input[type='email']").fill(uniqueEmail);
    await regForm.locator("input").nth(2).fill("9876543210");
    await regForm.locator("input[type='password']").fill("TestPass@123");
    await regForm.locator("button[type='submit']").click();
    await page.waitForURL("**/account");
    await page.waitForSelector("text=E2E Shopper");

    console.log("5. Testing Add to Cart, Quantity Update & Checkout...");
    await page.goto(`${BASE_URL}/products/jaipur-indigo-block-print-kurta`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Add to Cart')");
    await page.waitForSelector("text=Added to Cart");

    await page.goto(`${BASE_URL}/cart`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Shopping Cart");
    await page.click("button:has-text('+')");
    await page.waitForTimeout(500);

    await page.click("a:has-text('Proceed to Checkout')");
    await page.waitForURL("**/checkout");
    await page.click("button:has-text('Place Demo Order')");
    await page.waitForURL("**/order-confirmation/**");
    await page.waitForSelector("text=Order Confirmed");
    const orderNumber = (await page.textContent("text=/SM-[A-Z0-9]+/")).trim();
    console.log("   Placed Order:", orderNumber);

    // Verify stock decreased by 2
    await page.goto(`${BASE_URL}/products/jaipur-indigo-block-print-kurta`, { waitUntil: "networkidle" });
    const afterBadge = await page.textContent("text=/\\d+ units in stock/");
    const afterStock = parseInt(afterBadge.match(/(\d+)/)[1], 10);
    console.log("   After stock:", afterStock);
    assert(afterStock === initialStock - 2, `Expected stock ${initialStock - 2}, got ${afterStock}`);

    // Verify Order History
    await page.goto(`${BASE_URL}/account/orders`, { waitUntil: "networkidle" });
    await page.waitForSelector(`text=${orderNumber}`);

    // Logout customer
    await page.click("button[title='Sign Out']");

    console.log("6. Testing Seller OS Login & All Seller Pages...");
    await page.goto(`${BASE_URL}/login?role=seller`, { waitUntil: "networkidle" });
    await page.click("button:has-text('Demo Seller OS')");
    await page.click("button[type='submit']");
    await page.waitForURL("**/seller");
    await page.waitForSelector("text=Seller Overview");
    await page.waitForSelector("text=Total Revenue");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "02_seller_overview.png") });

    // Orders page shows new order
    await page.goto(`${BASE_URL}/seller/orders`, { waitUntil: "networkidle" });
    await page.waitForSelector(`text=${orderNumber}`);

    // Products & Inventory
    await page.goto(`${BASE_URL}/seller/products`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Products & SKUs");
    await page.goto(`${BASE_URL}/seller/inventory`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Inventory Health");

    // Sales Intelligence
    await page.goto(`${BASE_URL}/seller/analytics`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Top 10 Best-Selling Products");
    await page.waitForSelector("text=Bottom 10 Slow-Moving Products");
    await page.click("button:has-text('weekly')");
    await page.waitForTimeout(300);
    await page.click("button:has-text('monthly')");
    await page.waitForTimeout(300);

    // Demand Forecasting
    await page.goto(`${BASE_URL}/seller/forecasting`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=AI Demand Forecasting");
    await page.waitForSelector("text=GradientBoostingRegressor");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "03_forecasting.png") });

    // Return Intelligence
    await page.goto(`${BASE_URL}/seller/returns`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=Returns & Exchanges Management");
    await page.waitForSelector("text=Simulated Demo Model");

    // Smart Inventory Optimization & What-If Simulator (120, 45, 0, 0, 10 -> 65)
    await page.goto(`${BASE_URL}/seller/recommendations`, { waitUntil: "networkidle" });
    await page.waitForSelector("text=What-If Replenishment Simulator");
    await page.click("button:has-text('Verify Calculation via Backend API')");
    await page.waitForSelector("text=65 units");
    await page.waitForSelector("text=10 units saved");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "04_recommendations.png") });

    console.log("7. Testing StockMind Copilot (EN, HI, KN)...");
    await page.goto(`${BASE_URL}/seller/copilot`, { waitUntil: "networkidle" });
    const chatInput = page.locator("input[placeholder*='Ask'], input[placeholder*='पूछें'], input[placeholder*='ಕೇಳಿ']");
    await chatInput.fill("Which products should I restock next week?");
    await chatInput.press("Enter");
    await page.waitForSelector("text=return-aware", { timeout: 10000 });

    // Switch to Hindi
    await page.click("button:has-text('हिन्दी')");
    await chatInput.fill("मुझे अगले हफ्ते कौन से उत्पाद रीस्टॉक करने चाहिए?");
    await chatInput.press("Enter");
    await page.waitForSelector("text=रीस्टॉक", { timeout: 10000 });

    // Switch to Kannada
    await page.click("button:has-text('ಕನ್ನಡ')");
    await chatInput.fill("ಮುಂದಿನ ವಾರ ನಾನು ಯಾವ ಉತ್ಪನ್ನಗಳನ್ನು ಮರುಪೂರಣ ಮಾಡಬೇಕು?");
    await chatInput.press("Enter");
    await page.waitForSelector("text=ಮರುಪೂರಣ", { timeout: 10000 });

    // Switch back to EN
    await page.click("button:has-text('EN')");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "05_copilot.png") });

    console.log("8. Testing Mobile Responsiveness...");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(BASE_URL, { waitUntil: "networkidle" });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    assert(!overflow, "Horizontal overflow detected on mobile viewport");

    console.log("Console errors:", consoleErrors.length, consoleErrors);
    console.log("Page errors:", pageErrors.length, pageErrors);
    assert(consoleErrors.length === 0, `Console errors: ${consoleErrors.join("; ")}`);
    assert(pageErrors.length === 0, `Page errors: ${pageErrors.join("; ")}`);

    console.log("ALL E2E BROWSER CHECKS PASSED!");
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
