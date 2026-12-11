/* Lábnyom – UI. Minden feldolgozás ebben a böngészőben történik; hálózat nincs (CSP + őrök). */
(function () {
  'use strict';

  // ------------------------------------------------------------ helpers
  var $ = function (id) { return document.getElementById(id); };
  function h(tag, attrs, kids) {
    var el = document.createElement(tag);
    if (attrs) for (var k in attrs) {
      if (attrs[k] == null || attrs[k] === false) continue;
      if (k === 'class') el.className = attrs[k];
      else if (k === 'text') el.textContent = attrs[k];
      else if (k === 'html') el.innerHTML = attrs[k];
      else if (k.slice(0, 2) === 'on') el.addEventListener(k.slice(2), attrs[k]);
      else el.setAttribute(k, attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c == null) return; el.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return el;
  }
  function tick() { return new Promise(function (r) { setTimeout(r, 0); }); }
  function lsGet(k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } }
  function deaccent(s) { return String(s).normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  function norm(s) { return deaccent(String(s || '')).toLowerCase().replace(/\s+/g, ' ').trim(); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  var MEZOK = (window.LABNYOM_MEZOK && window.LABNYOM_MEZOK.mezok) || [];
  var FIELD = {}; MEZOK.forEach(function (f) { FIELD[f.id] = f; });
  var KERDOIV = (window.LABNYOM_KERDOIV && window.LABNYOM_KERDOIV.kerdesek) || [];
  var TENYEZOK = (window.LABNYOM_TENYEZOK && window.LABNYOM_TENYEZOK.tenyezok) || {};
  var ANOM_TXT = {}; ((window.LABNYOM_MEZOK && window.LABNYOM_MEZOK.anomalia_kodok) || []).forEach(function (a) { ANOM_TXT[a.kod] = a.jelentes; });
  var GROUPS = [
    ['E', 'Energia'], ['G', 'Kibocsátás'], ['T', 'Telephely'], ['V', 'Víz'], ['H', 'Hulladék'],
    ['M', 'Munkavállalók'], ['S', 'Munkabiztonság'], ['J', 'Bér, képzés'], ['C', 'Korrupció'], ['P', 'Szabályzatok']
  ];

  function roundTo(v, d) { var p = Math.pow(10, d); return Math.round((+v + Number.EPSILON * Math.sign(v)) * p) / p; }
  function fmtNum(v, d) {
    if (v == null || v === '' || isNaN(+v)) return '–';
    return (+v).toLocaleString('hu-HU', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function fmtField(id, v) {
    var f = FIELD[id] || { tipus: 'szam', tizedes: 2 };
    if (v == null) return '–';
    if (f.tipus === 'logikai' || typeof v === 'boolean') return v ? 'igen' : 'nem';
    if (f.tipus === 'egesz') return fmtNum(Math.round(+v), 0);
    return fmtNum(roundTo(+v, f.tizedes), f.tizedes);
  }
  function fmtAny(v) {
    if (typeof v === 'boolean') return v ? 'igen' : 'nem';
    if (typeof v === 'number') return v.toLocaleString('hu-HU', { maximumFractionDigits: 3 });
    return v == null ? '' : String(v);
  }
  // on-screen row names where the official field name reads badly; exports keep the official names
  var ROWNAME = { E07: 'PB-gáz (LPG)', C01: 'Korrupció miatti elítélések', C02: 'Korrupció miatti bírságok', P04: 'Etikai kódex' };
  function rowName(f) { return ROWNAME[f.id] || f.megnevezes; }
  function unit(id) { var u = (FIELD[id] || {}).mertekegyseg; return u && u !== '–' ? u : ''; }

  // ------------------------------------------------------------ network guard (detect · signal · prevent)
  var net = { requests: 0, blocked: [] };
  function hostOf(u) { try { return new URL(u, location.href).host || String(u); } catch (e) { return String(u).slice(0, 80); } }
  function isLocal(u) { u = String(u || ''); return /^(blob:|data:)/i.test(u) || (!/^[a-z][a-z0-9+.-]*:/i.test(u) && location.protocol === 'file:' && false); }
  function signalBlocked(target, how) {
    var host = hostOf(target);
    var last = net.blocked[net.blocked.length - 1];
    if (last && last.host === host && Date.now() - last.t < 1500) return;
    net.blocked.push({ host: host, how: how, t: Date.now() });
    var bar = $('egress');
    bar.textContent = 'Megakadályozott adatküldés: ' + host;
    bar.hidden = false;
    $('netpill').classList.add('alert');
    $('np-log').insertBefore(h('li', { text: new Date().toLocaleTimeString('hu-HU') + ' · ' + host + ' (' + how + ')' }), $('np-log').firstChild);
    updateNetPill();
  }
  function updateNetPill() {
    $('netpill-text').textContent = net.blocked.length ? net.blocked.length + ' küldés megakadályozva' : net.requests ? net.requests + ' hálózati kérés' : 'offline';
    $('np-req').textContent = net.requests;
    $('np-blk').textContent = net.blocked.length;
  }
  document.addEventListener('securitypolicyviolation', function (e) {
    var uri = e.blockedURI || '';
    if (/^(blob|data)/i.test(uri) || uri === 'inline' || uri === 'eval' || uri === 'wasm-eval') return;
    // the browser's own loaders (Firefox FaviconLoader etc.) are not the page sending data
    if (/^(resource|chrome|about):/i.test(e.sourceFile || '')) return;
    signalBlocked(uri || e.violatedDirective, e.violatedDirective || 'CSP');
  });
  // defense in depth: wrap egress APIs so even a CSP-less browser cannot send
  (function guard() {
    var nf = window.fetch;
    if (nf) window.fetch = function (input, init) {
      var u = typeof input === 'string' ? input : (input && input.url) || '';
      if (!/^(blob:|data:)/i.test(u)) { signalBlocked(u, 'fetch'); return Promise.reject(new TypeError('Kamara ESG: hálózati kérés letiltva')); }
      return nf.apply(this, arguments);
    };
    var xo = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (m, u) {
      if (!/^(blob:|data:)/i.test(String(u))) { signalBlocked(u, 'XHR'); throw new Error('Kamara ESG: hálózati kérés letiltva'); }
      return xo.apply(this, arguments);
    };
    if (navigator.sendBeacon) navigator.sendBeacon = function (u) { signalBlocked(u, 'beacon'); return false; };
    if (window.WebSocket) { var WS = window.WebSocket; window.WebSocket = function (u) { signalBlocked(u, 'WebSocket'); throw new Error('Kamara ESG: hálózati kérés letiltva'); }; window.WebSocket.prototype = WS.prototype; }
  })();
  try {
    // a request only counts if data actually left/arrived (a CSP-blocked attempt has no response and is listed as blocked instead)
    var countEntry = function (en) { if (/^(https?|wss?|ftp):/i.test(en.name) && (en.responseStart > 0 || en.transferSize > 0)) { net.requests++; updateNetPill(); } };
    (performance.getEntriesByType('resource') || []).forEach(countEntry);
    new PerformanceObserver(function (l) { l.getEntries().forEach(countEntry); }).observe({ type: 'resource', buffered: false });
  } catch (e) { /* old browser */ }
  updateNetPill();
  var KOLTSEG = window.LABNYOM_KOLTSEG || null;
  function updateCost() {
    var box = $('np-cost'); if (!box) return;
    if (!KOLTSEG || !S || !S.stats) { box.hidden = !KOLTSEG; if (KOLTSEG) renderCostTable(null); return; }
    box.hidden = false;
    var st = S.stats, docs = (S.docs || []).length, secs = ((S.t_extract || 0) + (st.t_ocr || 0)) / 1000;
    $('np-run').innerHTML = '';
    [['Dokumentum', fmtNum(docs, 0)], ['Oldal', fmtNum(st.pages, 0)], ['Ebből OCR (szkennelt)', fmtNum(st.ocrPages, 0)], ['Idő', fmtNum(secs, 1) + ' mp'], ['API-hívás', '0'], ['Költség', '0 Ft']].forEach(function (x) {
      $('np-run').appendChild(h('dt', { text: x[0] })); $('np-run').appendChild(h('dd', { text: x[1] }));
    });
    renderCostTable({ pages: st.pages, docs: docs, ocrPages: st.ocrPages });
  }
  function renderCostTable(run) {
    var t = $('np-ctab'); t.innerHTML = '';
    var a = KOLTSEG.atlag || {};
    var pages = run ? run.pages : (a.dokumentum_per_ceg || 0) * (a.oldal_per_dokumentum || 1);
    var docs = run ? run.docs : (a.dokumentum_per_ceg || 0);
    $('np-cost-cap').textContent = run ? 'Ugyanez a futás (' + fmtNum(pages, 0) + ' oldal) máshol:' : 'Egy átlagos cég (' + fmtNum(pages, 0) + ' oldal) máshol:';
    var rows = (KOLTSEG.opciok || []).map(function (o) {
      var ft = o.ft_per_oldal != null ? pages * o.ft_per_oldal : o.ft_per_dokumentum != null ? docs * o.ft_per_dokumentum : o.ft_per_ceg;
      return { nev: o.nev, ft: ft, eu: o.eu, regio: o.regio };
    }).filter(function (r) { return r.ft != null; }).sort(function (x, y) { return x.ft - y.ft; });
    rows.unshift({ nev: (KOLTSEG.labnyom && KOLTSEG.labnyom.nev) || 'Kamara ESG (ez a gép)', ft: 0, eu: true, regio: 'helyben', me: true });
    t.appendChild(h('tr', null, [h('th', { text: 'Megoldás' }), h('th', { text: 'Adat helye' }), h('th', { class: 'n', text: 'Költség' })]));
    rows.forEach(function (r) {
      var short = function (x) { return String(x || '').split(' (')[0].split(' – ')[0 === 1 ? 1 : 0]; };
      var reg = String(r.regio || '').split(' (')[0];
      t.appendChild(h('tr', { class: r.me ? 'me' : '' }, [h('td', { text: String(r.nev).split(' (')[0], title: r.nev }), h('td', { class: r.eu ? '' : 'noeu', title: r.regio || '', text: r.me ? 'ez a gép' : r.eu ? 'EU' : 'nem EU' }), h('td', { class: 'n', text: fmtNum(r.ft, r.ft > 0 && r.ft < 10 ? 1 : 0) + ' Ft' })]));
    });
    $('np-cost-src').textContent = KOLTSEG.frissitve ? 'Árak: ' + KOLTSEG.frissitve + (KOLTSEG.arfolyam ? ' · ' + (typeof KOLTSEG.arfolyam === 'object' ? Object.keys(KOLTSEG.arfolyam).map(function (k) { return '1 ' + k.split('_')[0] + ' = ' + fmtNum(KOLTSEG.arfolyam[k], 2) + ' Ft'; }).join(' · ') : KOLTSEG.arfolyam) : '') : '';
  }
  updateCost();
  $('netpill').onclick = function (ev) { ev.stopPropagation(); updateCost(); $('netpanel').hidden = !$('netpanel').hidden; };
  document.addEventListener('click', function (e) { if (!$('netpanel').hidden && !$('netpanel').contains(e.target) && e.target !== $('netpill')) $('netpanel').hidden = true; });
  $('np-test').onclick = function () {
    // demonstráció: egy kliensoldali "felhő-AI" hívás – a böngésző nem engedi ki
    var img = new Image(); img.src = 'https://api.us-cloud-ai.example.com/v1/upload?ceg=demo';
    try { window.fetch('https://api.us-cloud-ai.example.com/v1/upload', { method: 'POST', body: 'demo' }).catch(function () {}); } catch (e) {}
  };

  // ------------------------------------------------------------ state
  var S = {
    step: 'start', root: '', cegId: null, files: [], blobs: {}, docs: [], docByPath: {},
    answers: {}, result: null, qi: 0, tab: 'E', ref: null, ocrPending: 0, lastDrawer: null, flash: {}, prevDisp: {}
  };
  function setStep(step) {
    S.step = step;
    $('screen-doc').hidden = step === 'review';
    $('screen-review').hidden = step !== 'review';
    document.body.classList.toggle('is-empty', step === 'start');
    $('lead-start').hidden = step !== 'start';
    $('lead-run').hidden = step === 'start';
    $('btn-new').hidden = step === 'start';
    if (step === 'start') window.scrollTo(0, 0);
  }

  // ------------------------------------------------------------ file intake
  function typeOf(path) {
    var e = (path.split('.').pop() || '').toLowerCase();
    if (e === 'pdf') return 'pdf';
    if (e === 'xlsx' || e === 'xls' || e === 'xlsm' || e === 'ods' || e === 'csv') return 'xlsx';
    if (/^(jpe?g|png|tiff?|bmp|gif|webp)$/.test(e)) return 'image';
    if (e === 'json') return 'json';
    if (e === 'md' || e === 'txt') return 'md';
    return 'other';
  }
  // entries: [{path, file|bytes}] with full relative paths
  function normaliseEntries(entries) {
    entries = entries.filter(function (e) { var n = e.path.split('/').pop(); return n && n[0] !== '.' && n !== 'Thumbs.db' && e.path.indexOf('__MACOSX') < 0; });
    // strip common top-level folder
    var first = entries.length ? entries[0].path.split('/') : [];
    var root = '';
    if (first.length > 1 && entries.every(function (e) { return e.path.split('/')[0] === first[0]; })) {
      root = first[0];
      entries.forEach(function (e) { e.path = e.path.slice(root.length + 1); });
    }
    entries.sort(function (a, b) { return a.path.localeCompare(b.path); });
    return { root: root, entries: entries };
  }
  function readEntryTree(item) {
    return new Promise(function (resolve) {
      var out = [];
      function walk(entry, prefix) {
        return new Promise(function (res) {
          if (entry.isFile) entry.file(function (f) { out.push({ path: prefix + f.name, file: f }); res(); }, function () { res(); });
          else if (entry.isDirectory) {
            var rd = entry.createReader(), all = [];
            (function more() {
              rd.readEntries(function (ents) {
                if (!ents.length) return Promise.all(all.map(function (en) { return walk(en, prefix + entry.name + '/'); })).then(res);
                all = all.concat(Array.prototype.slice.call(ents)); more();
              }, function () { res(); });
            })();
          } else res();
        });
      }
      walk(item, '').then(function () { resolve(out); });
    });
  }
  function unzipFile(file) {
    return file.arrayBuffer().then(function (buf) {
      var files;
      try { files = window.fflate.unzipSync(new Uint8Array(buf)); }
      catch (e) { startError('Ezt a ZIP fájlt nem tudom kibontani (sérült vagy jelszóval védett). Csomagold ki, és húzd ide a mappát!'); return { root: '', entries: [], failed: true }; }
      var out = [];
      Object.keys(files).forEach(function (p) { if (!/\/$/.test(p)) out.push({ path: p, bytes: files[p] }); });
      var base = file.name.replace(/\.zip$/i, '');
      if (!out.length) { startError('Ez a ZIP fájl üres.'); return { root: '', entries: [], failed: true }; }
      var n = normaliseEntries(out);
      if (!n.root) n.root = base;
      return n;
    });
  }
  function startError(msg) {
    setStep('start');
    var el = $('start-err'); el.textContent = msg; el.hidden = false;
  }
  function kindOf(path) {
    var t = typeOf(path), n = path.split('/').pop();
    if (/tulajdonosi_valaszok\.md$/i.test(path)) return 'skip';
    if (t === 'pdf') return 'pdf'; if (t === 'xlsx') return 'xlsx'; if (t === 'image') return 'image';
    if (t === 'json') return 'json';
    return 'unknown';
  }
  function summaryText(entries) {
    var c = { pdf: 0, xlsx: 0, image: 0, json: 0, unknown: 0, skip: 0 };
    entries.forEach(function (e) { c[kindOf(e.path)]++; });
    var parts = [];
    if (c.pdf) parts.push(c.pdf + ' számla');
    if (c.xlsx) parts.push(c.xlsx + ' táblázat');
    if (c.image) parts.push(c.image + ' szkennelt');
    if (c.json) parts.push(c.json + ' cégadat');
    if (c.unknown) parts.push(c.unknown + ' kihagyva');
    return { text: [entries.length + ' fájl'].concat(parts).join(' · '), c: c };
  }
  function startWith(n) {
    $('start-err').hidden = true;
    if (!n.entries.length) { startError('Ebben a mappában nem találtam egyetlen fájlt sem. Biztos, hogy a céged mappáját választottad? Abban vannak a számlák (PDF) és a táblázatok (Excel).'); return; }
    // reference JSON in the drop → self-check, not input
    var refs = n.entries.filter(function (e) { return /referencia.*\.json$/i.test(e.path); });
    n.entries = n.entries.filter(function (e) { return refs.indexOf(e) < 0; });
    refs.forEach(function (e) { readBytes(e).then(function (b) { try { setRef(JSON.parse(new TextDecoder().decode(b))); } catch (x) {} }); });
    if (!n.entries.length) return;
    var sm = summaryText(n.entries);
    if (!sm.c.pdf && !sm.c.xlsx && !sm.c.image && !sm.c.json) { startError('Ezek között nincs számla (PDF), táblázat (Excel) vagy szkennelt kép, ezért nem tudok mit kiszámolni. Válaszd ki a céged mappáját!'); return; }
    process(n.root, n.entries);
  }
  function readBytes(e) {
    if (e.bytes) return Promise.resolve(e.bytes);
    return e.file.arrayBuffer().then(function (b) { e.bytes = new Uint8Array(b); return e.bytes; });
  }

  ['dragenter', 'dragover'].forEach(function (ev) { document.addEventListener(ev, function (e) { e.preventDefault(); document.body.classList.add('over'); }); });
  document.addEventListener('dragleave', function (e) { if (!e.relatedTarget) document.body.classList.remove('over'); });
  document.addEventListener('drop', function (e) {
    e.preventDefault(); document.body.classList.remove('over');
    var dt = e.dataTransfer, items = dt.items ? Array.prototype.slice.call(dt.items) : [];
    var entries = items.map(function (it) { return it.webkitGetAsEntry ? it.webkitGetAsEntry() : null; }).filter(Boolean);
    var files = Array.prototype.slice.call(dt.files || []);
    if (S.step === 'result' && files.length === 1 && /\.json$/i.test(files[0].name)) {
      files[0].text().then(function (t) { try { setRef(JSON.parse(t)); } catch (x) {} });
      return;
    }
    if (files.length === 1 && /\.zip$/i.test(files[0].name)) { unzipFile(files[0]).then(function (n) { if (!n.failed) startWith(n); }); return; }
    if (entries.length) {
      Promise.all(entries.map(readEntryTree)).then(function (lists) {
        var all = [].concat.apply([], lists);
        var n = normaliseEntries(all);
        if (!n.root && entries.length === 1 && entries[0].isDirectory) n.root = entries[0].name;
        startWith(n);
      });
    } else if (files.length) startWith(normaliseEntries(files.map(function (f) { return { path: f.name, file: f }; })));
  });
  $('pick-dir').onclick = function () { $('in-dir').click(); };
  $('drop').onclick = function (e) { if (e.target.closest('button, .start-err')) return; $('in-dir').click(); };
  $('drop').onkeydown = function (e) { if (e.target === this && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); $('in-dir').click(); } };
  $('pick-zip').onclick = function () { $('in-zip').click(); };
  $('in-dir').onchange = function () {
    var fs = Array.prototype.slice.call(this.files);
    startWith(normaliseEntries(fs.map(function (f) { return { path: f.webkitRelativePath || f.name, file: f }; })));
    this.value = '';
  };
  $('in-zip').onchange = function () { if (this.files[0]) unzipFile(this.files[0]).then(function (n) { if (!n.failed) startWith(n); }); this.value = ''; };
  $('pick-files').onclick = function () { $('in-files').click(); };
  $('in-files').onchange = function () {
    var fs = Array.prototype.slice.call(this.files);
    if (fs.length === 1 && /\.zip$/i.test(fs[0].name)) unzipFile(fs[0]).then(function (n) { if (!n.failed) startWith(n); });
    else startWith(normaliseEntries(fs.map(function (f) { return { path: f.name, file: f }; })));
    this.value = '';
  };
  $('btn-new').onclick = function () { closeDrawer(); S.root = ''; S.result = null; S.ref = null; S.docs = []; S.review = null; S.extractDone = false; S.ocrPending = 0; $('filelist').hidden = true; $('all').open = false; $('proc-bar').style.width = '0'; setStep('start'); renderDoc(); };
  $('brand').onclick = function () { if (S.step === 'start') return; $('btn-new').click(); };

  // test hook: window.__labnyomLoadFiles([{path, bytes|file}] | File[])
  window.__labnyomLoadFiles = function (arr, root) {
    var list = Array.prototype.map.call(arr, function (x) {
      if (x instanceof File) return { path: x.webkitRelativePath || x.name, file: x };
      return { path: x.path, bytes: x.bytes instanceof Uint8Array ? x.bytes : new Uint8Array(x.bytes) };
    });
    var n = normaliseEntries(list); if (root) n.root = root;
    startWith(n);
  };

  // ------------------------------------------------------------ extraction
  var pdfjs = window.pdfjsLib;
  (function setupPdfWorker() {
    if (!pdfjs) return;
    var src = document.getElementById('pdfjs-worker-src');
    if (!src) return;
    try {
      var url = URL.createObjectURL(new Blob([src.textContent], { type: 'text/javascript' }));
      var w = new Worker(url); w.terminate();
      pdfjs.GlobalWorkerOptions.workerSrc = url;
    } catch (e) {
      // no blob workers → run pdf.js in the page (fake worker)
      var s = document.createElement('script'); s.textContent = src.textContent; document.head.appendChild(s);
    }
  })();

  function pdfLines(items) {
    if (window.LabnyomPdfText && LabnyomPdfText.pageToLines) return LabnyomPdfText.pageToLines(items);
    var rows = [];
    items.forEach(function (it) {
      if (!it.str) return;
      var y = Math.round(it.transform[5]);
      var r = rows.find(function (r) { return Math.abs(r.y - y) < 2; });
      if (!r) { r = { y: y, its: [] }; rows.push(r); }
      r.its.push(it);
    });
    rows.sort(function (a, b) { return b.y - a.y; });
    return rows.map(function (r) {
      r.its.sort(function (a, b) { return a.transform[4] - b.transform[4]; });
      var s = '', end = null;
      r.its.forEach(function (it) { var x = it.transform[4]; if (end != null) s += x - end > 12 ? '   ' : x - end > 1 ? ' ' : ''; s += it.str; end = x + it.width; });
      return s;
    });
  }
  var pdfCache = {};
  function openPdf(path) {
    if (!pdfCache[path]) pdfCache[path] = pdfjs.getDocument({ data: S.blobs[path].slice(), isEvalSupported: false, disableFontFace: false, verbosity: 0 }).promise;
    return pdfCache[path];
  }
  function extractPdf(path) {
    return openPdf(path).then(function (doc) {
      var pages = [], p = 1;
      function next() {
        if (p > doc.numPages) return pages;
        return doc.getPage(p).then(function (pg) { return pg.getTextContent(); }).then(function (tc) { pages.push({ lines: pdfLines(tc.items) }); p++; return next(); });
      }
      return next();
    });
  }
  function extractXlsx(path) {
    var wb = XLSX.read(S.blobs[path], { type: 'array', cellDates: false });
    var sheets = {};
    wb.SheetNames.forEach(function (n) { sheets[n] = XLSX.utils.sheet_to_json(wb.Sheets[n], { header: 1, raw: true, defval: '' }); });
    var offs = {};
    wb.SheetNames.forEach(function (n) { var ref = wb.Sheets[n]['!ref']; offs[n] = ref ? XLSX.utils.decode_range(ref).s.r : 0; });
    return { sheets: sheets, rowOffset: offs };
  }

  function fileRow(path, type) {
    var li = h('li', { 'data-p': path }, [h('span', { class: 'p', text: path }), h('span', { class: 's', text: 'várakozik' })]);
    $('files').appendChild(li);
    return {
      set: function (txt, cls) { li.querySelector('.s').textContent = txt; li.className = cls || ''; },
      bar: function (p) { var b = li.querySelector('.bar'); if (!b) { b = h('div', { class: 'bar' }, [h('i')]); li.appendChild(b); } b.firstChild.style.width = Math.round(p * 100) + '%'; if (p >= 1) b.remove(); }
    };
  }

  function process(root, entries) {
    S.root = root || ''; S.stats = { docs: 0, pages: 0, ocrPages: 0, t_ocr: 0 }; S.bad = []; S.files = entries; S.statements = []; S.review = null; S.blobs = {}; S.docs = []; S.docByPath = {}; S.ref = S.ref || null; pdfCache = {};
    var m = /^(\d{2})[_\s-]/.exec(S.root); S.cegId = m ? m[1] : null;
    S.result = null; S.extractDone = false; S.prevDisp = {}; S.flash = {}; S.ocrPending = 0; S.qcur = null; S.skipped = {};
    setStep('proc');
    $('proc-bar').classList.remove('done'); $('files').innerHTML = ''; $('filelist').hidden = false; $('filelist').open = false;
    $('proc-what').textContent = entries.length + ' fájl';
    S.answers = Object.assign({}, lsGet(answersKey()) || {});
    renderDoc();
    var t0 = performance.now();
    var rows = {}, images = [];
    entries.forEach(function (e) { rows[e.path] = fileRow(e.path, typeOf(e.path)); });
    var done = 0, total = entries.length;
    function prog() { done++; $('proc-bar').style.width = Math.round(done / total * 100) + '%'; $('proc-sum').textContent = ' · ' + done + ' / ' + total; }
    var chain = Promise.resolve();
    entries.forEach(function (e) {
      chain = chain.then(function () { return readBytes(e); }).then(function (bytes) {
        var path = e.path, type = typeOf(path), r = rows[path];
        S.blobs[path] = bytes;
        if (/tulajdonosi_valaszok\.md$/i.test(path)) { r.set('kihagyom – ezt inkább megkérdezem tőled', 'skip'); prog(); return; }
        if (kindOf(path) === 'unknown') { r.set('nem tudom, mi ez — kihagyom', 'skip'); prog(); return; }
        if (type === 'xlsx' && /\.xlsx$|\.xlsm$/i.test(path) && !(bytes[0] === 0x50 && bytes[1] === 0x4b)) { r.set('sérült táblázat — kihagyom', 'err'); S.bad.push(path); prog(); return; }
        if (type === 'pdf' && !(bytes[0] === 0x25 && bytes[1] === 0x50 && bytes[2] === 0x44 && bytes[3] === 0x46)) { r.set('sérült PDF — kihagyom', 'err'); S.bad.push(path); prog(); return; }
        if (type === 'image') { images.push(path); r.set('OCR sorban', ''); prog(); return; }
        var doc = { path: path, type: type };
        var p;
        if (type === 'pdf') p = extractPdf(path).then(function (pages) { doc.pages = pages; r.set(pages.length + ' oldal · ' + pages.reduce(function (a, p) { return a + p.lines.length; }, 0) + ' sor', 'ok'); });
        else if (type === 'xlsx') p = Promise.resolve().then(function () { var x = extractXlsx(path); doc.sheets = x.sheets; doc.rowOffset = x.rowOffset; r.set(Object.keys(x.sheets).length + ' munkalap · ' + Object.keys(x.sheets).reduce(function (a, k) { return a + x.sheets[k].length; }, 0) + ' sor', 'ok'); });
        else if (type === 'json') p = Promise.resolve().then(function () { doc.json = JSON.parse(new TextDecoder().decode(bytes)); r.set('adatok', 'ok'); });
        else if (type === 'md') p = Promise.resolve().then(function () { doc.text = new TextDecoder().decode(bytes); r.set('szöveg', 'ok'); });
        else p = Promise.resolve().then(function () { r.set('nem feldolgozható', 'skip'); });
        return p.then(function () { S.docs.push(doc); S.docByPath[path] = doc; S.stats.pages += doc.pages ? doc.pages.length : 1; liveUpdate(path); }, function (err) {
          var nm = err && (err.name || '') || '', msg = String(err && err.message || err);
          r.set(/Password/i.test(nm + msg) ? 'jelszóval védett — nem tudom megnyitni, kihagyom' : type === 'json' ? 'hibás adatfájl — kihagyom' : 'sérült fájl — nem tudom megnyitni, kihagyom', 'err');
          S.bad.push(path);
        })
          .then(function () { prog(); return tick(); });
      });
    });
    chain.then(function () {
      S.t_extract = performance.now() - t0;
      if (!S.docs.length && !images.length) { startError('Egyik fájlt sem tudtam megnyitni (sérültek vagy jelszóval védettek). Próbáld újra a céged eredeti mappájával!'); return; }
      $('proc-sum').textContent = S.bad.length ? ' · ' + S.bad.length + ' sérült' : '';
      if (images.length) { S.ocrTotal = images.length; S.ocrDone = 0; S.ocrPending = images.length; runOcr(images, rows); }
      S.extractDone = true; $('proc-bar').classList.add('done');
      recompute();
      if (S.bad.length) { $('filelist').open = true; }
      gotoQuestionsOrResult();
    });
  }
  function answersKey() { return 'labnyom:answers:' + (S.cegId || norm(S.root)); }

  // OCR runs in the background; the owner answers questions meanwhile
  function runOcr(paths, rows) {
    if (!window.LabnyomOCR) { paths.forEach(function (p) { rows[p].set('OCR modul hiányzik', 'err'); var d = { path: p, type: 'image', ocr: { pages: [] } }; S.docs.push(d); S.docByPath[p] = d; }); return; }
    S.ocrPending = paths.length; var tOcr0 = performance.now();
    var done = 0;
    function show(p, frac) { var was = S.ocrDone; S.ocrDone = done; S.ocrFrac = frac; if (was !== done) renderDoc(); }
    var chain = Promise.resolve();
    show(paths[0], 0);
    chain = chain.then(function () { return LabnyomOCR.init({ onProgress: function (e) { show(paths[0], 0.3 * (e.progress || 0)); rows[paths[0]].set('OCR indul…', ''); } }); });
    var results = {};
    paths.forEach(function (p) {
      chain = chain.then(function () {
        rows[p].set('OCR…', '');
        return LabnyomOCR.recognize(new Blob([S.blobs[p]]), { onProgress: function (e) { var f = e.progress || 0; rows[p].bar(f); show(p, f); } })
          .then(function (res) {
            results[p] = res; done++;
            rows[p].bar(1); rows[p].set('OCR · ' + res.lines.length + ' sor · ' + Math.round(res.confidence || 0) + '%', 'ok');
          }, function (err) { done++; results[p] = { lines: [], confidence: 0, error: String(err && err.message || err) }; rows[p].set('OCR hiba', 'err'); });
      });
    });
    chain.then(function () {
      // group scanned pages of the same statement (…_SZKENNELT_1.oldal.jpg, _2, _3)
      var groups = {};
      paths.forEach(function (p) { var k = p.replace(/_?\d+\.?\s*oldal.*$/i, '').replace(/\.[^.]+$/, ''); (groups[k] = groups[k] || []).push(p); });
      Object.keys(groups).forEach(function (k) {
        var ps = groups[k].sort(function (a, b) { return (parseInt((/(\d+)\.?\s*oldal/i.exec(a) || [0, 0])[1]) - parseInt((/(\d+)\.?\s*oldal/i.exec(b) || [0, 0])[1])) || a.localeCompare(b); });
        var fuel = null;
        if (/uzemanyag|tankol|kivonat|fuel/i.test(k) && LabnyomOCR.parseFuelStatement) {
          try { fuel = LabnyomOCR.parseFuelStatement(ps.map(function (p) { return results[p]; })); }
          catch (e) { try { fuel = LabnyomOCR.parseFuelStatement(ps.map(function (p) { return results[p].lines; })); } catch (e2) { fuel = null; } }
        }
        var group = fuel ? { paths: ps, header: fuel.header, problems: fuel.problems, summary: fuel.summary, reconciliation: fuel.reconciliation } : null;
        if (fuel) S.statements.push({ res: fuel, paths: ps, title: ps[0].split('/').pop().replace(/_?SZKENNELT.*$/i, '').replace(/_/g, ' ') });
        ps.forEach(function (p, i) {
          var r = results[p];
          var d = { path: p, type: 'image', ocr: { pages: [{ lines: r.lines, confidence: r.confidence }] } };
          if (fuel) { d.fuelRows = fuel.rows.filter(function (x) { return (x.bbox ? x.bbox.page : x.page) === i + 1; }); d.fuelGroup = group; }
          S.docs.push(d); S.docByPath[p] = d;
        });
      });
      S.ocrPending = 0; S.stats.t_ocr = performance.now() - tOcr0; S.stats.ocrPages = paths.length; S.stats.pages += paths.length; updateCost();
      S.review = buildReview();
      recompute();
      paths.forEach(function (p) { S.flash[p] = 1; });
      renderDoc({ flashFile: paths[0].split('/').pop().replace(/_?SZKENNELT.*$/i, ' (szkennelt)') });
    });
  }

  // ------------------------------------------------------------ engine
  function recompute() {
    var t0 = performance.now();
    try {
      var docs = S.docs.slice().sort(function (a, b) { return a.path.localeCompare(b.path); });
      S.result = LabnyomEngine.compute(docs, S.answers, { cegId: S.cegId });
    } catch (e) {
      console.error(e);
      S.result = S.result || { cegId: S.cegId, cegnev: S.root, ertekek: {}, anomaliak: [], anomaliaReszletek: [], forrasok: {}, trace: {}, kerdesek: [], hianyzoValaszok: [], figyelmeztetesek: ['Számítási hiba: ' + e.message] };
    }
    S.t_compute = performance.now() - t0;
    markManualInTrace(S.result);
    if (!S.cegId && S.result.cegId) S.cegId = S.result.cegId;
    return S.result;
  }

  // ------------------------------------------------------------ questions (inline in the document)
  function questions() { return (S.result && S.result.kerdesek) || []; }
  function choiceOptions(q) {
    var o = q.opciok || q.valasztasok || q.lehetosegek || q.options;
    if (Array.isArray(o) && o.length) return o.map(function (x) { return typeof x === 'object' ? { v: x.ertek != null ? x.ertek : x.value, l: x.cimke || x.label || String(x.ertek != null ? x.ertek : x.value) } : { v: x, l: String(x) }; });
    if (/^TERMEK:/.test(q.id)) return [{ v: 'gázolaj', l: 'gázolaj' }, { v: 'benzin', l: 'benzin' }, { v: 'lpg', l: 'LPG' }, { v: 'nem', l: 'nem üzemanyag' }];
    return null;
  }
  function missingRequired() { return questions().filter(function (q) { return q.kotelezo && !isAnswered(q) && q.alapertelmezett == null; }); }
  function isAnswered(q) { return S.answers[q.id] !== undefined && S.answers[q.id] !== null && S.answers[q.id] !== ''; }
  // a question "lives" in a field row when it sets exactly that field
  function fieldQ(id) { return questions().find(function (q) { return q.id === id && FIELD[id] && (q.mezok || [id]).indexOf(id) >= 0; }) || null; }
  function extraQs() { return questions().filter(function (q) { return !(FIELD[q.id] && (q.mezok || [q.id]).indexOf(q.id) >= 0); }); }
  // plain-language wording for the fixed owner questions (the engine's own text is the fallback for the rest)
  var QTEXT = {
    P01: { q: 'Van a cégednek írásos környezetvédelmi szabályzata?' },
    P02: { q: 'Van a cégednek ISO 14001 tanúsítványa?', sub: 'Tanúsított környezetirányítási rendszer.' },
    P03: { q: 'Van a cégednek írásos munkavédelmi szabályzata?' },
    P04: { q: 'Van a cégednek etikai kódexe?', sub: 'A korrupcióellenes szabályzat is annak számít.' },
    P05: { q: 'Be tudják jelenteni a dolgozók a visszaéléseket?', sub: 'Erre kijelölt csatornán, például névtelen űrlapon vagy külön e-mail-címen.' },
    P06: { q: 'Adtál a beszállítóidnak magatartási kódexet?', sub: 'Írásos elvárások arról, hogyan működjenek.' },
    C01: { q: 'Hányszor ítélték el a céget korrupció vagy vesztegetés miatt?', zero: 'Egyszer sem' },
    C02: { q: 'Mennyi bírságot kapott a cég korrupció vagy vesztegetés miatt?', unit: 'Ft', zero: 'Nem kapott' },
    T03: { q: 'Van védett természeti terület a telephely 1 km-es körzetében?', sub: 'Például Natura 2000 terület vagy nemzeti park.' }
  };
  function qText(q) { return (QTEXT[q.id] || {}).q || q.kerdes; }
  function answerText(q) {
    var v = S.answers[q.id]; if (v === undefined || v === null || v === '') return '–';
    var o = (choiceOptions(q) || []).find(function (x) { return x.v === v; });
    return o ? o.l : fmtAny(v);
  }
  // the order they are asked in: the required ones first, each group in report order
  function qOrder() {
    var all = MEZOK.map(function (f) { return fieldQ(f.id); }).filter(Boolean).concat(extraQs());
    return all.filter(function (q) { return q.kotelezo; }).concat(all.filter(function (q) { return !q.kotelezo; }));
  }
  function isPending(q) { return !isAnswered(q) && !(S.skipped || {})[q.id]; }
  function focusNextQuestion(fromId) {
    var all = qOrder(), nx = null, i, q;
    var start = fromId ? all.findIndex(function (x) { return x.id === fromId; }) + 1 : 0;
    for (i = 0; i < all.length && !nx; i++) { q = all[(start + i) % all.length]; if (isPending(q)) nx = q; }
    S.qcur = nx ? nx.id : null;
    renderDoc();
    showQMode();
  }
  function openQuestion(id) {
    if (S.skipped) delete S.skipped[id];
    S.qcur = id; renderDoc(); showQMode();
  }
  function skipQuestion(q) {
    if (!q.kotelezo) { S.skipped = S.skipped || {}; S.skipped[q.id] = true; }
    focusNextQuestion(q.id);
  }
  function showQMode() {
    var el = $('qmode'); if (el.hidden) return;
    var r = el.getBoundingClientRect();
    if (r.top < 0 || r.bottom > window.innerHeight) el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    var inp = el.querySelector('input'); if (inp) setTimeout(function () { inp.focus({ preventScroll: true }); inp.select(); }, 30);
  }
  function cssEsc(s) { return String(s).replace(/["\\]/g, '\\$&'); }
  function gotoQuestionsOrResult() {
    setStep(missingRequired().length || questions().some(function (q) { return !isAnswered(q); }) ? 'questions' : 'result');
    focusNextQuestion();
  }
  function saveAnswer(q, v) { S.answers[q.id] = v; lsSet(answersKey(), S.answers); }
  function answer(q, v) {
    saveAnswer(q, v);
    recompute();
    if (!missingRequired().length && S.step === 'questions') S.step = 'result';
    focusNextQuestion(q.id);
  }
  function renderQuestions() { renderDoc(); }
  function finishQuestions() { recompute(); setStep('result'); renderDoc(); }
  // question mode: one question at a time, in full sentences, above the report
  var qmKey = '';
  function renderQMode() {
    var box = $('qmode'), all = qOrder();
    var q = S.result && S.extractDone && S.qcur && S.step !== 'start' ? all.find(function (x) { return x.id === S.qcur; }) : null;
    if (!q) { box.hidden = true; box.innerHTML = ''; qmKey = ''; return; }
    var cur = S.answers[q.id], idx = all.indexOf(q);
    var key = q.id + '|' + JSON.stringify(cur === undefined ? null : cur) + '|' + idx + '/' + all.length;
    if (key === qmKey && !box.hidden) return;
    qmKey = key; box.hidden = false; box.innerHTML = '';
    var t = QTEXT[q.id] || {}, opts = choiceOptions(q), sub = t.q ? t.sub : q.ok;
    box.appendChild(h('div', { class: 'qm-count', text: (idx + 1) + ' / ' + all.length }));
    box.appendChild(h('h2', { class: 'qm-q', text: qText(q) }));
    if (sub) box.appendChild(h('p', { class: 'qm-sub', text: sub }));
    var ctl = h('div', { class: 'qm-ctl' });
    function choice(label, v) { return h('button', { type: 'button', class: 'qm-btn' + (cur === v ? ' sel' : ''), text: label, onclick: function () { answer(q, v); } }); }
    if (opts) opts.forEach(function (o) { ctl.appendChild(choice(o.l, o.v)); });
    else if (q.tipus === 'igen_nem') { ctl.appendChild(choice('Igen', true)); ctl.appendChild(choice('Nem', false)); }
    else {
      var num = q.tipus === 'szam';
      var val0 = cur != null ? cur : (q.alapertelmezett != null ? q.alapertelmezett : '');
      var inp = h('input', { class: 'qm-in' + (num ? ' num' : ''), inputmode: num ? 'decimal' : 'text', autocomplete: 'off', 'aria-label': qText(q), value: val0 === '' ? '' : (num ? String(val0).replace('.', ',') : String(val0)) });
      var submit = function () {
        var raw = inp.value.trim();
        if (raw === '') { if (q.kotelezo) inp.focus(); else skipQuestion(q); return; }
        if (!num) { answer(q, raw); return; }
        var n = parseFloat(raw.replace(/\s/g, '').replace(',', '.'));
        if (isNaN(n)) { inp.classList.add('bad'); inp.focus(); return; }
        answer(q, n);
      };
      inp.addEventListener('input', function () { inp.classList.remove('bad'); });
      inp.addEventListener('keydown', function (e) { e.stopPropagation(); if (e.key === 'Enter') { e.preventDefault(); submit(); } });
      ctl.appendChild(inp);
      var u = t.unit || (num && FIELD[q.id] && !t.q ? unit(q.id) : '');
      if (u) ctl.appendChild(h('span', { class: 'qm-unit', text: u }));
      ctl.appendChild(h('button', { type: 'button', class: 'qm-btn go', text: 'Tovább', onclick: submit }));
      if (t.zero) ctl.appendChild(choice(t.zero, 0));
    }
    box.appendChild(ctl);
    var nav = h('div', { class: 'qm-nav' });
    if (idx > 0) nav.appendChild(h('button', { type: 'button', class: 'link', text: 'Vissza', onclick: function () { openQuestion(all[idx - 1].id); } }));
    if (!q.kotelezo) nav.appendChild(h('button', { type: 'button', class: 'link', id: 'qm-skip', text: 'Kihagyom', onclick: function () { skipQuestion(q); } }));
    if (nav.firstChild) box.appendChild(nav);
  }
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { closeDrawer(); $('netpanel').hidden = true; return; }
    if (S.step === 'start' || S.step === 'review' || e.metaKey || e.ctrlKey || e.altKey) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName || '')) return;
    if ($('drawer').classList.contains('open')) return;
    if (e.key === 'Enter' && (document.activeElement || {}).tagName === 'BUTTON') return;
    var q = S.qcur ? questions().find(function (x) { return x.id === S.qcur; }) : null;
    if (!q) return;
    var k = e.key.toLowerCase(), co = choiceOptions(q);
    if (co && /^[1-9]$/.test(k) && co[+k - 1]) { e.preventDefault(); answer(q, co[+k - 1].v); return; }
    if (!co && q.tipus === 'igen_nem' && (k === 'i' || k === 'y')) { e.preventDefault(); answer(q, true); return; }
    if (!co && q.tipus === 'igen_nem' && k === 'n') { e.preventDefault(); answer(q, false); return; }
    if (k === 'enter') {
      e.preventDefault();
      if (!isAnswered(q) && q.alapertelmezett != null) { answer(q, q.alapertelmezett); return; }
      skipQuestion(q);
    }
  });

  // ------------------------------------------------------------ the document (start = empty report, fills live, becomes the result)
  var OCR_FIELDS = ['E05', 'E06', 'E07', 'E08', 'E10', 'E11', 'G01', 'G03', 'G04'];
  function liveUpdate(path) {
    var t0 = performance.now();
    recompute();
    S.liveMs = (S.liveMs || 0) + performance.now() - t0;
    renderDoc({ flashFile: path.split('/').pop() });
  }
  function shownValue(id) {
    var r = S.result; if (!r || !r.ertekek) return null;
    var v = r.ertekek[id];
    if (v == null) return null;
    if (!S.extractDone) {
      var tr = (r.trace || {})[id];
      var sourced = tr && tr.tetelek && tr.tetelek.length;
      if (!sourced && !(typeof v === 'number' && v !== 0)) return null;
    }
    return v;
  }
  // four headline figures above the report; they count up while the files load, and each opens its own source trail
  var KEYS = [['E08', 'Energia'], ['G03', 'Kibocsátás'], ['V01', 'Víz'], ['H01', 'Hulladék']];
  var keyState = {};
  function renderKeys() {
    var box = $('keys');
    if (!box.firstChild) KEYS.forEach(function (k) {
      box.appendChild(h('button', { class: 'key', type: 'button', 'data-k': k[0], onclick: function () { if (S.result && shownValue(k[0]) != null) openDrawer(k[0]); } }, [
        h('span', { class: 'kl', text: k[1] }), h('span', { class: 'kv' }, [h('span', { class: 'kn', text: '–' }), h('small', { text: unit(k[0]) })])
      ]));
    });
    KEYS.forEach(function (k) {
      var id = k[0], el = box.querySelector('[data-k="' + id + '"]'), v = shownValue(id), dec = Math.min(1, (FIELD[id] || {}).tizedes || 0);
      var kn = el.querySelector('.kn'), st = keyState[id] || (keyState[id] = { cur: 0, to: null, raf: 0 });
      el.querySelector('.kv').classList.toggle('empty', v == null);
      if (v == null) { cancelAnimationFrame(st.raf); st.to = null; st.cur = 0; kn.textContent = '–'; return; }
      if (st.to === +v) return;
      var from = st.cur, t0 = performance.now(); st.to = +v;
      var still = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
      cancelAnimationFrame(st.raf);
      (function step(now) {
        var p = still ? 1 : Math.min(1, Math.max(0, (now - t0) / 450)), e = 1 - Math.pow(1 - p, 3);
        st.cur = from + (st.to - from) * e;
        kn.textContent = fmtNum(st.cur, dec);
        if (p < 1) st.raf = requestAnimationFrame(step);
      })(t0);
    });
  }
  function renderDoc(opt) {
    opt = opt || {};
    var r = S.result;
    $('co').textContent = r && r.cegnev ? r.cegnev : (S.root ? S.root.replace(/^\d+_/, '').replace(/_/g, ' ') : '');
    renderKeys();
    // extra questions block
    var xq = $('xq'); xq.innerHTML = '';
    var ex = r ? extraQs() : [];
    if (ex.length && S.extractDone) {
      xq.appendChild(h('h2', { text: 'Kérdések' }));
      var tq = h('table', { class: 'doc qs' });
      ex.forEach(function (q) {
        tq.appendChild(h('tr', { class: 'f q' + (S.qcur === q.id ? ' cur' : ''), 'data-q': q.id, onclick: function () { openQuestion(q.id); } }, [
          h('td', { class: 'qtext', text: qText(q) }),
          h('td', { class: 'v' + (isAnswered(q) ? '' : ' empty'), text: answerText(q) })
        ]));
      });
      xq.appendChild(tq);
    }
    // the 54 rows
    var t = $('doc'); t.innerHTML = '';
    t.appendChild(h('colgroup', null, ['c-id', 'c-nm', 'c-v', 'c-u', 'c-src'].concat(S.ref ? ['c-chk'] : []).map(function (c) { return h('col', { class: c }); })));
    var sub = r && S.ref ? submission() : null;
    var ocrMsg = S.ocrPending ? 'szkennelt oldal ' + Math.min((S.ocrDone || 0) + 1, S.ocrTotal || 1) + '/' + (S.ocrTotal || 1) : '';
    var pend = pendingReview();
    var newDisp = {};
    GROUPS.forEach(function (g) {
      t.appendChild(h('tr', { class: 'gh' }, [h('th', { colspan: S.ref ? 6 : 5 }, [g[1]])]));
      MEZOK.filter(function (f) { return f.id[0] === g[0]; }).forEach(function (f) {
        var q = r && S.extractDone ? fieldQ(f.id) : null;
        var v = shownValue(f.id);
        if (q && !isAnswered(q) && q.alapertelmezett == null) v = null;
        var disp = v == null ? '–' : fmtField(f.id, v);
        newDisp[f.id] = disp;
        var changed = S.prevDisp && S.prevDisp[f.id] !== undefined && S.prevDisp[f.id] !== disp && disp !== '–';
        if (changed && opt.flashFile) S.flash[f.id] = { file: opt.flashFile, t: Date.now() };
        var fl = S.flash[f.id] && Date.now() - S.flash[f.id].t < 1400 ? S.flash[f.id] : null;
        var src = (r && r.forrasok || {})[f.id] || '';
        var srcCell;
        if (ocrMsg && OCR_FIELDS.indexOf(f.id) >= 0) srcCell = h('td', { class: 'src wait', text: ocrMsg });
        else if (q) srcCell = h('td', { class: 'src', text: isAnswered(q) ? 'a te válaszod' : 'válaszra vár' });
        else if (fl) srcCell = h('td', { class: 'src new', text: fl.file });
        else if (pend && /^(E05|E06|G01)$/.test(f.id)) srcCell = h('td', { class: 'src rev' }, [h('button', { class: 'link amber', type: 'button', onclick: function (e) { e.stopPropagation(); openReview(); }, text: pend + ' szkennelt sor ellenőrzése' })]);
                else srcCell = h('td', { class: 'src', title: src, text: v == null ? '' : src });
        var valCell = h('td', { class: 'v' + (v == null ? ' empty' : '') + (fl ? ' new' : '') + (ocrMsg && OCR_FIELDS.indexOf(f.id) >= 0 ? ' waitv' : ''), text: disp });
        var tr = h('tr', { class: 'f' + (fl && !q ? ' flash' : '') + (q ? ' q' : '') + (q && S.qcur === q.id ? ' cur' : ''), 'data-id': f.id, 'data-q': q ? q.id : null, onclick: function () { if (!r) return; if (q) openQuestion(q.id); else openDrawer(f.id); } }, [
          h('td', { class: 'id', text: f.id }),
          h('td', { class: 'nm', text: rowName(f) }),
          valCell,
          h('td', { class: 'u', text: unit(f.id) }),
          srcCell
        ]);
        if (sub) { var ok = same(f, sub.ertekek[f.id], S.ref.ertekek[f.id]); tr.appendChild(h('td', { class: 'chk ' + (ok ? 'ok' : 'bad'), title: 'Referencia: ' + fmtField(f.id, S.ref.ertekek[f.id]), text: ok ? '✓' : '✗' })); }
        t.appendChild(tr);
      });
    });
    S.prevDisp = newDisp;
    if (Object.keys(S.flash || {}).some(function (k) { return Date.now() - S.flash[k].t < 1400; })) { clearTimeout(S.flashT); S.flashT = setTimeout(function () { renderDoc(); }, 1450); }
    if (r && S.extractDone) { renderAnoms(); renderWhatIf(); } else { $('anoms').innerHTML = ''; $('anoms-all').innerHTML = ''; $('whatif').innerHTML = ''; }
    renderQMode();
    renderNotes();
    renderPdfView();
  }
  function renderNotes() {
    var n = $('notes'); n.innerHTML = '';
    if (!S.result || !S.extractDone) return;
    var mr = missingRequired(), open = questions().filter(function (q) { return !isAnswered(q); }).length;
    renderReady();
    if (mr.length && !S.qcur) n.appendChild(h('div', { class: 'note' }, [h('span', { text: mr.length + ' kérdés vár válaszra' }), h('button', { class: 'link', type: 'button', text: 'Mutasd', onclick: function () { focusNextQuestion(); } })]));
    if (S.ocrPending) n.appendChild(h('div', { class: 'note' }, [h('span', { text: 'Szkennelt oldalak olvasása ' + Math.min((S.ocrDone || 0) + 1, S.ocrTotal) + ' / ' + S.ocrTotal })]));
    var pend = pendingReview();
    if (pend) n.appendChild(h('div', { class: 'note amber' }, [h('span', { text: pend + ' szkennelt sor bizonytalan' + (S.review.gapOpen ? ', a végösszeg nem egyezik' : ', a végösszeg egyezik') }), h('button', { class: 'link', type: 'button', text: 'Ellenőrzöm', onclick: openReview })]));
    renderScore();
  }


  // ------------------------------------------------------------ scanned-row review (OCR ~98%: the human confirms the doubtful rows)
  function rowOk(r) { return r.liters != null && r.unitPrice != null && r.total != null && Math.abs(Math.round(r.liters * r.unitPrice) - r.total) <= 1; }
  function recon(st) {
    var r = st.res, sum = r.rows.reduce(function (a, x) { return a + (+x.total || 0); }, 0);
    var want = r.header && r.header.vegosszeg;
    return { vegosszeg: want, sorokOsszege: sum, elteres: want != null ? want - sum : null };
  }
  function buildReview() {
    var items = [];
    S.statements.forEach(function (st) {
      var list;
      try { list = LabnyomOCR.reviewList ? LabnyomOCR.reviewList(st.res) : null; } catch (e) { list = null; }
      if (!list) list = st.res.rows.map(function (r, i) { return { index: i, row: r }; }).filter(function (x) { return x.row.status === 'ellenorizendo' || !x.row.checksumOk; })
        .map(function (x) { var r = x.row; return { index: x.index, bbox: r.bbox, reasons: r.reasons, raw: r.raw, fields: { date: r.date, plate: r.plate, product: r.product, liters: r.liters, unitPrice: r.unitPrice, total: r.total } }; });
      st.items = list;
      list.forEach(function (it) { it.st = st; items.push(it); });
    });
    var gapOpen = S.statements.some(function (st) { var c = recon(st); return c.elteres != null && Math.abs(c.elteres) > 1; });
    return { items: items, done: false, gapOpen: gapOpen };
  }
  function pendingReview() { return S.review ? S.review.items.filter(function (it) { return !it.confirmed; }).length : 0; }
  function markManualInTrace(r) {
    if (!r || !r.trace) return;
    Object.keys(r.trace).forEach(function (k) {
      (r.trace[k].tetelek || []).forEach(function (t) {
        var row = traceRow(t); if (!row || !row.kezzelEllenorizve) return;
        if (!/kézzel ellenőrizve/.test(t.megjegyzes || '')) t.megjegyzes = (t.megjegyzes ? t.megjegyzes + ' · ' : '') + 'kézzel ellenőrizve';
      });
    });
  }
  // the OCR row behind a trace item: "OCR sor N" (index in Doc.fuelRows), else match by value
  function traceRow(t) {
    var d = S.docByPath[t.fajl]; if (!d || !d.fuelRows) return null;
    var m = /OCR sor (\d+)/.exec(t.hely || '');
    if (m && d.fuelRows[+m[1] - 1]) return d.fuelRows[+m[1] - 1];
    var v = +t.ertek;
    return d.fuelRows.find(function (r) { return r.liters === v || r.total === v; }) || null;
  }
  var imgCache = {};
  function loadImg(path) {
    if (!imgCache[path]) imgCache[path] = new Promise(function (res, rej) { var im = new Image(); im.onload = function () { res(im); }; im.onerror = rej; im.src = URL.createObjectURL(new Blob([S.blobs[path]])); });
    return imgCache[path];
  }
  function cropCanvas(path, b, maxCss) {
    if (!b || !path || !S.blobs[path]) return null;
    var c = document.createElement('canvas');
    loadImg(path).then(function (im) {
      var pad = Math.round(b.h * 0.12), x = Math.max(0, b.x - pad), y = Math.max(0, b.y - pad);
      var w = Math.min(im.naturalWidth - x, b.w + 2 * pad), hh = Math.min(im.naturalHeight - y, b.h + 2 * pad);
      var css = Math.min(maxCss || 520, w), sc = Math.min(1, (css * 2) / w);
      c.width = Math.round(w * sc); c.height = Math.round(hh * sc); c.style.width = css + 'px';
      var cx = c.getContext('2d'); cx.drawImage(im, x, y, w, hh, 0, 0, c.width, c.height);
    });
    return c;
  }
  function parseNum(v) { var n = parseFloat(String(v).replace(/\s/g, '').replace(',', '.')); return isNaN(n) ? null : n; }
  function openReview() {
    if (!S.review) return;
    setStep('review');
    var box = $('rv-groups'); box.innerHTML = '';
    var n = S.review.items.length;
    $('rv-sub').textContent = n ? n + ' bizonytalan sor' : 'Minden sor rendben';
    var firstBtn = null;
    S.statements.forEach(function (st) {
      var wrap = h('div', { class: 'rv-group' });
      wrap.appendChild(h('h3', { text: st.title + ' · ' + st.paths.length + ' szkennelt oldal · ' + st.res.rows.length + ' tranzakció' }));
      var sumEl = h('div', { class: 'rv-sum' }); wrap.appendChild(sumEl);
      function updSum() {
        var c = recon(st);
        var ok = c.elteres != null && Math.abs(c.elteres) <= 1;
        sumEl.className = 'rv-sum ' + (c.vegosszeg == null ? '' : ok ? 'ok' : 'bad');
        sumEl.innerHTML = '<span>Sorok <b>' + esc(fmtNum(c.sorokOsszege, 0)) + ' Ft</b></span><span>Végösszeg <b>' + (c.vegosszeg != null ? esc(fmtNum(c.vegosszeg, 0)) + ' Ft' : '–') + '</b></span><span>' + (c.vegosszeg == null ? '' : ok ? 'egyezik' : 'eltérés ' + esc(fmtNum(-c.elteres, 0)) + ' Ft') + '</span>' +
          (st.res.header && st.res.header.tranzakciokSzama != null ? '<span class="muted">kivonat szerint ' + st.res.header.tranzakciokSzama + ' tranzakció</span>' : '');
      }
      updSum();
      if (!st.items.length) { wrap.appendChild(h('div', { class: 'muted', text: 'Nincs bizonytalan sor.' })); box.appendChild(wrap); return; }
      var tb = h('table', { class: 'rv' });
      tb.appendChild(h('tr', null, ['Sor', 'Termék', 'Liter', 'Egységár', 'Ft', '', ''].map(function (t) { return h('th', { text: t }); })));
      st.items.forEach(function (it) {
        var f = Object.assign({}, it.fields);
        var row = st.res.rows[it.index] || {};
        var bpage = it.bbox ? it.bbox.page : row.page;
        var imgPath = st.paths[(bpage || 1) - 1];
        var crop = cropCanvas(imgPath, it.bbox || row.bbox, 440);
        var ck = h('td', { class: 'ck' });
        function cur() { return { liters: f.liters, unitPrice: f.unitPrice, total: f.total }; }
        function upd() { var ok = rowOk(cur()); ck.textContent = it.confirmed ? '✓' : ok ? '' : '✗'; ck.className = 'ck ' + (it.confirmed ? 'ok' : ok ? '' : 'bad'); }
        function inp(key, txt) {
          var i = h('input', { value: f[key] == null ? '' : (typeof f[key] === 'number' ? String(f[key]).replace('.', ',') : f[key]), class: txt ? 'prod' : '', inputmode: txt ? 'text' : 'decimal', 'data-k': key });
          i.addEventListener('input', function () { f[key] = txt ? i.value.trim() : parseNum(i.value); it.confirmed = false; tr.classList.remove('done'); upd(); });
          i.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); confirm(); } });
          i.addEventListener('focus', function () { Array.prototype.forEach.call(box.querySelectorAll('tr.rr'), function (t) { t.classList.toggle('cur', t === tr); }); i.select(); });
          return i;
        }
        function confirm() {
          var fields = { product: f.product, liters: f.liters, unitPrice: f.unitPrice, total: f.total };
          if (LabnyomOCR.applyReview) LabnyomOCR.applyReview(st.res, it.index, fields);
          else { Object.assign(row, fields); row.checksumOk = rowOk(row); row.status = 'ok'; }
          var r2 = st.res.rows[it.index]; if (r2) { r2.kezzelEllenorizve = true; }
          it.confirmed = true; tr.classList.add('done'); upd(); updSum();
          var all = Array.prototype.slice.call(box.querySelectorAll('tr.rr:not(.done) button.ok'));
          if (all.length) all[0].focus(); else $('rv-done').focus();
        }
        var okBtn = h('button', { class: 'btn small ok', type: 'button', text: 'Rendben', onclick: confirm });
        if (!firstBtn) firstBtn = okBtn;
        var alts = (it.alternatives || []).slice(0, 2).filter(function (a) { return a && a.liters != null; }).map(function (a) {
          return h('button', { class: 'btn small', type: 'button', text: fmtNum(a.liters, 2) + ' l · ' + fmtNum(a.total, 0) + ' Ft', onclick: function () {
            ['liters', 'unitPrice', 'total'].forEach(function (k) { if (a[k] != null) { f[k] = a[k]; tr.querySelector('input[data-k=' + k + ']').value = String(a[k]).replace('.', ','); } }); upd();
          } });
        });
        var tr = h('tr', { class: 'rr' }, [
          h('td', { class: 'crop' }, [crop,
            h('div', { class: 'meta', text: [f.date, f.plate].concat(it.reasons || []).filter(Boolean).join(' · ') }),
            alts.length ? h('div', { class: 'row', style: 'margin-top:6px' }, alts) : null]),
          h('td', null, [inp('product', true)]),
          h('td', null, [inp('liters')]), h('td', null, [inp('unitPrice')]), h('td', null, [inp('total')]), ck,
          h('td', null, [okBtn])
        ]);
        upd();
        tb.appendChild(tr);
      });
      wrap.appendChild(tb);
      box.appendChild(wrap);
    });
    if (firstBtn) setTimeout(function () { firstBtn.focus(); }, 50);
  }
  function closeReview() { S.review.done = true; recompute(); setStep(missingRequired().length ? 'questions' : 'result'); renderDoc(); }
  $('rv-back').onclick = closeReview;
  $('rv-done').onclick = closeReview;
  $('rv-skip').onclick = closeReview;
  // ------------------------------------------------------------ result
  function val(id) { return S.result && S.result.ertekek ? S.result.ertekek[id] : undefined; }
  function answeredField(id) { var q = fieldQ(id); return !!(q && isAnswered(q)); }
  function renderResult() { renderDoc(); }
  // on the main screen only what the owner has to look at; everything that was noticed is listed under "Minden adat"
  var ANOM_MAIN = /^(HIANYZO_SZAMLA|KIUGRO_ERTEK|MINIMALBER_ALATT|FLOTTA_VALTOZAS)$/;
  function renderAnoms() {
    var r = S.result, det = (r.anomaliaReszletek || []).slice();
    (r.anomaliak || []).forEach(function (k) { if (!det.some(function (d) { return d.kod === k; })) det.push({ kod: k, uzenet: ANOM_TXT[k] || k }); });
    function fill(p, list) {
      p.innerHTML = '';
      if (!list.length) return;
      p.appendChild(h('h2', { text: 'Eltérések' }));
      var box = h('div', { class: 'cards' });
      list.forEach(function (d) {
        var has = !!(d.fajl && S.blobs[d.fajl]);
        box.appendChild(h('button', { type: 'button', class: 'card' + (/HIANYZO|MINIMALBER/.test(d.kod) ? ' bad' : ''), onclick: function () { if (has) openDocDrawer(d); } }, [
          h('b', { text: ANOM_TXT[d.kod] || d.kod }),
          d.uzenet ? h('span', { text: d.uzenet }) : null
        ]));
      });
      p.appendChild(box);
    }
    fill($('anoms'), det.filter(function (d) { return ANOM_MAIN.test(d.kod); }));
    fill($('anoms-all'), det);
  }
  // ---- bonus: Mi változtatna a legtöbbet?
  function factor(key, fallbackKgPerKwh) {
    var t = TENYEZOK[key]; if (!t) return fallbackKgPerKwh;
    return t.kgco2e / (t.kwh || 1); // kg/kWh == t/MWh
  }
  function whatIfs() {
    var e = function (id) { return +val(id) || 0; };
    var fEl = factor('villamos_halozat', 0.23);
    var src = [
      { id: 'E03', name: 'Földgáz', mwh: e('E03'), f: factor('foldgaz', 0.202), act: function (s) { var x = 0.3 * s.mwh; return { t: x * s.f - (x / 3) * fEl, txt: 'A gázfelhasználás 30%-a hőszivattyúra / elektromos kemencére (COP 3)' }; } },
      { id: 'E01', name: 'Villamos energia (hálózat)', mwh: e('E01'), f: fEl, act: function (s) { var x = Math.min(34.5, s.mwh); return { t: x * s.f, txt: '30 kWp tetőnapelem (≈ ' + fmtNum(x, 1) + ' MWh/év)' }; } },
      { id: 'E04', name: 'Távhő', mwh: e('E04'), f: factor('tavho', 0.18), act: function (s) { return { t: 0.15 * s.mwh * s.f, txt: 'Hőközpont-szabályozás, szigetelés (−15% hő)' }; } },
      { id: 'E05', name: 'Gázolaj', mwh: e('E05'), f: factor('gazolaj', 0.266), act: function (s) { return { t: 0.15 * s.mwh * s.f, txt: 'Útvonaltervezés + vezetéstechnika (−15% gázolaj)' }; } },
      { id: 'E06', name: 'Benzin', mwh: e('E06'), f: factor('benzin', 0.254), act: function (s) { return { t: s.mwh * s.f - (s.mwh / 3.5) * fEl, txt: 'Benzines autók cseréje elektromosra' }; } },
      { id: 'E07', name: 'PB-gáz', mwh: e('E07'), f: factor('lpg_kg', 0.23), act: function (s) { return { t: s.mwh * s.f - (s.mwh / 3) * fEl, txt: 'PB-gázos targonca cseréje elektromosra' }; } }
    ];
    src.forEach(function (s) { s.t = s.mwh * s.f; s.a = s.act(s); });
    var tot = src.reduce(function (a, s) { return a + s.t; }, 0) || 1;
    src.forEach(function (s) { s.share = s.t / tot; });
    return { list: src.filter(function (s) { return s.t > 0; }).sort(function (a, b) { return b.t - a.t; }).slice(0, 3), tot: tot };
  }
  function renderWhatIf() {
    var p = $('whatif'); p.innerHTML = '';
    var w = whatIfs();
    if (!w.list.length) return;
    p.appendChild(h('h2', { text: 'Hol csökkenthetsz?' }));
    var t = h('table', { class: 'doc wi' });
    w.list.forEach(function (s) {
      t.appendChild(h('tr', null, [
        h('td', { class: 'nm' }, [h('b', { text: s.name }), h('div', { class: 'act', text: s.a.txt })]),
        h('td', { class: 'v', text: fmtNum(s.t, 1) }), h('td', { class: 'u', text: 'tCO2e · ' + fmtNum(s.share * 100, 0) + '%' }),
        h('td', { class: 'v good', text: '−' + fmtNum(s.a.t, 1) }), h('td', { class: 'u', text: 'tCO2e/év' })
      ]));
    });
    p.appendChild(t);
  }
  // ---- self-check (same rule as ellenorzo.py)
  function same(f, got, ref) {
    if (got == null || ref == null) return false;
    if (f.tipus === 'logikai') return got === ref;
    if (f.tipus === 'egesz') return Math.trunc(+got) === Math.trunc(+ref);
    return Math.abs(+got - +ref) <= 0.5 * Math.pow(10, -f.tizedes) + 1e-9;
  }
  function submission() { return LabnyomEngine.toSubmissionJSON(S.result); }
  function setRef(j) {
    if (!j || !j.ertekek) return;
    S.ref = j;
    if (S.result) renderDoc();
  }
  function renderScore() {
    if (!S.ref || !S.result) return;
    var sub = submission(), ok = 0, tot = 0, bad = [];
    MEZOK.forEach(function (f) { tot += f.suly; if (same(f, sub.ertekek[f.id], S.ref.ertekek[f.id])) ok += f.suly; else bad.push(f.id); });
    var exp = S.ref.anomaliak || [], got = sub.anomaliak || [];
    var hit = exp.filter(function (a) { return got.indexOf(a) >= 0; }).length;
    $('notes').appendChild(h('div', { class: 'note good', id: 'score' }, [h('span', null, [h('b', { text: fmtNum(30 * ok / tot, 1) + ' / 30' }), (54 - bad.length) + ' / 54 mező' + (bad.length ? ' (eltér: ' + bad.join(', ') + ')' : '') + ' · eltérés ' + hit + ' / ' + exp.length])]));
  }
  $('btn-selfcheck').onclick = function () { $('in-ref').click(); };
  $('in-ref').onchange = function () { var f = this.files[0]; if (f) f.text().then(function (t) { try { setRef(JSON.parse(t)); } catch (e) { alert('Nem érvényes JSON'); } }); this.value = ''; };

  // ------------------------------------------------------------ trace drawer
  function openDrawer(id) {
    var f = FIELD[id] || { megnevezes: id }, r = S.result;
    var tr = (r.trace || {})[id] || { keplet: '', tetelek: [] };
    S.lastDrawer = id;
    Array.prototype.forEach.call(document.querySelectorAll('tr.f'), function (x) { x.classList.toggle('sel', x.dataset.id === id); });
    $('dr-id').textContent = id + (f.hivatkozas ? ' · ' + f.hivatkozas : '');
    $('dr-title').textContent = f.id ? rowName(f) : f.megnevezes;
    $('dr-value').innerHTML = esc(fmtField(id, val(id))) + '<small>' + esc(unit(id)) + '</small>' + (answeredField(id) ? '<span class="tag">a te válaszod</span>' : '');
    $('dr-formula').textContent = tr.keplet || (r.forrasok || {})[id] || 'Nincs részletezett levezetés.';
    var t = $('dr-items'); t.innerHTML = '';
    var items = tr.tetelek || [];
    if (items.length) {
      t.appendChild(h('tr', null, [h('th', { text: 'Fájl' }), h('th', { text: 'Hely' }), h('th', { text: 'Érték', style: 'text-align:right' })]));
      items.forEach(function (it, i) {
        var row = h('tr', { onclick: function () { selectItem(i); } }, [
          h('td', { class: 'fn', title: it.fajl || '' }, [h('div', { class: 'fnn', text: String(it.fajl || '').split('/').pop() }), it.megjegyzes ? h('div', { class: 'note', text: it.megjegyzes }) : null]),
          h('td', { text: it.hely || '' }),
          h('td', { class: 'n', text: fmtAny(it.ertek) + (it.egyseg ? ' ' + it.egyseg : '') })
        ]);
        t.appendChild(row);
      });
    }
    function selectItem(i) {
      Array.prototype.forEach.call(t.querySelectorAll('tr'), function (x, j) { x.classList.toggle('sel', j === i + 1); });
      showPreview(items[i]);
    }
    $('dr-preview').innerHTML = '';
    var firstWithFile = items.findIndex(function (it) { return it.fajl && S.blobs[it.fajl]; });
    if (firstWithFile >= 0) selectItem(firstWithFile);
    showDrawer();
  }
  function openDocDrawer(d) {
    S.lastDrawer = null;
    $('dr-id').textContent = d.kod;
    $('dr-title').textContent = ANOM_TXT[d.kod] || d.kod;
    $('dr-value').innerHTML = '';
    $('dr-formula').textContent = d.uzenet || '';
    $('dr-items').innerHTML = '';
    showPreview({ fajl: d.fajl, hely: d.hely || '', ertek: d.ertek });
    showDrawer();
  }
  function showDrawer() { $('drawer').classList.add('open'); $('drawer').setAttribute('aria-hidden', 'false'); $('scrim').hidden = false; }
  function closeDrawer() { $('drawer').classList.remove('open'); $('drawer').setAttribute('aria-hidden', 'true'); $('scrim').hidden = true; }
  $('dr-close').onclick = closeDrawer; $('scrim').onclick = closeDrawer;

  var previewSeq = 0;
  function showPreview(it) {
    var box = $('dr-preview'); box.innerHTML = '';
    if (!it || !it.fajl || !S.blobs[it.fajl]) { if (it && it.fajl) box.appendChild(h('div', { class: 'muted', text: it.fajl + ' – nincs a betöltött mappában' })); return; }
    var seq = ++previewSeq, type = typeOf(it.fajl);
    var cap = h('div', { class: 'cap' }, [h('span', { text: it.fajl }), h('span', { text: it.hely || '' })]);
    box.appendChild(cap);
    if (type === 'pdf') renderPdfPreview(it, box, seq);
    else if (type === 'image') {
      var url = URL.createObjectURL(new Blob([S.blobs[it.fajl]]));
      var d = S.docByPath[it.fajl];
      var imgEl = h('img', { src: url, alt: it.fajl }), pgEl = h('div', { class: 'pg' }, [imgEl]);
      box.appendChild(pgEl);
      var orow = traceRow(it);
      if (orow && orow.bbox) {
        var cc = cropCanvas(it.fajl, orow.bbox, 700);
        if (cc) { box.insertBefore(h('div', { class: 'cap' }, [h('span', { text: 'Forrássor' + (orow.kezzelEllenorizve ? ' · kézzel ellenőrizve' : '') }), h('span', { text: orow.raw ? '' : '' })]), pgEl); box.insertBefore(h('div', { class: 'pg', style: 'margin-bottom:12px' }, [cc]), pgEl); }
        var place = function () {
          var k = imgEl.clientWidth / imgEl.naturalWidth, b = orow.bbox, hl = h('div', { class: 'hl' });
          hl.style.left = (b.x * k - 3) + 'px'; hl.style.top = (b.y * k - 2) + 'px'; hl.style.width = (b.w * k + 6) + 'px'; hl.style.height = (b.h * k + 4) + 'px';
          pgEl.appendChild(hl);
        };
        if (imgEl.complete && imgEl.naturalWidth) place(); else imgEl.onload = place;
      }
      if (d && d.ocr && d.ocr.pages[0]) {
        var lines = d.ocr.pages[0].lines, needles = needlesFor(it).filter(function (n) { return n.length >= 4; });
        var pre = h('pre'); pre.innerHTML = lines.map(function (l) { var hit = needles.some(function (n) { return norm(l).indexOf(n) >= 0; }); return hit ? '<mark>' + esc(l) + '</mark>' : esc(l); }).join('\n');
        box.appendChild(h('div', { class: 'cap', style: 'margin-top:12px' }, [h('span', { text: 'Felismert szöveg' })]));
        box.appendChild(pre);
      }
    } else if (type === 'xlsx') renderSheetPreview(it, box);
    else if (type === 'json') {
      var txt = new TextDecoder().decode(S.blobs[it.fajl]);
      var key = String(it.hely || '').split(/[\s.>/]+/).pop();
      var pre2 = h('pre'); pre2.innerHTML = esc(txt).split('\n').map(function (l) { return key && l.indexOf('"' + key + '"') >= 0 ? '<mark>' + l + '</mark>' : l; }).join('\n');
      box.appendChild(pre2);
    } else box.appendChild(h('div', { class: 'muted', text: 'Előnézet nem érhető el.' }));
  }
  function numVariants(v) {
    if (typeof v !== 'number' || !isFinite(v)) return [];
    var out = [];
    [0, 1, 2, 3].forEach(function (d) {
      if (Math.abs(roundTo(v, d) - v) > 1e-9) return;
      var hu = v.toLocaleString('hu-HU', { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/\s/g, ' ');
      out.push(hu, hu.replace(/ /g, ''), hu.replace(/ /g, '.'), v.toFixed(d), v.toFixed(d).replace('.', ','));
    });
    return out.filter(function (s, i, a) { return s.length >= 2 && a.indexOf(s) === i; });
  }
  // weighted needles: quoted source text (3) > label before ':' (2) > the value itself (1)
  function weightedNeedles(it) {
    var hely = String(it.hely || ''), out = [];
    var q, re = /["„“”']([^"„“”']{3,})["„“”']/g;
    while ((q = re.exec(hely))) out.push({ s: norm(q[1]), w: 3 });
    var lbl = norm(hely.split(/[:"„]/)[0].replace(/\b\d+\.\s*(oldal|sor)\b|\boldal\s*\d+|\bsor\s*\d+|[,;()]|–.*$/gi, ' '));
    if (lbl.length >= 3) out.push({ s: lbl, w: 2 });
    numVariants(it.ertek).forEach(function (v) { out.push({ s: norm(v), w: 1 }); });
    return out.filter(function (n) { return n.s; });
  }
  function needlesFor(it) { return weightedNeedles(it).map(function (n) { return n.s; }); }
  function scoreText(txt, needles) {
    var sc = 0; needles.forEach(function (n) { if (txt.indexOf(n.s) >= 0) sc += n.w; }); return sc;
  }
  function renderPdfPreview(it, box, seq) {
    var pm = /(\d+)\.\s*oldal|oldal\s*(\d+)|p\.?\s*(\d+)/i.exec(it.hely || '');
    var wantPage = pm ? +(pm[1] || pm[2] || pm[3]) : null;
    var holder = h('div', { class: 'pg' }); box.appendChild(holder);
    openPdf(it.fajl).then(function (doc) {
      var nds = weightedNeedles(it);
      var pages = wantPage ? [wantPage] : Array.apply(null, { length: doc.numPages }).map(function (_, i) { return i + 1; });
      // find best page + line: label & value on the same line > label > value
      return Promise.all(pages.map(function (p) { return doc.getPage(p).then(function (pg) { return pg.getTextContent().then(function (tc) { return { p: p, pg: pg, tc: tc }; }); }); })).then(function (arr) {
        var best = null;
        arr.forEach(function (x) {
          var rows = groupRows(x.tc.items);
          rows.forEach(function (r) {
            var txt = norm(r.its.map(function (i) { return i.str; }).join(' '));
            var sc = scoreText(txt, nds);
            if (sc && (!best || sc > best.sc)) best = { sc: sc, x: x, row: r };
          });
        });
        var target = best ? best.x : arr[0];
        var vp0 = target.pg.getViewport({ scale: 1 });
        var scale = Math.min(2, (Math.min(box.clientWidth || 700, 712)) / vp0.width);
        var vp = target.pg.getViewport({ scale: scale });
        var dpr = window.devicePixelRatio || 1;
        var c = document.createElement('canvas');
        c.width = Math.floor(vp.width * dpr); c.height = Math.floor(vp.height * dpr);
        c.style.width = Math.floor(vp.width) + 'px'; c.style.height = Math.floor(vp.height) + 'px';
        holder.appendChild(c);
        return target.pg.render({ canvasContext: c.getContext('2d'), viewport: vp, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : null }).promise.then(function () {
          if (seq !== previewSeq) return;
          box.querySelector('.cap span:last-child').textContent = (it.hely || '') + ' · ' + target.p + '. oldal';
          if (best) {
            var its = best.row.its, x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
            its.forEach(function (i) {
              var tx = pdfjs.Util.transform(vp.transform, i.transform);
              var fh = Math.hypot(tx[2], tx[3]);
              x0 = Math.min(x0, tx[4]); x1 = Math.max(x1, tx[4] + i.width * scale);
              y0 = Math.min(y0, tx[5] - fh); y1 = Math.max(y1, tx[5] + fh * 0.25);
            });
            var hl = h('div', { class: 'hl' });
            hl.style.left = (x0 - 3) + 'px'; hl.style.top = (y0 - 2) + 'px'; hl.style.width = (x1 - x0 + 6) + 'px'; hl.style.height = (y1 - y0 + 4) + 'px';
            holder.appendChild(hl);
          }
        });
      });
    }).catch(function (e) { holder.appendChild(h('div', { class: 'muted', text: 'Nem jeleníthető meg: ' + e.message })); });
  }
  function groupRows(items) {
    var rows = [];
    items.forEach(function (it) {
      if (!it.str || !it.str.trim()) return;
      var y = it.transform[5];
      var r = rows.find(function (r) { return Math.abs(r.y - y) < 2.5; });
      if (!r) { r = { y: y, its: [] }; rows.push(r); }
      r.its.push(it);
    });
    rows.forEach(function (r) { r.its.sort(function (a, b) { return a.transform[4] - b.transform[4]; }); });
    return rows;
  }
  function renderSheetPreview(it, box) {
    var d = S.docByPath[it.fajl]; if (!d || !d.sheets) return;
    var names = Object.keys(d.sheets);
    var hely = String(it.hely || '');
    var sheet = names.find(function (n) { return hely.indexOf(n) >= 0; }) || names[0];
    var m = /(\d+)\.\s*sor|sor\s*(\d+)|row\s*(\d+)|\b[A-Z]{1,2}(\d+)\b/i.exec(hely);
    var rowNo = m ? +(m[1] || m[2] || m[3] || m[4]) : null;
    var rows = d.sheets[sheet], off = (d.rowOffset || {})[sheet] || 0;
    var hitIdx = rowNo ? rowNo - 1 - off : -1;
    if (hitIdx < 0) {
      var nd = weightedNeedles(it), bestSc = 0;
      rows.forEach(function (r, i) { var sc = scoreText(norm(r.join(' ')), nd); if (sc > bestSc) { bestSc = sc; hitIdx = i; } });
    }
    var wrap = h('div', { class: 'sheet' }), tb = h('table');
    var from = Math.max(0, Math.min(rows.length - 200, hitIdx - 100)), to = Math.min(rows.length, from + 200);
    for (var i = from; i < to; i++) {
      var tr = h('tr', { class: i === hitIdx ? 'hit' : '' }, [h('td', { class: 'rn', text: String(i + 1 + off) })]);
      rows[i].forEach(function (c) { tr.appendChild(h('td', { text: fmtAny(c) })); });
      tb.appendChild(tr);
    }
    wrap.appendChild(tb); box.appendChild(h('div', { class: 'cap' }, [h('span', { text: 'Munkalap: ' + sheet }), h('span', { text: hitIdx >= 0 ? (hitIdx + 1 + off) + '. sor' : '' })]));
    box.appendChild(wrap);
    setTimeout(function () { var hr = wrap.querySelector('tr.hit'); if (hr) wrap.scrollTop = hr.offsetTop - wrap.clientHeight / 2; }, 30);
  }

  // ------------------------------------------------------------ export
  function fileBase() {
    var n = deaccent(S.result.cegnev || S.root).replace(/[^A-Za-z0-9]+/g, '_').replace(/^_|_$/g, '');
    return (S.result.cegId || S.cegId || '00') + '_esg_' + n;
  }
  function saveBlob(name, blob) {
    var url = URL.createObjectURL(blob);
    var a = h('a', { href: url, download: name }); document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
  }
  function gate() {
    if (!S.result || !S.extractDone) return false;
    var m = missingRequired();
    if (m.length) { S.qcur = null; focusNextQuestion(); return false; }
    if (S.ocrPending) { $('notes').scrollIntoView({ behavior: 'smooth', block: 'center' }); return false; }
    return true;
  }
  function isReady() { return !!(S.result && S.extractDone && !S.ocrPending && !missingRequired().length); }

  // The three deliverables are built as real files the moment the report is complete, so a click saves
  // instantly and the "Kész" block can show each file's real name, page count and size before anyone clicks.
  var OUT = { key: null, files: {}, done: {}, err: null, t: 0 };
  var enc = new TextEncoder();
  function outKey() { return JSON.stringify(submission()) + '|' + JSON.stringify(S.result.anomaliaReszletek || S.result.anomaliak || []) + '|' + JSON.stringify(S.result.forrasok || {}); }
  function buildOut(kind) {
    if (OUT.files[kind]) return OUT.files[kind];
    var base = fileBase(), f;
    if (kind === 'json') f = { name: base + '.json', bytes: enc.encode(JSON.stringify(submission(), null, 2)), type: 'application/json' };
    else if (kind === 'csv') f = { name: base + '.csv', bytes: enc.encode('﻿' + LabnyomEngine.toCSV(S.result)), type: 'text/csv;charset=utf-8' };
    else { var p = makePdf(); f = { name: base + '.pdf', bytes: p.bytes, pages: p.pages, type: 'application/pdf' }; }
    return (OUT.files[kind] = f);
  }
  function fmtSize(n) { return n < 1024 ? n + ' B' : n < 1048576 ? Math.max(1, Math.round(n / 1024)) + ' KB' : (n / 1048576).toFixed(1).replace('.', ',') + ' MB'; }
  function renderReady() {
    var ok = isReady(), dl = $('btn-dl');
    $('ready').hidden = !ok;
    dl.classList.toggle('blocked', !ok);
    var mr = S.result && S.extractDone ? missingRequired().length : 0;
    dl.title = ok ? '' : mr ? mr + ' kötelező kérdés vár válaszra' : 'A fájlok olvasása még tart';
    if (!ok) { OUT.key = null; OUT.files = {}; OUT.done = {}; return; }
    var k = outKey();
    if (k !== OUT.key) {
      OUT.key = k; OUT.files = {}; OUT.done = {}; OUT.err = null;
      clearTimeout(OUT.t);
      // PDF in the next task so the result paints first; JSON/CSV are a few KB and built now
      OUT.t = setTimeout(function () { try { buildOut('pdf'); } catch (e) { OUT.err = e; console.error(e); } paintReady(); }, 0);
      buildOut('json'); buildOut('csv');
    }
    paintReady();
  }
  function paintReady() {
    if ($('ready').hidden) return;
    var base = fileBase(), mezok = MEZOK.length;
    var sub = {
      pdf: function (f) { return f ? [f.name, f.pages + ' oldal', fmtSize(f.bytes.length)] : [base + '.pdf', OUT.err ? 'nem sikerült elkészíteni' : 'készül…']; },
      json: function (f) { return [f.name, mezok + ' mező, versenyformátum', fmtSize(f.bytes.length)]; },
      csv: function (f) { return [f.name, 'Excelben megnyitható', fmtSize(f.bytes.length)]; }
    };
    ['pdf', 'json', 'csv'].forEach(function (kind) {
      var parts = sub[kind](OUT.files[kind]), el = $('of-' + kind); el.innerHTML = '';
      el.appendChild(h('span', { class: 'fn', text: parts[0] }));
      el.appendChild(h('span', { class: 'fm' }, [h('span', { class: 'sep', text: ' · ' }), document.createTextNode(parts.slice(1).join(' · '))]));
      var b = $('btn-' + kind), d = !!OUT.done[kind];
      b.textContent = d ? 'Letöltve' : 'Letöltés';
      b.classList.toggle('done', d);
    });
    var any = Object.keys(OUT.done).length;
    $('ready-saved').hidden = !any;
    $('ready-saved').textContent = any ? 'A Letöltések mappába mentve.' : '';
    $('btn-dl').textContent = OUT.done.pdf ? 'Letöltve' : 'Jelentés letöltése';
    $('btn-dl').classList.toggle('done', !!OUT.done.pdf);
  }
  function deliver(kind) {
    if (!gate()) return;
    renderReady();
    var f;
    try { f = buildOut(kind); }
    catch (e) {
      console.error(e); OUT.err = e; paintReady();
      if (kind === 'pdf') { buildReport(); setTimeout(function () { window.print(); }, 50); } // last resort: the browser's own PDF
      return;
    }
    saveBlob(f.name, new Blob([f.bytes], { type: f.type }));
    OUT.done[kind] = true; paintReady();
  }
  function deliverZip() {
    if (!gate()) return;
    renderReady();
    var z = {}, kinds = ['pdf', 'json', 'csv'];
    try { kinds.forEach(function (k) { var f = buildOut(k); z[f.name] = [f.bytes, { level: k === 'pdf' ? 0 : 6 }]; }); }
    catch (e) { console.error(e); OUT.err = e; paintReady(); return; }
    saveBlob(fileBase() + '.zip', new Blob([window.fflate.zipSync(z)], { type: 'application/zip' }));
    kinds.forEach(function (k) { OUT.done[k] = true; }); paintReady();
  }
  $('btn-dl').onclick = function () { deliver('pdf'); };
  $('btn-pdf').onclick = function () { deliver('pdf'); };
  $('btn-json').onclick = function () { deliver('json'); };
  $('btn-csv').onclick = function () { deliver('csv'); };
  $('btn-zip').onclick = deliverZip;

  // ---- PDF report as a real file (jsPDF + autotable, Geist embedded): same content as the print layout
  function makePdf() {
    var JS = window.jspdf && window.jspdf.jsPDF, FONT = window.LABNYOM_PDFFONT;
    if (!JS || !FONT) throw new Error('A PDF-készítő nincs a fájlba építve');
    var r = S.result, name = r.cegnev || S.root || '';
    var doc = new JS({ unit: 'mm', format: 'a4', compress: true });
    doc.addFileToVFS('Geist-Regular.ttf', FONT.r); doc.addFont('Geist-Regular.ttf', 'Geist', 'normal');
    doc.addFileToVFS('Geist-SemiBold.ttf', FONT.b); doc.addFont('Geist-SemiBold.ttf', 'Geist', 'bold');
    doc.setProperties({ title: 'Fenntarthatósági jelentés 2025 – ' + name, subject: 'VSME alapmodul (B1–B11), beszállítói ESG-kérdőív', author: name, creator: 'Kamara ESG' });
    var W = 210, H = 297, M = 16, CW = W - 2 * M;
    var INK = [18, 24, 26], GREY = [74, 83, 88], LINE = [225, 229, 228], GREEN = [27, 127, 84];
    var date = new Date().toLocaleDateString('hu-HU');
    var font = function (w, size, col) { doc.setFont('Geist', w); doc.setFontSize(size); doc.setTextColor.apply(doc, col || INK); };
    var y = 14;

    var logo = document.querySelector('#brand img');
    if (logo && /^data:image\/png/.test(logo.src)) {
      try { var ip = doc.getImageProperties(logo.src), lh = 11; doc.addImage(logo.src, 'PNG', M, y, lh * ip.width / ip.height, lh); } catch (e) { /* logo is decoration */ }
    }
    font('bold', 10); doc.text('Kamara ESG', W - M, y + 7, { align: 'right' });
    y = 40;
    font('bold', 10, GREEN); doc.text('ESG-jelentés 2025', M, y);
    font('bold', 24); var nl = doc.splitTextToSize(name, CW); doc.text(nl, M, y + 10); y += 10 + (nl.length - 1) * 9;
    font('normal', 9, GREY); doc.text('Fenntarthatósági jelentés · VSME alapmodul (B1–B11, egyszerűsített) · készült: ' + date, M, y + 7);
    y += 15;

    // headline figures, the same four as on screen
    var cw = CW / KEYS.length;
    doc.setDrawColor.apply(doc, LINE); doc.setLineWidth(0.3); doc.line(M, y, W - M, y);
    KEYS.forEach(function (k, i) {
      var x = M + i * cw + (i ? 4 : 0), v = val(k[0]), dec = Math.min(1, (FIELD[k[0]] || {}).tizedes || 0);
      if (i) doc.line(M + i * cw, y, M + i * cw, y + 22);
      font('normal', 8.5, GREY); doc.text(k[1], x, y + 7);
      font('bold', 20, k[0] === 'G03' ? GREEN : INK); var t = fmtNum(v, dec); doc.text(t, x, y + 17);
      var tw = doc.getTextWidth(t);
      font('normal', 9, GREY); doc.text(unit(k[0]), x + tw + 1.5, y + 17);
    });
    y += 22; doc.line(M, y, W - M, y);
    y += 7;
    font('normal', 8.5, GREY);
    doc.text('Minden érték mellett a forrásdokumentum szerepel.', M, y);
    y += 6;

    var AT = window.jspdfAutoTable && window.jspdfAutoTable.autoTable;
    var table = function (o) {
      var base = {
        theme: 'plain', margin: { left: M, right: M, top: 18, bottom: 18 }, startY: y, rowPageBreak: 'avoid',
        styles: { font: 'Geist', fontStyle: 'normal', fontSize: 8.5, textColor: INK, cellPadding: { top: 1.7, bottom: 1.7, left: 1.6, right: 1.6 }, lineColor: LINE, lineWidth: { bottom: 0.2 }, valign: 'top', overflow: 'linebreak' },
        headStyles: { fontStyle: 'bold', fontSize: 7.5, textColor: GREY, lineWidth: { bottom: 0.4 }, lineColor: INK }
      };
      for (var k in o) base[k] = o[k];
      if (AT) AT(doc, base); else doc.autoTable(base);
      y = doc.lastAutoTable.finalY;
    };
    var heading = function (t) {
      if (y > H - 40) { doc.addPage(); y = 18; }
      y += 9; font('bold', 13); doc.text(t, M, y); y += 2.5;
    };
    var groupRow = function (t) { return [{ content: t, colSpan: 5, styles: { fontStyle: 'bold', fontSize: 10.5, cellPadding: { top: 5.5, bottom: 1.8, left: 1.6, right: 1.6 }, lineWidth: { bottom: 0.4 }, lineColor: INK } }]; };

    var body = [];
    GROUPS.forEach(function (g) {
      body.push(groupRow(g[1]));
      MEZOK.filter(function (f) { return f.id[0] === g[0]; }).forEach(function (f) {
        body.push([f.id, f.megnevezes, fmtField(f.id, val(f.id)), unit(f.id), String((r.forrasok || {})[f.id] || (answeredField(f.id) ? 'tulajdonosi nyilatkozat' : '')).trim()]);
      });
    });
    heading('Mutatók');
    table({
      head: [['Mező', 'Megnevezés', 'Érték', 'Egység', 'Forrás']], body: body,
      columnStyles: { 0: { cellWidth: 12, textColor: GREY }, 2: { cellWidth: 24, halign: 'right', fontStyle: 'bold' }, 3: { cellWidth: 20, textColor: GREY }, 4: { cellWidth: 52, fontSize: 7.5, textColor: GREY } },
      didParseCell: function (d) { if (d.section === 'head' && d.column.index === 2) d.cell.styles.halign = 'right'; }
    });

    var det = r.anomaliaReszletek || [];
    var anoms = det.length ? det : (r.anomaliak || []).map(function (k) { return { kod: k, uzenet: '' }; });
    if (anoms.length) {
      heading('Észlelt eltérések');
      table({
        head: [['Eltérés', 'Részletek', 'Forrás']],
        body: anoms.map(function (d) { return [ANOM_TXT[d.kod] || d.kod, d.uzenet || '', String(d.fajl || '').split('/').pop()]; }),
        columnStyles: { 0: { cellWidth: 46, fontStyle: 'bold' }, 2: { cellWidth: 44, fontSize: 7.5, textColor: GREY } }
      });
    }

    var wi = whatIfs();
    if (wi.list.length) {
      heading('Mi változtatna a legtöbbet?');
      table({
        head: [['Forrás', 'Részesedés', 'Lépés', 'Megtakarítás']],
        body: wi.list.map(function (s) { return [s.name, fmtNum(s.share * 100, 0) + '%', s.a.txt, '−' + fmtNum(s.a.t, 1) + ' tCO2e/év']; }),
        columnStyles: { 0: { cellWidth: 40, fontStyle: 'bold' }, 1: { cellWidth: 22, halign: 'right' }, 3: { cellWidth: 32, halign: 'right', textColor: GREEN, fontStyle: 'bold' } },
        didParseCell: function (d) { if (d.section === 'head' && (d.column.index === 1 || d.column.index === 3)) d.cell.styles.halign = 'right'; }
      });
    }

    heading('Beszállítói ESG-kérdőív (K01–K22)');
    table({
      head: [['', 'Kérdés', 'Válasz']],
      body: KERDOIV.map(function (k) { return [k.id, k.kerdes, kAnswer(k)]; }),
      columnStyles: { 0: { cellWidth: 12, textColor: GREY }, 2: { cellWidth: 40, halign: 'right', fontStyle: 'bold' } },
      didParseCell: function (d) { if (d.section === 'head' && d.column.index === 2) d.cell.styles.halign = 'right'; }
    });

    var n = doc.getNumberOfPages();
    for (var i = 1; i <= n; i++) {
      doc.setPage(i);
      doc.setDrawColor.apply(doc, LINE); doc.setLineWidth(0.2); doc.line(M, H - 12, W - M, H - 12);
      font('normal', 7.5, GREY);
      doc.text('Kamara ESG · ' + name + ' · ' + date, M, H - 7.5);
      doc.text(i + ' / ' + n, W - M, H - 7.5, { align: 'right' });
    }
    return { bytes: new Uint8Array(doc.output('arraybuffer')), pages: n };
  }

  var K_MAP = { K01: 'P01', K02: 'P02', K03: 'E08', K04: 'E11', K05: 'G01', K06: 'G02', K07: 'V01', K08: 'H01', K09: 'H02', K10: 'H07', K11: 'T03', K12: 'M01', K13: 'M04', K14: 'S01', K15: 'S02', K16: 'P03', K17: 'J03', K18: 'J06', K19: 'P04', K21: 'P05', K22: 'P06' };
  function kAnswer(k) {
    if (k.id === 'K20') { var c1 = +val('C01') || 0, c2 = +val('C02') || 0; return (c1 > 0 || c2 > 0) ? 'igen' : 'nem'; }
    var f = K_MAP[k.id]; if (!f) return '–';
    return fmtField(f, val(f)) + (unit(f) ? ' ' + unit(f) : '');
  }
  function buildReport(into) {
    var r = S.result, rep = into || $('report'); rep.innerHTML = '';
    rep.appendChild(h('h1', { text: 'Fenntarthatósági jelentés 2025' }));
    rep.appendChild(h('div', { class: 'meta', text: (r.cegnev || S.root) + ' · VSME alapmodul (B1–B11, egyszerűsített) · készült: ' + new Date().toLocaleDateString('hu-HU') + ' · Kamara ESG, offline' }));
    rep.appendChild(h('div', { class: 'disc', text: 'Minden érték mellett a forrásdokumentum szerepel.' }));
    GROUPS.forEach(function (g) {
      rep.appendChild(h('h2', { text: g[1] }));
      var t = h('table', { class: 'vt' }, [h('colgroup', null, [h('col', { class: 'c1' }), h('col', { class: 'c2' }), h('col', { class: 'c3' }), h('col', { class: 'c4' }), h('col', { class: 'c5' })])]);
      t.appendChild(h('tr', null, [h('th', { text: 'Mező' }), h('th', { text: 'Megnevezés' }), h('th', { text: 'Érték' }), h('th', { text: 'Egység' }), h('th', { text: 'Forrás' })]));
      MEZOK.filter(function (f) { return f.id[0] === g[0]; }).forEach(function (f) {
        t.appendChild(h('tr', null, [h('td', { class: 'id', text: f.id }), h('td', { text: f.megnevezes }), h('td', { class: 'n', text: fmtField(f.id, val(f.id)) }), h('td', { text: unit(f.id) }), h('td', { class: 'src', text: (r.forrasok || {})[f.id] || (answeredField(f.id) ? 'tulajdonosi nyilatkozat' : '') })]));
      });
      rep.appendChild(t);
    });
    var det = r.anomaliaReszletek || [];
    if (det.length || (r.anomaliak || []).length) {
      rep.appendChild(h('h2', { text: 'Észlelt eltérések' }));
      var at = h('table');
      (det.length ? det : r.anomaliak.map(function (k) { return { kod: k, uzenet: ANOM_TXT[k] }; })).forEach(function (d) { at.appendChild(h('tr', null, [h('td', { text: d.kod }), h('td', { text: d.uzenet || '' }), h('td', { class: 'src', text: d.fajl || '' })])); });
      rep.appendChild(at);
    }
    rep.appendChild(h('h2', { text: 'Beszállítói ESG-kérdőív (K01–K22)' }));
    var kt = h('table', { class: 'kt' }, [h('colgroup', null, [h('col', { class: 'c1' }), h('col', { class: 'c2' }), h('col', { class: 'c3' })])]);
    KERDOIV.forEach(function (k) { kt.appendChild(h('tr', null, [h('td', { class: 'id', text: k.id }), h('td', { text: k.kerdes }), h('td', { class: 'n', text: kAnswer(k) })])); });
    rep.appendChild(kt);
    rep.appendChild(h('div', { class: 'foot', text: (r.cegnev || '') + ' · Kamara ESG' }));
  }
  // the downloadable PDF itself, drawn page by page with pdf.js in place of the raw field list
  var PV = { bytes: null, t: 0, job: 0 };
  function renderPdfView() {
    var box = $('pdfview');
    if (!isReady() || !pdfjs) { box.hidden = true; PV.bytes = null; $('pv-pages').innerHTML = ''; return; }
    clearTimeout(PV.t);
    PV.t = setTimeout(drawPdfView, 0);
  }
  function drawPdfView() {
    var box = $('pdfview'), pages = $('pv-pages'), f;
    if (!isReady()) return;
    try { f = buildOut('pdf'); } catch (e) { console.error(e); box.hidden = true; return; }
    if (f.bytes === PV.bytes) return;
    PV.bytes = f.bytes;
    var job = ++PV.job;
    pdfjs.getDocument({ data: f.bytes.slice(), isEvalSupported: false, verbosity: 0 }).promise.then(function (doc) {
      if (job !== PV.job) return;
      var frag = document.createDocumentFragment(), sheets = [];
      for (var i = 1; i <= doc.numPages; i++) {
        var c = h('canvas', { class: 'sheet', role: 'img', 'aria-label': i + '. oldal' });
        frag.appendChild(c); sheets.push(c);
      }
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      return sheets.reduce(function (p, c, i) {
        return p.then(function () { return doc.getPage(i + 1); }).then(function (pg) {
          if (job !== PV.job) return;
          var vp = pg.getViewport({ scale: 794 / pg.getViewport({ scale: 1 }).width * dpr });
          c.width = Math.round(vp.width); c.height = Math.round(vp.height);
          c.style.aspectRatio = vp.width + ' / ' + vp.height;
          return pg.render({ canvasContext: c.getContext('2d'), viewport: vp }).promise;
        });
      }, Promise.resolve()).then(function () {
        if (job !== PV.job) return;
        pages.innerHTML = ''; pages.appendChild(frag);
        $('pv-count').textContent = doc.numPages + ' oldal';
        box.hidden = false;
      });
    }).catch(function (e) { console.error(e); if (job === PV.job) box.hidden = true; });
  }
  $('pv-dl').onclick = function () { deliver('pdf'); };
  window.addEventListener('beforeprint', function () { if (S.result) buildReport(); });

  // debug / test surface
  window.__labnyom = { state: S, openReview: openReview, openDrawer: openDrawer, setRef: setRef, recompute: recompute, renderResult: renderResult, finishQuestions: finishQuestions };
  setStep('start');
  renderDoc();
})();
