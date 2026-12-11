#!/usr/bin/env node
// Lábnyom build: src/index.html + minden függőség -> dist/Labnyom.html (egyetlen, önálló fájl, hálózat nélkül).
// Használat: node build.js
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const P = (...a) => path.join(ROOT, ...a);
const PKG = path.join(ROOT, '..', 'csomag', 'MKIK_ESG_versenyzoi_csomag');
const read = (f) => fs.readFileSync(f, 'utf8');
const exists = (f) => fs.existsSync(f);

// '</script' inside inlined JS would close the tag early; '<\/script' is equivalent in JS strings/regex.
const safeJs = (s) => s.replace(/<\/(script)/gi, '<\\/$1').replace(/<!--/g, '<\\!--');
const script = (src, name) => `<script data-src="${name}">\n${safeJs(src)}\n</script>`;

function jsonData(name, file, fallbackFile) {
  const f = exists(file) ? file : fallbackFile;
  if (!f || !exists(f)) { console.warn('  ! hiányzik:', file); return ''; }
  const data = JSON.stringify(JSON.parse(read(f)));
  return `<script>window.${name}=${safeJs(data)};</script>`;
}

const parts = [];
const add = (file, name, optional) => {
  if (!exists(file)) { if (!optional) throw new Error('Hiányzik: ' + file); console.warn('  ! kihagyva (még nincs):', path.relative(ROOT, file)); return false; }
  parts.push(script(read(file), name || path.basename(file)));
  return true;
};

// 1) vendor libs
add(P('node_modules/pdfjs-dist/build/pdf.min.js'), 'pdf.js 3.11.174');
add(P('node_modules/xlsx/dist/xlsx.full.min.js'), 'SheetJS');
add(P('node_modules/fflate/umd/index.js'), 'fflate');
const ocrAssets = add(P('vendor/ocr/ocr-assets.js'), 'ocr-assets', true);
// 2) our modules
add(P('src/pdftext.js'), 'pdftext.js', true);
if (!add(P('src/engine.js'), 'engine.js', true)) {
  console.warn('  ! src/engine.js nincs – DEV mock engine kerül be');
  add(P('dev/mock_engine.js'), 'mock_engine.js');
}
add(P('src/ocr.js'), 'ocr.js', true);
add(P('src/app.js'), 'app.js');

// pdf.js worker as inert text -> Blob worker at runtime (fake worker fallback)
const worker = `<script type="text/plain" id="pdfjs-worker-src">${safeJs(read(P('node_modules/pdfjs-dist/build/pdf.worker.min.js')))}</script>`;

const data = [
  jsonData('LABNYOM_MEZOK', path.join(PKG, 'kimeneti_formatum/mezok.json'), P('data/mezok.json')),
  jsonData('LABNYOM_KERDOIV', path.join(PKG, 'tamogato_anyagok/esg_kerdoiv_verseny_valtozat.json'), P('data/esg_kerdoiv_verseny_valtozat.json')),
  jsonData('LABNYOM_TENYEZOK', path.join(PKG, 'tamogato_anyagok/emisszios_tenyezok_verseny_konvencio.json'), P('data/emisszios_tenyezok_verseny_konvencio.json')),
].join('\n');

let html = read(P('src/index.html'));
html = html.replace(/<!--@STYLE ([^>]+)-->/, (_, f) => `<style>\n${read(P('src', f.trim()))}\n</style>`);
html = html.replace('<!--@DATA-->', () => data + '\n' + worker);
html = html.replace('<!--@SCRIPTS-->', () => parts.join('\n'));

// sanity: nothing remote may be referenced by tag attributes
const remote = html.match(/<(script|link|img|iframe)[^>]+(src|href)=["']https?:/gi);
if (remote) throw new Error('Távoli hivatkozás a kimenetben: ' + remote.join(', '));

fs.mkdirSync(P('dist'), { recursive: true });
fs.writeFileSync(P('dist/Labnyom.html'), html);
const mb = (Buffer.byteLength(html) / 1048576).toFixed(1);
console.log(`dist/Labnyom.html kész – ${mb} MB${ocrAssets ? '' : ' (OCR nélkül)'}`);
