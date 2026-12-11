#!/usr/bin/env node
// Lábnyom CLI – backup path for the hidden-company window.
//   node cli.js <companyFolder> [--answers answers.json] [--fuelrows rows.json] [--out out.json] [--csv out.csv] [--trace trace.json]
// Prints missing owner answers (with the question text) and the anomaly list; writes the submission JSON.
// --fuelrows: OCR rows for scanned fuel statements, either {rows: {"<relative path>": [...]}} or {rows: [... with page]} / [...]
'use strict';
const fs = require('fs');
const path = require('path');
const Engine = require('./src/engine.js');
const { loadCompany, walk } = require('./test/load_company.js');

function arg(name) { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : null; }

function fuelRowMap(file, dir) {
  if (!file) return {};
  const j = JSON.parse(fs.readFileSync(file, 'utf8'));
  const rows = j.rows !== undefined ? j.rows : j;
  if (!Array.isArray(rows)) return rows;
  const imgs = walk(dir, '', []).map(f => f.rel).filter(r => /\.(jpe?g|png|tiff?)$/i.test(r)).sort();
  const out = {};
  for (const r of rows) {
    const p = r.page || 1;
    const img = imgs.find(f => new RegExp('_' + p + '\\.oldal\\.', 'i').test(f)) || imgs[p - 1] || imgs[0];
    (out[img] = out[img] || []).push(r);
  }
  return out;
}

(async () => {
  const dir = process.argv[2];
  if (!dir || !fs.existsSync(dir)) { console.error('Használat: node cli.js <cégmappa> [--answers answers.json] [--fuelrows rows.json] [--out out.json] [--csv out.csv]'); process.exit(1); }
  const origWarn = console.warn; console.warn = (...a) => { if (!/polyfill|canvas/i.test(String(a[0]))) origWarn(...a); };
  const origLog = console.log; console.log = (...a) => { if (!/^Warning: /.test(String(a[0]))) origLog(...a); };
  const answers = arg('--answers') ? JSON.parse(fs.readFileSync(arg('--answers'), 'utf8')) : {};
  const docs = await loadCompany(dir, { fuelRowFixtures: fuelRowMap(arg('--fuelrows'), dir) });
  const res = Engine.compute(docs, answers, {});
  const sub = Engine.toSubmissionJSON(res);
  const out = arg('--out') || 'out_' + (res.cegId || '04') + '.json';
  fs.writeFileSync(out, JSON.stringify(sub, null, 2));
  if (arg('--csv')) fs.writeFileSync(arg('--csv'), Engine.toCSV(res));
  if (arg('--trace')) fs.writeFileSync(arg('--trace'), JSON.stringify(res, null, 1));
  console.log(`Cég: ${res.cegnev} (${res.cegId}) – ${docs.length} dokumentum`);
  console.log('Anomáliák: ' + (res.anomaliak.join(', ') || '–'));
  res.anomaliaReszletek.forEach(a => console.log('  - ' + a.kod + ': ' + a.uzenet));
  if (res.figyelmeztetesek.length) { console.log('Figyelmeztetések:'); res.figyelmeztetesek.forEach(w => console.log('  ! ' + w)); }
  const missing = res.kerdesek.filter(q => res.hianyzoValaszok.includes(q.id));
  if (missing.length) {
    console.log('\nHIÁNYZÓ VÁLASZOK (add meg --answers JSON-ban, pl. {"P01": true, "C02": 0}):');
    missing.forEach(q => console.log(`  ${q.id} [${q.tipus}] ${q.kerdes}` + (q.alapertelmezett !== undefined ? ` (becslés: ${q.alapertelmezett})` : '')));
  }
  const opt = res.kerdesek.filter(q => !q.kotelezo && q.valasz === undefined);
  if (opt.length) { console.log('\nOpcionális kérdések:'); opt.forEach(q => console.log(`  ${q.id}: ${q.kerdes}`)); }
  console.log('\nÉrtékek (kerekítve):');
  Engine.FIELDS.forEach(f => console.log(`  ${f.id} ${String(sub.ertekek[f.id]).padStart(14)} ${f.mertekegyseg}  ${f.megnevezes}`));
  console.log('\nKimenet: ' + path.resolve(out));
})().catch(e => { console.error(e); process.exit(1); });
