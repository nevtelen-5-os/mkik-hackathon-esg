// Error-state walkthrough using the REAL file inputs (no test hook): node dev/errors.js <errdir> <shotdir>
const { chromium } = require('playwright'); const path = require('path'), fs = require('fs');
const E = process.argv[2], OUT = process.argv[3];
(async () => {
  const br = await chromium.launch({ executablePath: process.env.CHROME });
  const page = await br.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const errs = []; page.on('pageerror', e => errs.push(e.message));
  const url = 'file://' + path.join(__dirname, '../dist/Labnyom.html');
  async function shot(n) { await page.waitForTimeout(400); await page.screenshot({ path: path.join(OUT, n + '.png') }); }
  // 1 empty folder
  await page.goto(url);
  await page.setInputFiles('#in-dir', path.join(E, 'empty_ceg'));
  await page.waitForTimeout(500);
  console.log('empty:', await page.evaluate(() => [window.__labnyom.state.step, document.getElementById('start-err').innerText]));
  await shot('err_empty');
  // 2 corrupt zip
  await page.setInputFiles('#in-zip', path.join(E, 'rossz.zip'));
  await page.waitForTimeout(500);
  console.log('zip:', await page.evaluate(() => document.getElementById('start-err').innerText));
  // 3 folder with password-protected / corrupt files + one good pdf
  await page.goto(url);
  await page.setInputFiles('#in-dir', path.join(E, 'rossz_ceg'));
  await page.waitForFunction(() => ['questions', 'result', 'start'].includes(window.__labnyom.state.step) && window.__labnyom.state.t_extract, null, { timeout: 30000 }).catch(() => {});
  await page.evaluate(() => window.__labnyom && 0);
  console.log('files:', await page.evaluate(() => Array.from(document.querySelectorAll('#files li')).map(l => l.innerText.replace(/\n/g, ' → '))));
  console.log('what:', await page.evaluate(() => document.getElementById('proc-what').innerText), '| step:', await page.evaluate(() => window.__labnyom.state.step));
  await page.evaluate(() => { window.__labnyom.state.step = 'x'; document.getElementById('screen-proc').hidden = false; ['questions', 'result'].forEach(s => document.getElementById('screen-' + s).hidden = true); });
  await shot('err_files');
  // 4 only multi-file selection
  await page.goto(url);
  const ceg = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek/01_Kovaszos_Kenyer_Kft/szamlak/villamos_energia');
  await page.setInputFiles('#in-files', fs.readdirSync(ceg).map(f => path.join(ceg, f)));
  await page.waitForFunction(() => window.__labnyom.state.t_extract, null, { timeout: 30000 });
  console.log('multi:', await page.evaluate(() => [document.getElementById('proc-what').innerText, window.__labnyom.state.step]));
  console.log('errors:', errs);
  await br.close();
})();
