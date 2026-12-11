// UI e2e: node dev/e2e.js [cegmappa] [shotsDir] — headless Chromium, file://, a teljes folyamat.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const dir = process.argv[2] || path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek/01_Kovaszos_Kenyer_Kft');
const shots = process.argv[3] || path.join(__dirname, '../deck_assets');
const refDir = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/fejlesztesi_referencia');
function walk(d, base = '') { return fs.readdirSync(d, { withFileTypes: true }).flatMap(e => e.isDirectory() ? walk(path.join(d, e.name), base + e.name + '/') : [{ path: base + e.name, abs: path.join(d, e.name) }]); }
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME || require('fs').readdirSync(process.env.HOME + '/Library/Caches/ms-playwright').filter(d => /^chromium-\d+$/.test(d)).sort().reverse().map(d => require('path').join(process.env.HOME, 'Library/Caches/ms-playwright', d, 'chrome-mac-arm64')).map(p => { const a = require('fs').readdirSync(p).find(x => x.endsWith('.app')); return p + '/' + a + '/Contents/MacOS/' + a.replace('.app', ''); })[0], args: ['--use-mock-keychain', '--password-store=basic'] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const errs = [], reqs = [];
  page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  page.on('pageerror', e => errs.push('PAGEERROR ' + e.message));
  page.on('request', r => { if (!/^(file|data|blob):/.test(r.url())) reqs.push(r.url()); });
  await page.goto('file://' + path.join(__dirname, '../dist/Labnyom.html'));
  await page.waitForTimeout(500);
  fs.mkdirSync(shots, { recursive: true });
  await page.screenshot({ path: path.join(shots, '01_start.png') });
  const files = walk(dir).map(f => ({ path: path.basename(dir) + '/' + f.path, bytes: Array.from(fs.readFileSync(f.abs)) }));
  const t0 = Date.now();
  await page.evaluate(fs => window.__labnyomLoadFiles(fs), files);
  await page.waitForFunction(() => window.__labnyom.state.step === 'questions' || window.__labnyom.state.step === 'result', null, { timeout: 60000 });
  console.log('extract+compute ms', Date.now() - t0, await page.evaluate(() => ({ ex: window.__labnyom.state.t_extract, c: window.__labnyom.state.t_compute, step: window.__labnyom.state.step })));
  // answer with keyboard (simulated owner: answers taken from the reference, like tulajdonosi_valaszok.md)
  const id0 = path.basename(dir).slice(0, 2);
  const fx = path.join(__dirname, '../test/fixtures');
  const is04 = path.basename(dir) === '04_like';
  const refPath = is04 ? path.join(fx, '04_like_expected.json') : (fs.readdirSync(refDir).filter(f => f.startsWith(id0)).map(f => path.join(refDir, f))[0]);
  const refJ = refPath ? JSON.parse(fs.readFileSync(refPath)) : { ertekek: {} };
  const ansF = is04 ? path.join(fx, '04_like_answers.json') : path.join(__dirname, '../test/answers_' + id0 + '.json');
  const ANS = fs.existsSync(ansF) ? JSON.parse(fs.readFileSync(ansF)) : null;
  const nq = await page.evaluate(() => window.__labnyom.state.result.kerdesek.length);
  for (let i = 0; i < nq + 2 && (await page.evaluate(() => window.__labnyom.state.step)) === 'questions'; i++) {
    const q = await page.evaluate(() => { const S = window.__labnyom.state; const q = S.result.kerdesek[S.qi]; return q ? { t: q.tipus, id: q.id, f: (q.mezok || [])[0] } : null; });
    if (i === 0) await page.screenshot({ path: path.join(shots, '02_questions.png') });
    const want = q ? (ANS ? ANS[q.id] : (q.id === q.f ? refJ.ertekek[q.f] : undefined)) : undefined;
    const isChoice = await page.evaluate(() => !!document.querySelector('#q-card .yn.choice'));
    if (q && isChoice) {
      const ok = want != null && await page.evaluate(w => { const b = Array.from(document.querySelectorAll('#q-card .yn.choice button')).find(b => b.textContent.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').startsWith(String(w).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').slice(0, 3))); if (b) { b.click(); return true; } return false; }, want);
      if (!ok) await page.keyboard.press('Enter');
      await page.waitForTimeout(250);
    } else if (q && q.t === 'igen_nem') { if (want == null) await page.keyboard.press('Enter'); else await page.keyboard.press(want === true ? 'i' : 'n'); await page.waitForTimeout(250); }
    else {
      if (q && want != null) await page.fill('#q-input', String(want));
      await page.keyboard.press('Enter'); await page.waitForTimeout(80);
    }
  }
  if ((await page.evaluate(() => window.__labnyom.state.step)) === 'questions') await page.keyboard.press('Enter');
  await page.waitForTimeout(300);
  // wait for OCR if any
  await page.waitForFunction(() => !window.__labnyom.state.ocrPending, null, { timeout: 300000 });
  console.log('ocr docs:', await page.evaluate(() => window.__labnyom.state.docs.filter(d => d.type === 'image').map(d => ({ p: d.path, lines: d.ocr.pages[0] && d.ocr.pages[0].lines.length, conf: d.ocr.pages[0] && d.ocr.pages[0].confidence, fuel: d.fuelRows && d.fuelRows.length, ok: d.fuelRows && d.fuelRows.filter(r => r.checksumOk).length }))));
  if (await page.evaluate(() => !!(window.__labnyom.state.review && window.__labnyom.state.review.items.length))) {
    await page.evaluate(() => window.__labnyom.openReview());
    await page.waitForTimeout(800);
    await page.screenshot({ path: path.join(shots, '06_review.png') });
    console.log('review items:', await page.evaluate(() => window.__labnyom.state.review.items.map(x => x.raw + ' | ' + (x.reasons || []).join(';'))));
    await page.click('#rv-skip');
    await page.waitForTimeout(300);
  }
  if (refPath) await page.evaluate(j => window.__labnyom.setRef(j), refJ);
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(shots, '03_result.png') });
  console.log('diff:', JSON.stringify(await page.evaluate(ref => { const S = window.__labnyom.state; const o = {}; ['E05','E06','E07','G01'].forEach(k => o[k] = [S.result.ertekek[k], ref.ertekek[k]]); o.trE07 = (S.result.trace.E07 || {}).tetelek; o.warn = S.result.figyelmeztetesek; o.docs = S.docs.length; return o; }, refJ)).slice(0, 3000));
  console.log('questions:', JSON.stringify(await page.evaluate(() => window.__labnyom.state.result.kerdesek.map(q => q.id + '=' + JSON.stringify(window.__labnyom.state.answers[q.id])))));
  console.log('required missing:', await page.evaluate(() => document.getElementById('rq-notice').hidden ? 0 : document.getElementById('rq-notice').innerText));
  console.log('score:', await page.evaluate(() => document.getElementById('score').innerText));
  await page.evaluate(() => window.__labnyom.openDrawer('E01'));
  await page.waitForTimeout(1500);
  await page.screenshot({ path: path.join(shots, '04_trace.png') });
  const scanItem = await page.evaluate(() => { window.__labnyom.openDrawer('E05'); const rows = Array.from(document.querySelectorAll('#dr-items tr')); const i = rows.findIndex(r => /\.jpe?g/i.test(r.textContent)); if (i > 0) { rows[i].click(); return true; } return false; });
  if (scanItem) { await page.waitForTimeout(1500); await page.screenshot({ path: path.join(shots, '07_trace_scan.png') }); }
  await page.evaluate(() => document.getElementById('dr-close').click());
  await page.click('#np-test'.replace('#', '#'), { force: true }).catch(() => {});
  await page.evaluate(() => document.getElementById('np-test').click());
  await page.waitForTimeout(600);
  await page.evaluate(() => { document.getElementById('netpanel').hidden = false; });
  await page.screenshot({ path: path.join(shots, '05_privacy_blocked.png') });
  await page.emulateMedia({ media: 'print' });
  await page.evaluate(() => window.dispatchEvent(new Event('beforeprint')));
  await page.pdf({ path: path.join(shots, 'report_sample.pdf'), format: 'A4' });
  console.log('egress text:', await page.evaluate(() => document.getElementById('egress').innerText));
  console.log('network requests seen by browser:', reqs);
  console.log('errors:', errs);
  await browser.close();
})();
