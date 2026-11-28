import { chromium } from "playwright";

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto("http://127.0.0.1:5173/login?role=seller", { waitUntil: "networkidle" });
await page.click("button:has-text('Demo Seller OS')");
await page.click("button[type='submit']");
await page.waitForURL("**/seller");
await page.waitForSelector("text=Seller Overview");

const launcher = page.locator("button[aria-label='Open StockMind Copilot']");
await launcher.waitFor({ state: "visible" });
const box = await launcher.boundingBox();
console.log("LAUNCHER_URL:", page.url());
console.log("LAUNCHER_BOX:", box);
await page.screenshot({ path: "../../docs/screenshots/copilot_launcher_closed.png" });

await launcher.click();
await page.waitForSelector("input[placeholder*='Ask']");
await page.waitForSelector("button[title*='Tap mic']");

// Switch to Kannada via the Copilot header switcher and verify both welcome message & Seller Overview translate
await page.click("button:has-text('ಕ')");
await page.waitForSelector("text=ನಮಸ್ಕಾರ! ನಾನು StockMind ಕೋಪೈಲಟ್");
await page.waitForSelector("text=ಸೆಲ್ಲರ್ ಅವಲೋಕನ");
await page.screenshot({ path: "../../docs/screenshots/copilot_panel_open.png" });

// Switch back to EN
await page.click("button:has-text('EN')");
await page.waitForSelector("text=Hello! I'm StockMind Copilot");
console.log("COPILOT_PANEL_OPENED_OK");
await browser.close();
