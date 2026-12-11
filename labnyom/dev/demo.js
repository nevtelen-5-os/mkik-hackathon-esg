// Kattintható demó (telefonra is): a kész dist/Labnyom.html + egy beágyazott mintacég.
// A Mappa / Fájlok / ZIP gomb fájlválasztó helyett a mintacéget tölti be.
// Használat: node dev/demo.js [mintacég mappa]  ->  demo/index.html
'use strict';
const fs = require('fs'), path = require('path'), fflate = require('fflate');
const C = process.argv[2] || '01_Kovaszos_Kenyer_Kft';
const dir = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek', C);
if (!fs.existsSync(dir)) { console.error('Nincs ilyen mintacég: ' + dir); process.exit(1); }
const files = {};
(function walk(d, rel) {
  for (const n of fs.readdirSync(d).sort()) {
    if (n[0] === '.') continue;
    const p = path.join(d, n), r = rel ? rel + '/' + n : n;
    if (fs.statSync(p).isDirectory()) walk(p, r); else files[r] = new Uint8Array(fs.readFileSync(p));
  }
})(dir, '');
const zip = Buffer.from(fflate.zipSync(files, { level: 6 })).toString('base64');
const inject = '<script data-src="demo">\n(function () {\n' +
  '  var ROOT = ' + JSON.stringify(C) + ', ZIP = "' + zip + '";\n' +
  '  function load(e) {\n' +
  '    e.preventDefault(); e.stopImmediatePropagation();\n' +
  '    var b = atob(ZIP), u = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);\n' +
  '    var f = window.fflate.unzipSync(u);\n' +
  '    window.__labnyomLoadFiles(Object.keys(f).filter(function (p) { return !/\\/$/.test(p); }).map(function (p) { return { path: p, bytes: f[p] }; }), ROOT);\n' +
  '  }\n' +
  "  ['pick-dir', 'pick-files', 'pick-zip'].forEach(function (id) { document.getElementById(id).addEventListener('click', load, true); });\n" +
  '})();\n</script>\n';
const html = fs.readFileSync(path.join(__dirname, '../dist/Labnyom.html'), 'utf8');
const at = html.lastIndexOf('</body>');
if (at < 0) throw new Error('A dist/Labnyom.html-ben nincs </body> – futtasd előbb: node build.js');
const out = path.join(__dirname, '../demo');
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, 'index.html'), html.slice(0, at) + inject + html.slice(at));
console.log('demo/index.html kész – ' + C + ', ' + Object.keys(files).length + ' fájl beágyazva');
