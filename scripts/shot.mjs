import pw from 'file:///C:/Users/1/Desktop/工具集合/公众号抓取工具/node_modules/playwright-core/index.js';
import { pathToFileURL } from 'node:url';

const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const target = process.argv[2];
const out = process.argv[3];

const browser = await pw.chromium.launch({ headless: true, executablePath: CHROME, args: ['--no-sandbox'] });
const page = await browser.newPage({ viewport: { width: 1180, height: 1000 }, deviceScaleFactor: 1.5 });
await page.goto(pathToFileURL(target).href, { waitUntil: 'load' });
await page.waitForTimeout(400);
await page.screenshot({ path: out, fullPage: true });
await browser.close();
console.log('saved', out);
