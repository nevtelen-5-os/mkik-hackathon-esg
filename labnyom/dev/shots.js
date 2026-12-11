// Deck screenshots of the document-first flow (company 03): node dev/shots.js <outDir>   (CHROME=<path> optional)
const { chromium } = require('playwright'); const path = require('path'), fs = require('fs');
const OUT = process.argv[2] || path.join(__dirname, '../deck_assets');
const C = process.argv[3] || '03_Tiszaut_Trans_Kft';
const dir = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek', C);
const refDir = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/fejlesztesi_referencia');
(async () => {
  const br = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const page = await br.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const errs = []; page.on('pageerror', e => errs.push(e.message));
  const shot = n => page.screenshot({ path: path.join(OUT, n + '.png') });
  await page.goto('file://' + path.join(__dirname, '../dist/index.html')); await page.waitForTimeout(400); await shot('download');
  await page.goto('file://' + path.join(__dirname, '../dist/Labnyom.html')); await page.waitForTimeout(400); await shot('start');
  await page.setInputFiles('#in-dir', dir);
  await page.waitForFunction(() => window.__labnyom.state.docs.length >= 22, null, { polling: 'raf', timeout: 30000 });
  await shot('filling');
  await page.waitForFunction(() => window.__labnyom.state.extractDone, null, { timeout: 60000 });
  await page.waitForTimeout(300);
  await page.evaluate(() => { const r = document.querySelector('tr[data-id="C01"]') || document.querySelector('tr.cur'); if (r) r.scrollIntoView({ block: 'start' }); window.scrollBy(0, -60); });
  await page.waitForTimeout(300); await shot('questions');
  const ans = JSON.parse(fs.readFileSync(path.join(__dirname, '../test/answers_' + C.slice(0, 2) + '.json')));
  for (let i = 0; i < 30; i++) {
    const q = await page.evaluate(() => { const S = window.__labnyom.state; const q = S.qcur && S.result.kerdesek.find(x => x.id === S.qcur); return q ? { id: q.id, t: q.tipus } : null; });
    if (!q) break;
    const w = ans[q.id];
    if (q.t === 'igen_nem') await page.keyboard.press(w === true ? 'i' : w === false ? 'n' : 'Enter');
    else { const inp = await page.$('tr.cur input'); if (inp && w != null) { await inp.fill(String(w)); await inp.press('Enter'); } else if (inp) await inp.press('Enter'); else await page.keyboard.press('Enter'); }
    await page.waitForTimeout(120);
  }
  // optional (text) questions the keyboard walk skipped: type the owner's answer into the row, like a user would
  const opt = await page.evaluate(a => window.__labnyom.state.result.kerdesek.filter(q => !window.__labnyom.state.answers[q.id] && a[q.id] != null).map(q => q.id), ans);
  for (const id of opt) { const inp = await page.$('tr[data-q="' + id + '"] input'); if (inp) { await inp.fill(String(ans[id])); await inp.press('Enter'); await page.waitForTimeout(120); } }
  await page.waitForFunction(() => !window.__labnyom.state.ocrPending, null, { timeout: 300000 });
  const refF = fs.readdirSync(refDir).find(f => f.startsWith(C.slice(0, 2)));
  await page.evaluate(j => window.__labnyom.setRef(j), JSON.parse(fs.readFileSync(path.join(refDir, refF))));
  await page.waitForTimeout(1600); await page.evaluate(() => window.scrollTo(0, 0)); await shot('result');
  console.log('score:', await page.evaluate(() => (document.getElementById('score') || {}).innerText));
  await page.evaluate(() => window.__labnyom.openDrawer('E01')); await page.waitForTimeout(1500); await shot('trace');
  const scan = await page.evaluate(() => { window.__labnyom.openDrawer('E05'); const rows = Array.from(document.querySelectorAll('#dr-items tr')); const i = rows.findIndex(r => /\.jpe?g/i.test(r.textContent)); if (i > 0) { rows[i].click(); return true; } return false; });
  if (scan) { await page.waitForTimeout(1500); await shot('trace_scan'); }
  await page.evaluate(() => document.getElementById('dr-close').click()); await page.waitForTimeout(300);
  if (await page.evaluate(() => !!(window.__labnyom.state.review && window.__labnyom.state.review.items.length))) {
    await page.evaluate(() => window.__labnyom.openReview()); await page.waitForTimeout(900); await shot('review');
    await page.click('#rv-back'); await page.waitForTimeout(300);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.click('#netpill'); await page.waitForTimeout(400); await shot('cost');
  await page.click('#np-test'); await page.waitForTimeout(700); await page.evaluate(() => { document.getElementById('netpanel').scrollTop = 0; }); await shot('privacy_blocked');
  console.log('errors:', errs.filter(e => !/us-cloud-ai|hálózati kérés letiltva/i.test(e)));
  await br.close();
})();
