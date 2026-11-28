import { chromium } from "playwright";

const WAV_PATH = "C:\\Users\\PRATHAM\\.gemini\\antigravity\\brain\\cd5ba2ce-07dd-4e60-9a94-f685e0fd5893\\scratch\\test_en.wav";

const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: [
    "--use-fake-ui-for-media-stream",
    "--use-fake-device-for-media-stream",
    `--use-file-for-fake-audio-capture=${WAV_PATH}`,
  ],
});

const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto("http://127.0.0.1:5173/login?role=seller", { waitUntil: "networkidle" });
await page.click("button:has-text('Demo Seller OS')");
await page.click("button[type='submit']");
await page.waitForURL("**/seller");
await page.waitForSelector("text=Seller Overview");

await page.click("button[aria-label='Open StockMind Copilot']");
const micBtn = page.locator("button[title='Tap mic & speak']");
await micBtn.waitFor({ state: "visible" });

// Start recording
await micBtn.click();
await page.waitForSelector("text=Listening...");
await page.waitForTimeout(3200);

// Stop recording -> triggers /copilot/transcribe -> /copilot/chat
await micBtn.click();
await page.waitForSelector("text=/🎙️/", { timeout: 20000 });
const transcriptText = await page.textContent("text=/🎙️/");
console.log("BROWSER_VOICE_TRANSCRIPT:", transcriptText);

// Wait for assistant reply
await page.waitForTimeout(2000);
const bubbles = await page.locator("div.rounded-2xl").allTextContents();
console.log("COPILOT_REPLY_COUNT:", bubbles.length);
await browser.close();
