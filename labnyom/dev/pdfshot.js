// Screenshot of the result screen scrolled to the report area: node dev/pdfshot.js <out.png> [width]
const { chromium } = require('playwright'); const path = require('path'), fs = require('fs');
const OUT = process.argv[2], W = +(process.argv[3] || 1440), C = '01_Kovaszos_Kenyer_Kft';
const dir = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek', C);
(async () => {
  const br = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const page = await br.newPage({ viewport: { width: W, height: 900 }, deviceScaleFactor: 2 });
  const errs = []; page.on('pageerror', e => errs.push(e.message));
  await page.goto('file://' + path.join(__dirname, '../dist/Labnyom.html')); await page.waitForTimeout(300);
  await page.setInputFiles('#in-dir', dir);
  await page.waitForFunction(() => window.__labnyom.state.extractDone, null, { timeout: 60000 });
  const ans = JSON.parse(fs.readFileSync(path.join(__dirname, '../test/answers_01.json')));
  for (let i = 0; i < 40; i++) {
    const id = await page.evaluate(() => window.__labnyom.state.qcur); if (!id) break;
    const w = ans[id], inp = await page.$('#qmode input');
    if (inp && w != null) { await inp.fill(String(w)); await inp.press('Enter'); }
    else if (inp) { await inp.fill(''); await inp.press('Enter'); }
    else if (typeof w === 'boolean') await page.keyboard.press(w ? 'i' : 'n'); else await page.keyboard.press('Enter');
    await page.waitForTimeout(100);
  }
  await page.waitForFunction(() => !window.__labnyom.state.ocrPending, null, { timeout: 300000 });
  await page.waitForTimeout(800);
  const t = await page.evaluate(() => { const e = document.getElementById('pdfview') || document.getElementById('all'); const r = e.getBoundingClientRect(); return r.top + window.scrollY - 120; });
  await page.evaluate(y => window.scrollTo(0, y), t); await page.waitForTimeout(300);
  await page.screenshot({ path: OUT });
  console.log('errors:', errs.filter(e => !/us-cloud-ai|hálózati kérés letiltva/i.test(e)));
  await br.close();
})();
