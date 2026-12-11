// Deck shots for start / download / cost: node dev/shots.js <outDir>   (CHROME=<path> optional)
const { chromium } = require('playwright'); const path = require('path'), fs = require('fs');
const OUT = process.argv[2] || path.join(__dirname, '../deck_assets');
const dir = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek/03_Tiszaut_Trans_Kft');
(async () => {
  const br = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const page = await br.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  await page.goto('file://' + path.join(__dirname, '../dist/index.html')); await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT, 'download.png') });
  await page.goto('file://' + path.join(__dirname, '../dist/Labnyom.html')); await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT, 'start.png') });
  await page.setInputFiles('#in-dir', dir);
  await page.waitForFunction(() => window.__labnyom.state.step === 'questions', null, { timeout: 60000 });
  await page.waitForFunction(() => !window.__labnyom.state.ocrPending, null, { timeout: 300000 });
  const ans = JSON.parse(fs.readFileSync(path.join(__dirname, '../test/answers_03.json')));
  await page.evaluate(a => { Object.assign(window.__labnyom.state.answers, a); window.__labnyom.state.review.done = true; window.__labnyom.finishQuestions(); }, ans);
  await page.waitForTimeout(500);
  await page.click('#netpill'); await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT, 'cost.png') });
  console.log(await page.evaluate(() => document.getElementById('np-cost').innerText));
  await br.close();
})();
