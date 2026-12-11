/*
 * Lábnyom – pdf.js text items -> layout-like lines (similar to `pdftotext -layout`).
 * UMD: browser global `LabnyomPdfText`, Node `require('./pdftext.js')`.
 *
 * pageToLines(items): items are pdf.js getTextContent().items
 *   ({str, transform:[a,b,c,d,x,y], width, height, hasEOL}).
 * Items are grouped into rows by baseline y, sorted by x, and joined:
 *   - touching runs are concatenated,
 *   - a normal word gap becomes one space,
 *   - a column gap becomes >= 3 spaces (proportional to the gap width),
 * so "Label    value" style parsing works the same as on pdftotext -layout output.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.LabnyomPdfText = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function itemFontSize(it) {
    var t = it.transform || [1, 0, 0, 1, 0, 0];
    var fs = Math.sqrt(t[2] * t[2] + t[3] * t[3]) || it.height || 10;
    return fs > 0 ? fs : 10;
  }

  function pageToLines(items) {
    var runs = [];
    (items || []).forEach(function (it) {
      if (!it || typeof it.str !== 'string') return;
      if (it.str === '' ) return;
      var t = it.transform || [1, 0, 0, 1, 0, 0];
      runs.push({ str: it.str, x: t[4], y: t[5], w: it.width || 0, fs: itemFontSize(it) });
    });
    // Drop whitespace-only runs (they only carry spacing, which we recompute).
    runs = runs.filter(function (r) { return r.str.trim() !== ''; });
    // Group by baseline: top-to-bottom (pdf y grows upward).
    runs.sort(function (a, b) { return b.y - a.y || a.x - b.x; });
    var rows = [];
    runs.forEach(function (r) {
      var row = null;
      for (var i = rows.length - 1; i >= 0 && i >= rows.length - 3; i--) {
        var tol = Math.max(1.5, Math.min(rows[i].fs, r.fs) * 0.45);
        if (Math.abs(rows[i].y - r.y) <= tol) { row = rows[i]; break; }
      }
      if (!row) { row = { y: r.y, fs: r.fs, runs: [] }; rows.push(row); }
      row.runs.push(r);
    });
    var lines = [];
    rows.forEach(function (row) {
      row.runs.sort(function (a, b) { return a.x - b.x; });
      var out = '';
      var prevEnd = null;
      row.runs.forEach(function (r) {
        if (prevEnd === null) {
          out = r.str;
        } else {
          var gap = r.x - prevEnd;
          var fs = r.fs || 10;
          if (gap < fs * 0.12) out += r.str;
          else if (gap < fs * 1.1) out += ' ' + r.str;
          else out += new Array(Math.max(3, Math.round(gap / (fs * 0.5))) + 1).join(' ') + r.str;
        }
        var end = r.x + r.w;
        prevEnd = prevEnd === null ? end : Math.max(prevEnd, end);
      });
      lines.push(out.replace(/\s+$/, ''));
    });
    return lines;
  }

  /** Node only: extract a PDF file into Doc.pages using pdfjs-dist (3.x legacy CJS or 4.x ESM). */
  async function extractPdf(path, pdfjsLib) {
    var fs = require('fs');
    var lib = pdfjsLib || loadPdfjsNode();
    if (lib && typeof lib.then === 'function') lib = await lib;
    var data = new Uint8Array(fs.readFileSync(path));
    var doc = await lib.getDocument({ data: data, disableWorker: true, isEvalSupported: false, useSystemFonts: false, verbosity: 0 }).promise;
    var pages = [];
    for (var p = 1; p <= doc.numPages; p++) {
      var page = await doc.getPage(p);
      var tc = await page.getTextContent();
      pages.push({ lines: pageToLines(tc.items) });
    }
    if (doc.destroy) await doc.destroy();
    return pages;
  }

  function loadPdfjsNode() {
    var candidates = ['pdfjs-dist/legacy/build/pdf.js', 'pdfjs-dist/build/pdf.js'];
    for (var i = 0; i < candidates.length; i++) {
      try { return require(candidates[i]); } catch (e) { /* try next */ }
    }
    return import('pdfjs-dist/legacy/build/pdf.mjs');
  }

  return { pageToLines: pageToLines, extractPdf: extractPdf };
});
