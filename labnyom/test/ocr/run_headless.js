// Runs ocr_test.html from file:// in headless Chromium/Chrome, blocks every non-file request, writes results.
// Usage: CHROME=<chrome exe> NODE_PATH=<dir with playwright-core> node test/ocr/run_headless.js ['{"preprocess":{...}}'] [out.json]
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright-core');
(async () => {
  const exe = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  const opts = process.argv[2] || '';
  const outName = process.argv[3] || 'raw_ocr_result.json';
  const kind = process.env.BROWSER || 'chromium';
  const pwm = kind === 'chromium' ? { chromium } : require('playwright');
  const browser = await pwm[kind].launch(kind === 'chromium' ? { executablePath: exe, headless: true, args: ['--use-mock-keychain', '--password-store=basic'] } : { headless: true });
  const page = await browser.newPage();
  const net = [];
  page.on('request', r => { if (!/^(file|data|blob):/.test(r.url())) net.push(r.url()); });
  page.on('console', m => console.log('[console]', m.text()));
  page.on('pageerror', e => console.log('[pageerror]', e.message));
  await page.goto('file://' + path.join(__dirname, (process.env.OUT_HTML || 'ocr_test.html')) + (opts ? '#' + encodeURIComponent(opts) : ''));
  await page.waitForFunction(() => window.__result, null, { timeout: 180000 });
  const res = await page.evaluate(() => window.__result);
  await browser.close();
  if (res.error) { console.error(res.error); process.exit(1); }
  res.networkRequests = net;
  fs.writeFileSync(path.join(__dirname, outName), JSON.stringify(res, null, 1));
  console.log('init', res.initMs, 'ms; pages', res.pageMs, 'ms; non-file requests:', net.length);
  console.log(JSON.stringify(res.parsed.summary, null, 1));
})();
