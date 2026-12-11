// Builds test/ocr/ocr_test.html: a single self-contained page (like dist/Labnyom.html) with strict CSP,
// inlined ocr-assets.js + src/ocr.js + the 3 scanned pages as base64. Open from file:// – no network.
const fs = require('fs'), path = require('path');
const L = path.join(__dirname, '../..');
const IMG_DIR = path.join(L, '../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek/03_Tiszaut_Trans_Kft/szamlak/uzemanyag');
const list = process.env.IMG_LIST ? process.env.IMG_LIST.split(',') : [1, 2, 3].map(i => path.join(IMG_DIR, `2025-08_uzemanyagkartya_kivonat_SZKENNELT_${i}.oldal.jpg`));
const imgs = list.map(f => fs.readFileSync(f).toString('base64'));
const esc = s => s.replace(/<\/script/gi, '<\\/script');
const csp = "default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'; worker-src blob:; connect-src blob: data:; img-src data: blob:; style-src 'unsafe-inline'";
const html = `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${csp}">
<title>OCR test</title></head><body><pre id="log">loading…</pre>
<script>${esc(fs.readFileSync(path.join(L, 'vendor/ocr/ocr-assets.js'), 'utf8'))}</script>
<script>${esc(fs.readFileSync(path.join(L, 'src/ocr.js'), 'utf8'))}</script>
<script>
window.__OPTS = location.hash ? JSON.parse(decodeURIComponent(location.hash.slice(1))) : {};
const IMGS = ${JSON.stringify(imgs)};
const log = s => { document.getElementById('log').textContent += '\\n' + s; };
function b2u(b){const s=atob(b),u=new Uint8Array(s.length);for(let i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return u;}
(async () => {
  try {
    const t0 = performance.now();
    await LabnyomOCR.init({ onProgress: p => log('init ' + p.status) });
    const initMs = performance.now() - t0;
    log('init ms ' + initMs.toFixed(0));
    const pages = [], times = [];
    for (const b of IMGS) {
      const t = performance.now();
      const r = await LabnyomOCR.recognize(b2u(b), window.__OPTS || {});
      times.push(Math.round(performance.now() - t));
      pages.push(r);
      log('page ' + pages.length + ' ' + times.at(-1) + ' ms conf ' + r.confidence);
    }
    const parsed = LabnyomOCR.parseFuelStatement(pages);
    parsed.review = LabnyomOCR.reviewList(parsed);
    window.__result = { initMs: Math.round(initMs), pageMs: times, pages: pages.map(p => ({ lines: p.lines, altLines: p.altLines, lineBoxes: p.lineBoxes, confidence: p.confidence, lineConf: p.lineConf, skewDeg: p.skewDeg, noise: p.noise, despeckled: p.despeckled, timing: p.timing })), parsed };
    log(JSON.stringify(parsed.summary, null, 1));
  } catch (e) { window.__result = { error: String(e && e.stack || e) }; log('ERROR ' + e); }
})();
</script></body></html>`;
fs.writeFileSync(path.join(__dirname, process.env.OUT_HTML || 'ocr_test.html'), html);
console.log('wrote ocr_test.html', (html.length / 1e6).toFixed(2), 'MB');
