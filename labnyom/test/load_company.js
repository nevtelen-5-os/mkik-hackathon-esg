// Node loader: walks a company folder and builds Doc[] per CONTRACT.md (pdf via pdf.js, xlsx via SheetJS, json).
'use strict';
const fs = require('fs');
const path = require('path');
const { extractPdf } = require('../src/pdftext.js');

function requireXlsx() {
  const tries = ['xlsx', path.join(__dirname, '..', 'node_modules', 'xlsx'), '/Users/patrik/hackx/work/node_modules/xlsx'];
  for (const t of tries) { try { return require(t); } catch (e) { /* next */ } }
  throw new Error('SheetJS (xlsx) not found');
}

function walk(dir, base, out) {
  for (const name of fs.readdirSync(dir).sort()) {
    if (name.startsWith('.')) continue;
    const full = path.join(dir, name);
    const rel = base ? base + '/' + name : name;
    if (fs.statSync(full).isDirectory()) walk(full, rel, out);
    else out.push({ full, rel });
  }
  return out;
}

async function loadCompany(dir, { fuelRowFixtures = {} } = {}) {
  const XLSX = requireXlsx();
  const docs = [];
  for (const { full, rel } of walk(dir, '', [])) {
    const ext = path.extname(rel).toLowerCase();
    if (/tulajdonosi_valaszok\.md$/i.test(rel)) continue; // the tool must ASK, never read this file
    if (ext === '.pdf') {
      docs.push({ path: rel, type: 'pdf', pages: await extractPdf(full) });
    } else if (ext === '.xlsx' || ext === '.xls') {
      const wb = XLSX.read(fs.readFileSync(full), { type: 'buffer', cellDates: false });
      const sheets = {};
      for (const sn of wb.SheetNames) sheets[sn] = XLSX.utils.sheet_to_json(wb.Sheets[sn], { header: 1, raw: true, defval: '' });
      docs.push({ path: rel, type: 'xlsx', sheets });
    } else if (ext === '.json') {
      docs.push({ path: rel, type: 'json', json: JSON.parse(fs.readFileSync(full, 'utf8')) });
    } else if (['.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp', '.webp'].includes(ext)) {
      const d = { path: rel, type: 'image' };
      const fx = fuelRowFixtures[rel];
      if (fx) d.fuelRows = fx;
      docs.push(d);
    } else if (ext === '.md') {
      docs.push({ path: rel, type: 'md' });
    } else {
      docs.push({ path: rel, type: 'other' });
    }
  }
  return docs;
}

module.exports = { loadCompany, walk };
