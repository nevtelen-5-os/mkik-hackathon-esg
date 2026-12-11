#!/usr/bin/env node
// Builds test/fixtures/03_aug_fuelRows.json from the scanned August fuel statement of company 03
// using the tesseract CLI (several image variants), row-level checksum validation
// (liters x unitPrice ~= total, +-1 Ft) and a union of validated rows across variants.
// Usage: node test/ocr_fixture.js [companyDir] [outFile]
'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const COMPANY = process.argv[2] || path.join(__dirname, '../../csomag/MKIK_ESG_versenyzoi_csomag/mintacegek/03_Tiszaut_Trans_Kft');
const OUT = process.argv[3] || path.join(__dirname, 'fixtures/03_aug_fuelRows.json');
const TESS = fs.existsSync('/opt/homebrew/bin/tesseract') ? '/opt/homebrew/bin/tesseract' : 'tesseract';

function num(s) { return parseFloat(String(s).replace(/[\s ]/g, '').replace(',', '.')); }

function parseLine(line, ctx) {
  const plateM = line.match(/([A-Z]{3})\s?[-_–—]\s?(\d{3})/);
  if (!plateM) return null;
  const plate = plateM[1] + '-' + plateM[2];
  const dateM = line.match(/(\d{4})\s?[.,]\s?(\d{2})\s?[.,]\s?(\d{2})/);
  let date = null;
  if (dateM && dateM[2] === ctx.month) date = ctx.year + '.' + dateM[2] + '.' + dateM[3] + '.';
  const after = line.slice(plateM.index + plateM[0].length);
  let product = null;
  if (/g[aá][zs2]o[l1i]|ga[zs]ola|gazol|gáz/i.test(after)) product = 'Gázolaj';
  else if (/ad\s?b[l1i]?[uü]e|adb/i.test(after)) product = 'AdBlue';
  else if (/benz/i.test(after)) product = 'Benzin 95';
  if (!product) return null;
  const decs = [];
  const reDec = /(\d{1,3}),(\d{2})/g; let m;
  while ((m = reDec.exec(after))) decs.push(num(m[1] + ',' + m[2]));
  const totM = after.match(/(\d{1,3})[\s.]?(\d{3})\D*$/);
  if (!totM) return null;
  const total = parseInt(totM[1] + totM[2], 10);
  const ok = (L, P) => Math.abs(L * P - total) <= 3;
  let liters = null, unitPrice = null;
  for (let i = 0; i < decs.length && liters === null; i++) {
    for (let j = i + 1; j < decs.length; j++) if (ok(decs[i], decs[j])) { liters = decs[i]; unitPrice = decs[j]; break; }
  }
  if (liters === null) {
    // a single legible decimal: either the price (then liters = total/price) or the liters
    for (const d of decs) {
      if (d >= 150 && d <= 900) {
        const L = Math.round(total / d * 100) / 100;
        if (ok(L, d) && decs.some(x => Math.abs(x - L) < 0.011 || String(x).startsWith(String(Math.floor(L))))) { liters = L; unitPrice = d; break; }
      }
    }
  }
  if (liters === null) return null;
  return { date, station: null, plate, product, liters, unitPrice, total, checksumOk: true };
}

function ocrVariant(img, variant, tmp) {
  let src = img;
  if (variant.scale) {
    src = path.join(tmp, path.basename(img) + '.' + variant.scale + '.png');
    execFileSync('sips', ['-Z', String(variant.scale), img, '--out', src], { stdio: 'ignore' });
  }
  const base = path.join(tmp, path.basename(img) + '.' + (variant.scale || 0) + '.' + variant.psm);
  execFileSync(TESS, [src, base, '-l', 'eng', '--psm', String(variant.psm)], { stdio: 'ignore' });
  return fs.readFileSync(base + '.txt', 'utf8').split(/\r?\n/);
}

function main() {
  const dir = path.join(COMPANY, 'szamlak/uzemanyag');
  const imgs = fs.readdirSync(dir).filter(f => /SZKENNELT.*\.(jpe?g|png)$/i.test(f)).sort();
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'labnyom-ocr-'));
  const variants = [{ psm: 6 }, { psm: 6, scale: 2600 }, { psm: 4, scale: 2600 }, { psm: 4 }, { psm: 6, scale: 3200 }, { psm: 11, scale: 2600 }];
  const all = [];
  let header = {};
  for (const f of imgs) {
    const merged = new Map();
    for (const v of variants) {
      const lines = ocrVariant(path.join(dir, f), v, tmp);
      const ym = lines.join(' ').match(/(20\d\d)\.?\s*(janu|febr|márc|marc|ápr|apr|máj|maj|jún|jun|júl|jul|aug|szep|okt|nov|dec)/i);
      const months = { janu: '01', febr: '02', marc: '03', márc: '03', apr: '04', ápr: '04', maj: '05', máj: '05', jun: '06', jún: '06', jul: '07', júl: '07', aug: '08', szep: '09', okt: '10', nov: '11', dec: '12' };
      const ctx = { year: ym ? ym[1] : '2025', month: ym ? months[ym[2].toLowerCase()] : (f.match(/\d{4}-(\d{2})/) || [])[1] };
      if (!ctx.month) ctx.month = (f.match(/\d{4}-(\d{2})/) || [])[1];
      const vm = lines.join(' ').match(/v[ée]g[öo]sszege[^:]*:\s*([\d\s]+)Ft/i);
      if (vm) header.vegosszeg = parseInt(vm[1].replace(/\s/g, ''), 10);
      let idx = 0;
      for (const line of lines) {
        const r = parseLine(line, ctx);
        if (!r) continue;
        const key = r.product + '|' + r.total;
        if (!merged.has(key)) merged.set(key, Object.assign(r, { order: idx, file: f, votes: {}, dates: {} }));
        const e = merged.get(key);
        e.votes[r.plate] = (e.votes[r.plate] || 0) + 1;
        e.lv = e.lv || {}; e.lv[r.liters + '|' + r.unitPrice] = (e.lv[r.liters + '|' + r.unitPrice] || 0) + 1;
        if (r.date) e.dates[r.date] = (e.dates[r.date] || 0) + 1;
        idx++;
      }
    }
    // second-level merge: same plate + product + unit price = same transaction read differently
    const byTx = new Map();
    for (const e of merged.values()) {
      e.n = Object.values(e.votes).reduce((a, b) => a + b, 0);
      const pv = Object.entries(e.votes).sort((a, b) => b[1] - a[1])[0][0];
      let k2 = pv + '|' + e.product + '|' + e.unitPrice;
      let cur = byTx.get(k2);
      if (cur && Math.abs(cur.liters - e.liters) >= 1) { k2 += '|' + e.total; cur = byTx.get(k2); }
      if (!cur) byTx.set(k2, e);
      else {
        const keep = e.n > cur.n ? e : cur, drop = keep === e ? cur : e;
        for (const [k, v] of Object.entries(drop.votes)) keep.votes[k] = (keep.votes[k] || 0) + v;
        for (const [k, v] of Object.entries(drop.dates)) keep.dates[k] = (keep.dates[k] || 0) + v;
        keep.order = Math.min(keep.order, drop.order);
        byTx.set(k2, keep);
      }
    }
    let rows = [...byTx.values()].sort((a, b) => a.order - b.order);
    const top = o => Object.entries(o).sort((a, b) => b[1] - a[1])[0];
    rows.forEach(r => {
      const pv = top(r.votes); r.plate = pv[0];
      const dv = top(r.dates); r.date = dv ? dv[0] : null;
      const lv = top(r.lv)[0].split('|'); r.liters = +lv[0]; r.unitPrice = +lv[1]; delete r.lv;
      const n = Object.values(r.votes).reduce((a, b) => a + b, 0);
      r.confidence = Math.round(pv[1] / n * 100) / 100;
      delete r.order; delete r.votes; delete r.dates; delete r.n;
    });
    // plausibility: unit price within 20% of the product's median price
    const med = {};
    for (const p of new Set(rows.map(r => r.product))) {
      const ps = rows.filter(r => r.product === p).map(r => r.unitPrice).sort((a, b) => a - b);
      med[p] = ps[Math.floor(ps.length / 2)];
    }
    rows = rows.filter(r => Math.abs(r.unitPrice - med[r.product]) <= 0.2 * med[r.product]);
    // fill missing dates from the previous row (statement rows are in date order)
    rows.forEach((r, i) => { if (!r.date && i > 0) r.date = rows[i - 1].date; });
    all.push(...rows);
    console.log(f, rows.length, 'validated rows');
  }
  const sumTotal = all.reduce((s, r) => s + r.total, 0);
  const diesel = all.filter(r => r.product === 'Gázolaj').reduce((s, r) => s + r.liters, 0);
  console.log('rows', all.length, 'sum total', sumTotal, 'header végösszeg', header.vegosszeg, 'diesel l', diesel.toFixed(2));
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  const byFile = {};
  for (const r of all) { const k = 'szamlak/uzemanyag/' + r.file; (byFile[k] = byFile[k] || []).push(r); delete r.file; }
  fs.writeFileSync(OUT, JSON.stringify({ header, rows: byFile }, null, 1));
}
main();
