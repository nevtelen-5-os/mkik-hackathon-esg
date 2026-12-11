// Cross-browser smoke: node dev/xbrowser.js firefox|webkit [company dir]
const pw = require('playwright'); const fs = require('fs'), path = require('path');
const kind = process.argv[2] || 'firefox';
const dir = process.argv[3] || path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek/01_Kovaszos_Kenyer_Kft');
const refDir = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/fejlesztesi_referencia');
function walk(d, b = '') { return fs.readdirSync(d, { withFileTypes: true }).flatMap(e => e.isDirectory() ? walk(path.join(d, e.name), b + e.name + '/') : [{ path: b + e.name, abs: path.join(d, e.name) }]); }
(async () => {
  const br = await pw[kind].launch(kind === 'chromium' ? { executablePath: process.env.CHROME } : {}); const page = await br.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = []; page.on('pageerror', e => errs.push(e.message)); page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await page.goto('file://' + path.join(__dirname, '../dist/Labnyom.html'));
  const files = walk(dir).map(f => ({ path: path.basename(dir) + '/' + f.path, bytes: Array.from(fs.readFileSync(f.abs)) }));
  const t0 = Date.now();
  await page.evaluate(fs => window.__labnyomLoadFiles(fs), files);
  await page.waitForFunction(() => ['questions', 'result'].includes(window.__labnyom.state.step), null, { timeout: 120000 });
  const t1 = Date.now() - t0;
  const ans = JSON.parse(fs.readFileSync(path.join(__dirname, '../test/answers_' + path.basename(dir).slice(0, 2) + '.json')));
  await page.evaluate(a => { const S = window.__labnyom.state; Object.assign(S.answers, a); }, ans);
  await page.waitForFunction(() => !window.__labnyom.state.ocrPending, null, { timeout: 600000 });
  console.log('ocr:', JSON.stringify(await page.evaluate(() => ({ docs: window.__labnyom.state.docs.filter(d => d.type === 'image').map(d => [d.ocr.pages[0] && d.ocr.pages[0].lines.length, d.fuelRows && d.fuelRows.length]), err: Array.from(document.querySelectorAll('#files li.err')).map(l => l.textContent) }))));
  await page.evaluate(() => { window.__labnyom.state.review && (window.__labnyom.state.review.done = true); window.__labnyom.finishQuestions(); });
  const ref = JSON.parse(fs.readFileSync(path.join(refDir, fs.readdirSync(refDir).find(f => f.startsWith(path.basename(dir).slice(0, 2))))));
  await page.evaluate(j => window.__labnyom.setRef(j), ref);
  await page.evaluate(() => window.__labnyom.openDrawer('E01')); await page.waitForTimeout(1500);
  const hl = await page.evaluate(() => !!document.querySelector('#dr-preview .hl, #dr-preview canvas'));
  await page.evaluate(() => document.getElementById('np-test').click()); await page.waitForTimeout(500);
  console.log(kind, path.basename(dir), 'load ms', t1, '| score:', await page.evaluate(() => document.getElementById('score').innerText.split('\n')[0]),
    '| preview:', hl, '| egress:', await page.evaluate(() => document.getElementById('egress').innerText), '| errors:', errs.filter(e => !/api\.us-cloud-ai|Content.Security|CSP|blocked/i.test(e)).slice(0, 5));
  await br.close();
})().catch(e => { console.log(kind, 'FAIL', e.message.split('\n')[0]); process.exit(1); });
