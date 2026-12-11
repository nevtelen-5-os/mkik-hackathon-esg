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
// PDF-jelentés valódi fájlként (nem nyomtatási ablak): jsPDF + táblázat-plugin, Geist statikus TTF (latin + magyar)
add(P('node_modules/jspdf/dist/jspdf.umd.min.js'), 'jsPDF 4.2.1');
add(P('node_modules/jspdf-autotable/dist/jspdf.plugin.autotable.min.js'), 'jspdf-autotable 5.0.9');
parts.push(`<script>window.LABNYOM_PDFFONT={r:"${fs.readFileSync(P('assets/fonts/Geist-Regular.ttf')).toString('base64')}",b:"${fs.readFileSync(P('assets/fonts/Geist-SemiBold.ttf')).toString('base64')}"};</script>`);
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
  jsonData('LABNYOM_KOLTSEG', process.env.KOLTSEG || P('data/koltseg.json'), null),
].join('\n');

let html = read(P('src/index.html'));
// A Kamara logója (assets/mkik-logo.png, az mkik.hu-ról) data URI-ként – a CSP csak data: képet enged
const LOGO = 'data:image/png;base64,' + fs.readFileSync(P('assets/mkik-logo.png')).toString('base64');
// Saját favicon data URI-ként: enélkül a Firefox/Safari magától lekéri a /favicon.ico-t, a CSP blokkolja,
// és a hálózatfigyelő hamis „megakadályozott adatküldés” riasztást ad a saját szerverre.
const FAVICON = 'data:image/svg+xml;base64,' + fs.readFileSync(P('assets/favicon.svg')).toString('base64');
// Kamara ESG arculat: Geist betű beágyazva (font-src data:), így minden gépen ugyanúgy néz ki
const FONT = (f) => 'data:font/woff2;base64,' + fs.readFileSync(P('assets/' + f)).toString('base64');
const FONTS = `@font-face{font-family:"Geist";src:url(${FONT('Geist-latin-hu.woff2')}) format("woff2");font-weight:100 900;font-display:swap}\n@font-face{font-family:"Geist Mono";src:url(${FONT('GeistMono-latin-hu.woff2')}) format("woff2");font-weight:100 900;font-display:swap}`;
html = html.replace(/<!--@STYLE ([^>]+)-->/, (_, f) => `<style>\n${FONTS}\n${read(P('src', f.trim()))}\n</style>`);
html = html.replace(/@LOGO@/g, () => LOGO).replace(/@FAVICON@/g, () => FAVICON);
html = html.replace('<!--@DATA-->', () => data + '\n' + worker);
html = html.replace('<!--@SCRIPTS-->', () => parts.join('\n'));

// sanity: nothing remote may be referenced by tag attributes
const remote = html.match(/<(script|link|img|iframe)[^>]+(src|href)=["']https?:/gi);
if (remote) throw new Error('Távoli hivatkozás a kimenetben: ' + remote.join(', '));

fs.mkdirSync(P('dist'), { recursive: true });
fs.writeFileSync(P('dist/Labnyom.html'), html);
const mb = (Buffer.byteLength(html) / 1048576).toFixed(1);
console.log(`dist/Labnyom.html kész – ${mb} MB${ocrAssets ? '' : ' (OCR nélkül)'}`);

// ---- terjesztés: dist/Labnyom.zip (e-mail / pendrive) + dist/index.html (letöltő oldal)
const fflate = require('fflate');
const olvass = 'Lábnyom – ESG-jelentés a céged számláiból, internet nélkül.\r\n' +
  '1. Nyisd meg a Labnyom.html fájlt dupla kattintással (Chrome vagy Edge).\r\n' +
  '2. Húzd rá a céged mappáját. Semmi nem megy fel az internetre.\r\n';
const zip = fflate.zipSync({ 'Labnyom.html': [Buffer.from(html), { level: 9 }], 'OLVASSEL.txt': [Buffer.from(olvass), { level: 0 }] });
fs.writeFileSync(P('dist/Labnyom.zip'), zip);
const img = (f) => exists(P('assets/landing', f)) ? 'data:image/jpeg;base64,' + fs.readFileSync(P('assets/landing', f)).toString('base64') : '';
let landing = read(P('src/landing.html')).replace(/@LOGO@/g, () => LOGO).replace(/@FAVICON@/g, () => FAVICON).replace('/*@FONTS*/', () => FONTS)
  .replace(/@SIZE@/g, mb.replace('.', ','))
  .replace(/@ZIPSIZE@/g, (zip.length / 1048576).toFixed(1).replace('.', ','))
  .replace(/@IMG_(\w+)@/g, (_, n) => img(n.toLowerCase() + '.jpg'));
fs.writeFileSync(P('dist/index.html'), landing);
console.log(`dist/Labnyom.zip – ${(zip.length / 1048576).toFixed(1)} MB · dist/index.html – ${(Buffer.byteLength(landing) / 1024).toFixed(0)} KB`);
