#!/usr/bin/env node
// Runs the engine on the three sample companies and scores against fejlesztesi_referencia
// with the exact rules of kimeneti_formatum/ellenorzo.py (+ the official script itself).
'use strict';
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const Engine = require('../src/engine.js');
const { loadCompany } = require('./load_company.js');

const PKG = path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag');
const CASES = fs.readdirSync(path.join(PKG, 'mintacegek')).filter(d => /^\d{2}_/.test(d)).sort().map(c => ({
  id: c.slice(0, 2), name: c, dir: path.join(PKG, 'mintacegek', c),
  ref: path.join(PKG, 'fejlesztesi_referencia', fs.readdirSync(path.join(PKG, 'fejlesztesi_referencia')).find(f => f.startsWith(c.slice(0, 2) + '_'))),
  answers: path.join(__dirname, 'answers_' + c.slice(0, 2) + '.json'),
  fixture: path.join(__dirname, 'fixtures', c.slice(0, 2) + '_aug_fuelRows.json')
}));
if (fs.existsSync(path.join(__dirname, 'fixtures/04_like'))) CASES.push({
  id: '04_like', name: '04_like (stressz)', dir: path.join(__dirname, 'fixtures/04_like'),
  ref: path.join(__dirname, 'fixtures/04_like_expected.json'),
  answers: path.join(__dirname, 'fixtures/04_like_answers.json'),
  fixture: path.join(__dirname, 'fixtures/04_like_fuelRows.json')
});
const only = process.argv.slice(2);
const MEZOK = JSON.parse(fs.readFileSync(path.join(PKG, 'kimeneti_formatum/mezok.json'), 'utf8'));

function same(f, got, ref) {
  if (got === null || got === undefined) return false;
  if (f.tipus === 'logikai') return got === ref;
  if (f.tipus === 'egesz') return Math.trunc(got) === Math.trunc(ref);
  return Math.abs(got - ref) <= 0.5 * Math.pow(10, -f.tizedes) + 1e-9;
}

(async () => {
  const origWarn = console.warn; console.warn = (...a) => { if (!/polyfill|canvas/i.test(String(a[0]))) origWarn(...a); };
  const origLog = console.log; console.log = (...a) => { if (!/^Warning: (Cannot polyfill|.*canvas)/.test(String(a[0]))) origLog(...a); };
  let totalPts = 0;
  for (const cs of CASES) {
    const id = cs.id, c = cs.name;
    if (only.length && !only.includes(id)) continue;
    const fxFile = cs.fixture;
    const fx = fs.existsSync(fxFile) ? JSON.parse(fs.readFileSync(fxFile, 'utf8')).rows : {};
    const docs = await loadCompany(cs.dir, { fuelRowFixtures: fx });
    const ansFile = cs.answers;
    const answers = fs.existsSync(ansFile) ? JSON.parse(fs.readFileSync(ansFile, 'utf8')) : {};
    const res = Engine.compute(docs, answers, {});
    const sub = Engine.toSubmissionJSON(res);
    if (id === '04_like') sub.ceg = '04';
    const outFile = path.join(__dirname, 'out_' + id + '.json');
    fs.writeFileSync(outFile, JSON.stringify(sub, null, 2));
    fs.writeFileSync(path.join(__dirname, 'out_' + id + '.csv'), Engine.toCSV(res));
    fs.writeFileSync(path.join(__dirname, 'result_' + id + '.json'), JSON.stringify(res, null, 1));
    const refFile = cs.ref;
    const ref = JSON.parse(fs.readFileSync(refFile, 'utf8'));
    if (id === '04_like') sub.ceg = '04';
    let ok = 0, tot = 0, okN = 0; const bad = [];
    for (const f of MEZOK.mezok) {
      const g = sub.ertekek[f.id], r = ref.ertekek[f.id];
      const s = same(f, g, r);
      tot += f.suly; if (s) { ok += f.suly; okN++; } else bad.push(`${f.id}: várt ${r}, kapott ${g} (kerekítetlen ${res.ertekek[f.id]})`);
    }
    const pts = Math.round(300 * ok / tot) / 10; totalPts += pts;
    const exp = new Set(ref.anomaliak), got = new Set(sub.anomaliak);
    console.log(`\n== ${c}: ${pts} / 30 (${okN}/${MEZOK.mezok.length} mező)`);
    bad.forEach(b => console.log('   ✗ ' + b));
    console.log('   anomáliák hiányzik: [' + [...exp].filter(x => !got.has(x)).join(', ') + '] nem várt: [' + [...got].filter(x => !exp.has(x)).join(', ') + ']');
    if (res.figyelmeztetesek.length) console.log('   figyelmeztetések: ' + res.figyelmeztetesek.length + ' (pl. ' + res.figyelmeztetesek.slice(0, 2).join(' | ') + ')');
    if (res.hianyzoValaszok.length) console.log('   hiányzó válaszok: ' + res.hianyzoValaszok.join(', '));
    try {
      const o = execFileSync('python3', [path.join(PKG, 'kimeneti_formatum/ellenorzo.py'), outFile, refFile], { encoding: 'utf8' });
      console.log(o.split('\n').filter(Boolean).map(l => '   [ellenorzo.py] ' + l).join('\n'));
    } catch (e) { console.log('   [ellenorzo.py] HIBA: ' + (e.stdout || e.message)); }
  }
  console.log('\nÖsszesen: ' + Math.round(totalPts * 10) / 10);
})().catch(e => { console.error(e); process.exit(1); });
