// Re-runs parseFuelStatement on a saved headless OCR result (fast parser iteration, Node only).
const O = require('../../src/ocr.js');
const r = require('./' + (process.argv[2] || 'raw_ocr_result.json'));
const p = O.parseFuelStatement(r.pages);
if (process.argv[3]) p.rows.filter(x => x.status !== 'ok' && (process.argv[3] === 'all' || x.status === 'ellenorizendo')).forEach(x => console.log(x.page, x.line, x.status, x.date, x.plate, x.product, x.liters, x.unitPrice, x.total, x.how, '|', x.reasons.join('; '), '|', x.raw));
console.log(JSON.stringify(Object.assign({}, p.summary, { byProduct: undefined }), null, 0), p.header, JSON.stringify(p.reconciliation));
module.exports = p;
