/*
 * Lábnyom – calculation engine (MKIK-ESG-2026, VSME basic module, tárgyév 2025).
 * UMD: browser global `LabnyomEngine`, Node `require('./engine.js')`. Pure computation, no I/O.
 *
 *   compute(docs, answers, opts) -> Result   (all 54 fields UNROUNDED, anomalies, sources, trace, questions)
 *   toSubmissionJSON(result)      -> {formatum, ceg, ertekek (rounded per mezok.json), anomaliak, forrasok}
 *   toCSV(result)                 -> string (FORMATUM.md CSV variant)
 *
 * Rules follow tamogato_anyagok/modszertan.md and emisszios_tenyezok_verseny_konvencio.json.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.LabnyomEngine = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // ---------------------------------------------------------------- catalogue (mezok.json)
  var FIELDS = [
    ['E01', 'Hálózatból vételezett villamos energia', 'MWh', 'szam', 3, 3],
    ['E02', 'Saját napelemes termelés, helyben felhasználva', 'MWh', 'szam', 3, 3],
    ['E03', 'Földgáz', 'MWh', 'szam', 3, 3],
    ['E04', 'Távhő', 'MWh', 'szam', 3, 3],
    ['E05', 'Gázolaj', 'MWh', 'szam', 3, 3],
    ['E06', 'Benzin', 'MWh', 'szam', 3, 3],
    ['E07', 'LPG / PB-gáz', 'MWh', 'szam', 3, 3],
    ['E08', 'Teljes energiafelhasználás', 'MWh', 'szam', 3, 3],
    ['E09', 'Ebből megújuló', 'MWh', 'szam', 3, 3],
    ['E10', 'Ebből nem megújuló', 'MWh', 'szam', 3, 3],
    ['E11', 'Megújuló energia aránya', '%', 'szam', 1, 3],
    ['G01', 'Scope 1 kibocsátás', 'tCO2e', 'szam', 2, 3],
    ['G02', 'Scope 2 kibocsátás (helyalapú)', 'tCO2e', 'szam', 2, 3],
    ['G03', 'Scope 1 + 2 összesen', 'tCO2e', 'szam', 2, 3],
    ['G04', 'ÜHG-intenzitás', 'tCO2e / millió Ft árbevétel', 'szam', 4, 3],
    ['T01', 'Telephely összterülete', 'm²', 'egesz', 0, 1],
    ['T02', 'Beépített vagy burkolt terület', 'm²', 'egesz', 0, 1],
    ['T03', 'Telephely védett terület közelében (1 km-en belül)', '–', 'logikai', null, 1],
    ['V01', 'Vízkivétel', 'm³', 'egesz', 0, 1],
    ['H01', 'Keletkezett hulladék összesen', 't', 'szam', 3, 1],
    ['H02', 'Ebből veszélyes', 't', 'szam', 3, 1],
    ['H03', 'Ebből nem veszélyes', 't', 'szam', 3, 1],
    ['H04', 'Újrahasznosításra átadott (R2–R11)', 't', 'szam', 3, 1],
    ['H05', 'Energetikai hasznosításra átadott (R1)', 't', 'szam', 3, 1],
    ['H06', 'Ártalmatlanított (D kódok)', 't', 'szam', 3, 1],
    ['H07', 'Újrahasznosítási arány', '%', 'szam', 1, 1],
    ['M01', 'Létszám 2025.12.31-én', 'fő', 'egesz', 0, 1],
    ['M02', 'Ebből férfi', 'fő', 'egesz', 0, 1],
    ['M03', 'Ebből nő', 'fő', 'egesz', 0, 1],
    ['M04', 'A nők aránya', '%', 'szam', 1, 1],
    ['M05', 'Határozatlan idejű szerződéssel', 'fő', 'egesz', 0, 1],
    ['M06', 'Határozott idejű szerződéssel', 'fő', 'egesz', 0, 1],
    ['M07', 'Teljes munkaidős', 'fő', 'egesz', 0, 1],
    ['M08', 'Részmunkaidős', 'fő', 'egesz', 0, 1],
    ['M09', '2025-ben kilépők', 'fő', 'egesz', 0, 1],
    ['M10', 'Fluktuáció', '%', 'szam', 1, 1],
    ['S01', 'Munkabalesetek száma', 'db', 'egesz', 0, 1],
    ['S02', 'Halálos munkabalesetek', 'db', 'egesz', 0, 1],
    ['S03', 'Ledolgozott órák', 'óra', 'egesz', 0, 1],
    ['S04', 'Baleseti ráta', 'eset / 1 000 000 óra', 'szam', 2, 1],
    ['J01', 'Minden munkavállaló legalább minimálbért kap', '–', 'logikai', null, 1],
    ['J02', 'Nemek közötti bérszakadék', '%', 'szam', 1, 1],
    ['J03', 'Kollektív szerződés lefedettsége', '%', 'szam', 1, 1],
    ['J04', 'Átlagos képzési óra – férfiak', 'óra/fő', 'szam', 1, 1],
    ['J05', 'Átlagos képzési óra – nők', 'óra/fő', 'szam', 1, 1],
    ['J06', 'Átlagos képzési óra – összesen', 'óra/fő', 'szam', 1, 1],
    ['C01', 'Korrupció/vesztegetés miatti elítélések', 'db', 'egesz', 0, 1],
    ['C02', 'Korrupció/vesztegetés miatti bírságok', 'Ft', 'egesz', 0, 1],
    ['P01', 'Írásos környezetvédelmi szabályzat', '–', 'logikai', null, 1],
    ['P02', 'ISO 14001 tanúsítás', '–', 'logikai', null, 1],
    ['P03', 'Írásos munkavédelmi szabályzat', '–', 'logikai', null, 1],
    ['P04', 'Etikai kódex / korrupcióellenes szabályzat', '–', 'logikai', null, 1],
    ['P05', 'Visszaélés-bejelentési rendszer', '–', 'logikai', null, 1],
    ['P06', 'Beszállítói magatartási kódex', '–', 'logikai', null, 1]
  ].map(function (f) { return { id: f[0], megnevezes: f[1], mertekegyseg: f[2], tipus: f[3], tizedes: f[4], suly: f[5] }; });
  var FIELD_BY_ID = {}; FIELDS.forEach(function (f) { FIELD_BY_ID[f.id] = f; });

  var CEGEK = [
    { azonosito: '01', cegnev: 'Kovászos Kenyér Kft.' },
    { azonosito: '02', cegnev: 'Precízfém Kft.' },
    { azonosito: '03', cegnev: 'Tiszaút Trans Kft.' },
    { azonosito: '04', cegnev: 'PapírPont Nyomda Kft.' }
  ];

  var ANOMALY_CODES = ['HIANYZO_SZAMLA', 'HELYESBITO_SZAMLA', 'IDOSZAK_ATNYULIK', 'KIUGRO_ERTEK', 'SZKENNELT_DOKUMENTUM',
    'NEM_UZEMANYAG_TETEL', 'FLOTTA_VALTOZAS', 'MERTEKEGYSEG_MJ', 'MERTEKEGYSEG_GJ', 'MERTEKEGYSEG_TONNA',
    'MERTEKEGYSEG_DARAB_KG', 'MINIMALBER_ALATT'];

  // emisszios_tenyezok_verseny_konvencio.json
  var FACTORS = {
    villamos_halozat: { kgco2e: 0.23, kwh: 1.0, scope: 2 },
    foldgaz: { kgco2e: 0.202, kwh: 1.0, scope: 1 },
    tavho: { kgco2e: 0.18, kwh: 1.0, scope: 2 },
    gazolaj: { kgco2e: 2.66, kwh: 10.0, scope: 1 },
    benzin: { kgco2e: 2.31, kwh: 9.1, scope: 1 },
    lpg_l: { kgco2e: 1.61, kwh: 6.9, scope: 1 },
    lpg_kg: { kgco2e: 2.94, kwh: 12.8, scope: 1 },
    napelem_sajat: { kgco2e: 0.0, kwh: 1.0, scope: null }
  };
  var CONV = { MJ_per_kWh: 3.6, kWh_per_GJ: 277.78, kg_per_PB_palack: 11.5 };
  var MIN_WAGE = 290800;
  var KIND_ID = { electricity: 'villamos_energia', gas: 'foldgaz', heat: 'tavho', water: 'viz' };
  var KIND_HU = { electricity: 'villamos energia', gas: 'földgáz', heat: 'távhő', water: 'víz', fuel: 'üzemanyag', lpg: 'PB-gáz / LPG' };
  var FUEL_HU = { gazolaj: 'gázolaj', benzin: 'benzin', lpg_l: 'LPG (liter)', lpg_kg: 'PB-gáz (kg)' };

  var QUESTIONS = [
    { id: 'P01', kerdes: 'Van írásos környezetvédelmi szabályzatuk vagy politikájuk?', tipus: 'igen_nem', mezok: ['P01'] },
    { id: 'P02', kerdes: 'Van tanúsított környezetirányítási rendszerük (ISO 14001)?', tipus: 'igen_nem', mezok: ['P02'] },
    { id: 'P03', kerdes: 'Van írásos munkavédelmi szabályzatuk?', tipus: 'igen_nem', mezok: ['P03'] },
    { id: 'P04', kerdes: 'Van etikai kódexük vagy korrupcióellenes szabályzatuk?', tipus: 'igen_nem', mezok: ['P04'] },
    { id: 'P05', kerdes: 'Működtetnek visszaélés-bejelentési rendszert?', tipus: 'igen_nem', mezok: ['P05'] },
    { id: 'P06', kerdes: 'Van beszállítói magatartási kódexük?', tipus: 'igen_nem', mezok: ['P06'] },
    { id: 'C01', kerdes: 'Hány korrupció vagy vesztegetés miatti jogerős elítélés volt a cég ellen (db)?', tipus: 'szam', mezok: ['C01'] },
    { id: 'C02', kerdes: 'Mekkora összegű korrupció vagy vesztegetés miatti bírságot szabtak ki (Ft)?', tipus: 'szam', mezok: ['C02'] },
    { id: 'T03', kerdes: 'A telephely 1 km-en belül van védett természeti területhez (pl. Natura 2000)?', tipus: 'igen_nem', mezok: ['T03'] }
  ];

  // ---------------------------------------------------------------- helpers
  var NUM_RE_SRC = '[-−–]?\\d{1,3}(?:[ \\u00a0\\u202f\\u2009\\u2007\\u2002-\\u2006\\u200a\\u2008\\u205f]\\d{3})+(?:,\\d+)?|[-−–]?\\d+(?:[,.]\\d+)?';
  function parseHu(s) {
    if (typeof s === 'number') return s;
    if (s === null || s === undefined) return NaN;
    var t = String(s).trim().replace(/[−–]/g, '-').replace(/[\s  ]/g, '');
    t = t.replace(/(ft|huf|forint|kwh|mwh|kg|óra|ora|fő|fo|db|m³|m3|liter|l)\.?$/i, '');
    if (/^-?\d+(\.\d{3})+(,\d+)?$/.test(t)) t = t.replace(/\./g, '');
    t = t.replace(',', '.');
    return t === '' ? NaN : Number(t);
  }
  function num(v) {
    if (typeof v === 'number') return v;
    var n = parseHu(v);
    return isNaN(n) ? null : n;
  }
  function norm(s) { return String(s || '').toLowerCase(); }
  function fold(s) { return norm(s).normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  function sum(a) { return a.reduce(function (s, x) { return s + x; }, 0); }
  function round(x, d) { var m = Math.pow(10, d); return Math.round(x * m) / m; }
  function fmtNum(x, d) {
    if (x === null || x === undefined || isNaN(x)) return String(x);
    var s = (d === undefined ? String(round(x, 6)) : x.toFixed(d)).split('.');
    s[0] = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return s.join(',');
  }
  var DAY = 86400000;
  function ymd(y, m, d) { return Date.UTC(y, m - 1, d); }
  function parseDate(v) {
    if (v === null || v === undefined || v === '') return null;
    if (typeof v === 'number' && isFinite(v)) {
      if (v > 20000 && v < 80000) return Math.round((v - 25569) * DAY); // Excel serial
      return null;
    }
    if (v instanceof Date) return Date.UTC(v.getFullYear(), v.getMonth(), v.getDate());
    var m = String(v).match(/(\d{4})\s*[.\-\/]\s*(\d{1,2})\s*[.\-\/]\s*(\d{1,2})/);
    if (m) return ymd(+m[1], +m[2], +m[3]);
    return null;
  }
  function dstr(t) { if (t === null || t === undefined) return '?'; var d = new Date(t); return d.getUTCFullYear() + '.' + String(d.getUTCMonth() + 1).padStart(2, '0') + '.' + String(d.getUTCDate()).padStart(2, '0') + '.'; }
  function days(a, b) { return Math.round((b - a) / DAY) + 1; }
  function baseName(p) { return String(p || '').split('/').pop(); }

  function docLines(doc) {
    var out = [];
    if (doc.pages) doc.pages.forEach(function (p, pi) { (p.lines || []).forEach(function (l, li) { out.push({ text: l, page: pi + 1, line: li + 1 }); }); });
    else if (doc.ocr && doc.ocr.pages) doc.ocr.pages.forEach(function (p, pi) { (p.lines || []).forEach(function (l, li) { out.push({ text: l, page: pi + 1, line: li + 1 }); }); });
    return out;
  }

  var UNIT_RE_SRC = 'kWh|MWh|GJ|MJ|m³|m3|kg|t|l|liter|db';
  /** Find first `label ... <number> <unit>` occurrence. units: allowed unit regex source. */
  function findLabeled(lines, labelRe, unitsSrc, opts) {
    opts = opts || {};
    var re = new RegExp('(' + NUM_RE_SRC + ')\\s*(' + (unitsSrc || UNIT_RE_SRC) + ')(?![\\wáéíóöőúüű])', 'i');
    for (var i = 0; i < lines.length; i++) {
      var t = lines[i].text;
      var m = t.match(labelRe);
      if (!m) continue;
      var rest = t.slice(m.index + m[0].length);
      if (opts.allowNext && i + 1 < lines.length) rest += '   ' + lines[i + 1].text;
      var v = rest.match(re);
      if (v) return { value: parseHu(v[1]), unit: normUnit(v[2]), raw: t.trim(), page: lines[i].page, line: lines[i].line, label: m[0].trim(), rest: rest };
    }
    return null;
  }
  function normUnit(u) {
    var x = String(u).trim();
    if (/^m3$/i.test(x) || x === 'm³') return 'm³';
    if (/^kwh$/i.test(x)) return 'kWh';
    if (/^mwh$/i.test(x)) return 'MWh';
    if (/^gj$/i.test(x)) return 'GJ';
    if (/^mj$/i.test(x)) return 'MJ';
    if (/^(l|liter)$/i.test(x)) return 'l';
    return x;
  }
  function toKWh(value, unit) {
    switch (unit) {
      case 'kWh': return value;
      case 'MWh': return value * 1000;
      case 'MJ': return value / CONV.MJ_per_kWh;
      case 'GJ': return value * CONV.kWh_per_GJ;
      default: return null;
    }
  }
  function findPeriod(lines) {
    var D = '(\\d{4}\\s?[.\\-/]\\s?\\d{1,2}\\s?[.\\-/]\\s?\\d{1,2}\\.?)';
    var re = new RegExp(D + '(?:\\s*-?\\s*t[óo]l)?\\s*(?:[–\\-—~]|\\bt[óo]l\\b|\\bto\\b)?\\s*' + D);
    var pref = null, any = null;
    for (var i = 0; i < lines.length; i++) {
      var m = lines[i].text.match(re);
      if (!m) continue;
      var rec = { start: parseDate(m[1]), end: parseDate(m[2]), raw: lines[i].text.trim(), page: lines[i].page, line: lines[i].line };
      if (/időszak|periódus|teljesítés/i.test(lines[i].text)) { pref = rec; break; }
      if (!any) any = rec;
    }
    return pref || any;
  }

  // ---------------------------------------------------------------- classification
  function headerText(doc) {
    return docLines(doc).slice(0, 18).map(function (l) { return l.text; }).join('\n');
  }
  function kindFromText(t) {
    var s = norm(t);
    if (/tranzakci|üzemanyagkártya|uzemanyagkartya|kártya.*kivonat/.test(s)) return 'fuel';
    if (/pb-gáz|pb gáz|palack|propán|autógáz|\blpg\b/.test(s)) return 'lpg';
    if (/távhő|távfűtés|hőszolgáltat|távhőszolgáltat/.test(s)) return 'heat';
    if (/földgáz|gázszolgáltat|gázszámla|gáz energia/.test(s)) return 'gas';
    if (/villamos ?energia|villamosenergia|áramszámla|villamosáram/.test(s)) return 'electricity';
    if (/víz|csatorna/.test(s)) return 'water';
    if (/származási garancia/.test(s)) return 'green_cert';
    return null;
  }
  function kindFromPath(p) {
    var s = fold(p);
    if (/uzemanyag|tankol|kartya/.test(s)) return 'fuel';
    if (/pb_?gaz|lpg|palack|propan|targonca/.test(s)) return 'lpg';
    if (/tavho|tavfut|hoszolg/.test(s)) return 'heat';
    if (/foldgaz|(^|\/)gaz/.test(s)) return 'gas';
    if (/villamos|aram|elektromos/.test(s)) return 'electricity';
    if (/(^|\/|_)viz|csatorna/.test(s)) return 'water';
    if (/hulladek/.test(s)) return 'waste';
    if (/flotta|jarmu/.test(s)) return 'fleet';
    if (/napelem|solar|pv/.test(s)) return 'solar';
    if (/baleset/.test(s)) return 'accidents';
    if (/berszam|letszam|hr\//.test(s)) return 'hr';
    return null;
  }
  function xlsxHeader(rows, testFn) {
    for (var i = 0; i < Math.min(rows.length, 15); i++) {
      var r = rows[i] || [];
      var cells = r.map(function (c) { return norm(c); });
      if (testFn(cells)) return i;
    }
    return -1;
  }
  function classifyXlsxSheet(rows) {
    var has = function (re) { return xlsxHeader(rows, function (c) { return c.some(function (x) { return re.test(x); }); }); };
    if (has(/hulladékkód|hulladek ?kod|\bhak\b|ewc/) >= 0) return 'waste';
    if (has(/törzsszám|munkavállaló azonosító/) >= 0 || (has(/belépés/) >= 0 && has(/alapbér|bér/) >= 0)) return 'hr';
    if (has(/munkaképtelenség|kiesett nap|táppénzes nap/) >= 0) return 'accidents';
    if (has(/ledolgozott órá/) >= 0) return 'hours';
    if (has(/helyben felhasznált|betáplált|megtermelt/) >= 0) return 'solar';
    if (has(/rendszám/) >= 0) return 'fleet';
    return null;
  }
  function classify(doc) {
    if (doc.type === 'json') return doc.json && (doc.json.cegnev || doc.json.netto_arbevetel_mft !== undefined) ? 'company' : 'ignore';
    if (doc.type === 'md' || doc.type === 'other') return 'ignore';
    if (doc.type === 'xlsx') return 'xlsx';
    if (doc.type === 'image') {
      if (doc.fuelRows && doc.fuelRows.length) return 'fuel';
      var k0 = doc.ocr ? kindFromText(headerText(doc)) : null;
      return k0 || kindFromPath(doc.path) || 'image_unknown';
    }
    if (doc.type === 'pdf') {
      var k = kindFromText(headerText(doc));
      if (!k) k = kindFromPath(doc.path);
      if (!k) k = kindFromText(docLines(doc).map(function (l) { return l.text; }).join('\n'));
      return k || 'unknown';
    }
    return 'ignore';
  }

  // ---------------------------------------------------------------- Result builder
  function Ctx() {
    this.anom = {}; this.anomList = [];
    this.trace = {}; this.forrasok = {}; this.warn = []; this.questions = [];
  }
  Ctx.prototype.flag = function (kod, uzenet, fajl) {
    this.anom[kod] = true;
    this.anomList.push({ kod: kod, uzenet: uzenet, fajl: fajl || null });
  };
  Ctx.prototype.t = function (field, keplet) {
    if (!this.trace[field]) this.trace[field] = { keplet: keplet || '', tetelek: [] };
    else if (keplet) this.trace[field].keplet = keplet;
    return this.trace[field];
  };
  Ctx.prototype.item = function (field, fajl, hely, ertek, egyseg, megjegyzes) {
    var it = { fajl: fajl, hely: hely, ertek: ertek, egyseg: egyseg };
    if (megjegyzes) it.megjegyzes = megjegyzes;
    this.t(field).tetelek.push(it);
  };
  function loc(l) { return l ? (l.page ? l.page + '. oldal, ' : '') + '"' + (l.raw || l.text || '').replace(/\s{2,}/g, ' ') + '"' : ''; }

  // ---------------------------------------------------------------- utility invoices
  var QTY_LABELS = {
    electricity: [/elszámolt\s+(fogyasztás|mennyiség|energia)/i, /hálózatból\s+vételezett/i, /vételezett\s+(energia|mennyiség|villamos)/i, /fogyasztás\s+összesen/i, /villamos\s*energia\s+díj/i],
    gas: [/elszámolt\s+(energia|hőmennyiség|mennyiség|gázenergia|energiamennyiség)/i, /energiamennyiség/i, /földgáz\s+(energia|molekula)díj/i],
    heat: [/elszámolt\s+(hőmennyiség|energia|mennyiség)/i, /hőfogyasztás|felhasznált\s+hő/i, /hődíj|távhő\s+díj/i],
    water: [/vízfogyasztás|elszámolt\s+víz|fogyasztott\s+víz|ivóvíz\s+fogyasztás/i, /ivóvíz\s*díj|vízdíj/i]
  };
  var ENERGY_UNITS = 'kWh|MWh|GJ|MJ';

  function parseUtility(doc, kind) {
    var lines = docLines(doc);
    var head = headerText(doc);
    var inv = { doc: doc, file: doc.path, kind: kind, lines: lines };
    var per = findPeriod(lines);
    inv.period = per;
    inv.start = per ? per.start : null; inv.end = per ? per.end : null;
    var no = findLabeled(lines, /számla\s+(sorszáma|száma)/i, '\\S+');
    var noM = null;
    for (var i = 0; i < lines.length; i++) {
      var mm = lines[i].text.match(/^\s*számla\s+(?:sorszáma|száma)\s{2,}(\S+)/i);
      if (mm) { noM = mm[1]; break; }
    }
    inv.invoiceNo = noM || (no ? no.raw : null);
    inv.isCorrection = /helyesbítő|helyesbítés|módosító számla|stornó/i.test(head);
    if (inv.isCorrection) {
      for (var j = 0; j < lines.length; j++) {
        var cm = lines[j].text.match(/(?:helyesbített|eredeti|módosított)\s+számla(?:\s+sorszáma)?\s{2,}(\S+)/i);
        if (cm) { inv.correctsNo = cm[1]; break; }
      }
    }
    // meter readings
    var meterUnits = 'kWh|MWh|m³|m3|GJ|MJ';
    var op = findLabeled(lines, /nyitó\s+(mérő)?állás/i, meterUnits);
    var cl = findLabeled(lines, /záró\s+(mérő)?állás/i, meterUnits);
    if (op && cl && !/helyes záró/i.test(cl.raw)) { inv.open = op; inv.close = cl; }
    // meter / site identification
    var pod = findLabeled(lines, /(POD azonosító|mérési pont|mérő gyári száma|felhasználási hely azonosító)/i, '\\S+');
    inv.meterKey = '';
    for (var k2 = 0; k2 < lines.length; k2++) {
      var pm = lines[k2].text.match(/(?:POD azonosító|mérési pont azonosító|mérő gyári száma)\s{2,}(\S+)/i);
      if (pm) { inv.meterKey = pm[1]; break; }
    }
    if (!inv.meterKey && pod) inv.meterKey = pod.raw;
    // quantity
    var unitsAllowed = kind === 'water' ? 'm³|m3' : ENERGY_UNITS;
    var q = null;
    var labels = QTY_LABELS[kind] || [];
    if (inv.isCorrection) {
      q = findLabeled(lines, /helyes(?:bített)?\s+(mennyiség|fogyasztás|energia)|új\s+mennyiség/i, unitsAllowed, { allowNext: false });
      if (q) q.correctedFrom = 'helyes';
      if (!q) {
        var diff = findLabeled(lines, /különbözet|eltérés/i, unitsAllowed);
        if (diff) { inv.diff = diff; }
      }
    }
    if (!q && !inv.diff) {
      for (var li = 0; li < labels.length && !q; li++) q = findLabeled(lines, labels[li], unitsAllowed);
    }
    if (q) {
      // "3 625 m³ / 34 508 kWh": prefer an energy unit occurring later on the line
      if (kind !== 'water') {
        var re2 = new RegExp('(' + NUM_RE_SRC + ')\\s*(' + ENERGY_UNITS + ')(?![\\w])', 'gi');
        var all = []; var mm2;
        while ((mm2 = re2.exec(q.rest))) all.push({ value: parseHu(mm2[1]), unit: normUnit(mm2[2]) });
        if (all.length) { q.value = all[0].value; q.unit = all[0].unit; }
      }
      inv.qty = q;
    }
    if (kind === 'gas' && !inv.qty && !inv.diff) {
      // only m³ + calorific value: kWh = m³ × hőérték (MJ/m³) / 3.6
      var m3 = findLabeled(lines, /elfogyasztott|gázmennyiség|fogyasztás|elszámolt/i, 'm³|m3');
      var hv = findLabeled(lines, /hőérték|fűtőérték|égéshő/i, 'kWh\\/n?m³|kWh\\/n?m3|MJ\\/n?m³|MJ\\/n?m3|MJ|kWh');
      if (hv && /^kWh/i.test(hv.unit)) { hv = Object.assign({}, hv, { value: hv.value * CONV.MJ_per_kWh, unit: 'MJ/m³', fromKWh: hv.value }); }
      if (m3 && hv) inv.m3hv = { m3: m3, hv: hv };
      else if (m3) inv.m3only = m3;
    }
    // calorific value (used to convert m³ meter readings when filling gaps)
    if (kind === 'gas') {
      var hv2 = findLabeled(lines, /hőérték|fűtőérték|égéshő/i, 'kWh\\/n?m³|kWh\\/n?m3|MJ\\/n?m³|MJ\\/n?m3|MJ|kWh');
      if (hv2) inv.hv = /^kWh/i.test(hv2.unit) ? hv2.value * CONV.MJ_per_kWh : hv2.value;
    }
    if (kind === 'electricity') {
      var GREEN_RE = /származási garanci|megújuló forrásból|zöld\s?áram|zöldenergia|HU-GO|\bGO\b|tanúsított megújuló/i;
      var cand = [];
      for (var g = 0; g < lines.length; g++) if (GREEN_RE.test(lines[g].text)) cand.push(g);
      // the explicit "Származási garancia" line decides; product names only as fallback
      var gi = cand.filter(function (x) { return /származási garanci/i.test(lines[x].text); })[0];
      if (gi === undefined) gi = cand[0];
      if (gi !== undefined) {
        var nextL = lines[gi + 1] && !/^\s*\S[^:]*\s{3,}\S/.test(lines[gi + 1].text.replace(/^\s+/, '')) ? lines[gi + 1].text : '';
        var ctxTxt = lines[gi].text + '   ' + nextL;
        var afterLabel = ctxTxt.replace(/^.*?származási garancia\S*\s*/i, '');
        var negative = /^\s*(nincs|nem|—|-|–|0\s*%|n\/a)\b/i.test(afterLabel) || /\bnincs\b|nem\s+(igazolt|megújuló)/i.test(ctxTxt);
        if (!negative) {
          var gm = ctxTxt.match(new RegExp('(' + NUM_RE_SRC + ')\\s*(kWh|MWh)', 'i'));
          var pm2 = ctxTxt.match(/(\d{1,3}(?:,\d+)?)\s*%/);
          inv.green = { line: lines[gi], kwh: gm ? toKWh(parseHu(gm[1]), normUnit(gm[2])) : null, pct: pm2 ? parseHu(pm2[1]) : null };
        }
      }
    }
    return inv;
  }

  function invoiceKWhOrUnits(inv) {
    // returns {value (kWh, or m³ for water), unitNote, srcUnit, srcValue}
    if (inv.qty) {
      if (inv.kind === 'water') return { value: inv.qty.value, srcUnit: 'm³', srcValue: inv.qty.value };
      return { value: toKWh(inv.qty.value, inv.qty.unit), srcUnit: inv.qty.unit, srcValue: inv.qty.value };
    }
    if (inv.m3hv) {
      return { value: inv.m3hv.m3.value * inv.m3hv.hv.value / CONV.MJ_per_kWh, srcUnit: 'm³', srcValue: inv.m3hv.m3.value, hv: inv.m3hv.hv.value };
    }
    return null;
  }

  function processUtilities(ctx, invoices, kind, year, field, answers, questions) {
    var Y0 = ymd(year, 1, 1), Y1 = ymd(year, 12, 31);
    var unit = kind === 'water' ? 'm³' : 'kWh';
    // group by meter
    var groups = {};
    invoices.forEach(function (inv) { (groups[inv.meterKey || ''] = groups[inv.meterKey || ''] || []).push(inv); });
    if (Object.keys(groups).length > 1 && groups['']) {
      // invoices without meter id (e.g. corrections) join the single best group by period
      var orphans = groups['']; delete groups[''];
      var keys = Object.keys(groups);
      orphans.forEach(function (o) { groups[keys[0]].push(o); });
    }
    var total = 0;
    var green = 0;
    var monthly = [];
    Object.keys(groups).forEach(function (gk) {
      var list = groups[gk];
      var corrections = list.filter(function (i) { return i.isCorrection; });
      var base = list.filter(function (i) { return !i.isCorrection; });
      base.forEach(function (i) { i.val = invoiceKWhOrUnits(i); });
      corrections.forEach(function (c) {
        ctx.flag('HELYESBITO_SZAMLA', 'Helyesbítő számla: ' + baseName(c.file) + (c.correctsNo ? ' (helyesbített: ' + c.correctsNo + ')' : '') + ' – csak a helyesbített mennyiség számít.', c.file);
        var target = null;
        if (c.correctsNo) target = base.filter(function (b) { return b.invoiceNo === c.correctsNo; })[0];
        if (!target) target = base.filter(function (b) { return b.start === c.start && b.end === c.end; })[0];
        var cv = c.qty ? (kind === 'water' ? c.qty.value : toKWh(c.qty.value, c.qty.unit)) : null;
        if (cv === null && c.diff && target && target.val) cv = target.val.value + (kind === 'water' ? c.diff.value : toKWh(c.diff.value, c.diff.unit));
        if (target) {
          target.superseded = { by: c, origVal: target.val };
          if (cv !== null) target.val = { value: cv, srcUnit: c.qty ? c.qty.unit : unit, srcValue: c.qty ? c.qty.value : cv, corrected: true };
        } else if (cv !== null) {
          c.val = { value: cv, srcUnit: c.qty ? c.qty.unit : unit, srcValue: c.qty ? c.qty.value : cv, corrected: true };
          base.push(c);
        }
      });
      base.sort(function (a, b) { return (a.start || 0) - (b.start || 0); });
      // per-invoice contribution
      base.forEach(function (inv) {
        if (!inv.val && inv.open && inv.close && inv.open.unit === inv.close.unit && !inv.isCorrection) {
          var md = inv.close.value - inv.open.value, mu2 = inv.open.unit;
          var mv = kind === 'water' ? (mu2 === 'm³' ? md : null) : toKWh(md, mu2);
          if (mv === null && kind === 'gas' && mu2 === 'm³' && inv.hv) mv = md * inv.hv / CONV.MJ_per_kWh;
          if (mv !== null && md >= 0) {
            inv.val = { value: mv, srcUnit: mu2, srcValue: md, fromMeter: true };
            ctx.warn.push(baseName(inv.file) + ': nincs elszámolt mennyiség sor – a mérőállás-különbségből számolva (' + fmtNum(inv.close.value) + ' − ' + fmtNum(inv.open.value) + ' ' + mu2 + '). Ellenőrizendő!');
          }
        }
        if (!inv.val && kind === 'gas' && inv.m3only) {
          var qh = 'HOERTEK:' + inv.file, ah = num(answers[qh]);
          questions.push({ id: qh, kerdes: baseName(inv.file) + ': a gázszámlán csak m³ szerepel (' + fmtNum(inv.m3only.value) + ' m³), hőérték nélkül. Mekkora az elszámolási hőérték (MJ/m³)?', tipus: 'szam', mezok: [field], kotelezo: true, ok: 'kWh = m³ × hőérték / 3,6 – hőérték nélkül nem számolható.', valasz: ah === null ? undefined : ah });
          if (ah !== null) inv.val = { value: inv.m3only.value * ah / CONV.MJ_per_kWh, srcUnit: 'm³', srcValue: inv.m3only.value, hv: ah };
          else ctx.warn.push(baseName(inv.file) + ': csak m³ van hőérték nélkül – a mennyiség NEM számít bele, amíg a hőértéket meg nem adják (' + qh + ').');
        }
        if (!inv.val) {
          var qm = 'MENNYISEG:' + inv.file, am = num(answers[qm]);
          if (!(kind === 'gas' && inv.m3only)) {
            questions.push({ id: qm, kerdes: baseName(inv.file) + ': nem található az elszámolt mennyiség. Mennyi a számlán elszámolt ' + KIND_HU[kind] + ' mennyiség (' + unit + ')?', tipus: 'szam', mezok: [field], kotelezo: true, ok: 'A számlából nem olvasható ki a mennyiség.', valasz: am === null ? undefined : am });
            if (am !== null) inv.val = { value: am, srcUnit: unit, srcValue: am, answered: true };
            else ctx.warn.push(baseName(inv.file) + ': nem található elszámolt mennyiség – NEM számít bele, amíg meg nem adják (' + qm + ').');
          }
          if (!inv.val) return;
        }
        if (kind === 'gas' && inv.qty && inv.qty.unit === 'MJ') ctx.flag('MERTEKEGYSEG_MJ', baseName(inv.file) + ': MJ-ban elszámolt gáz (kWh = MJ / 3,6).', inv.file);
        if (kind === 'heat' && inv.qty && inv.qty.unit === 'GJ') ctx.flag('MERTEKEGYSEG_GJ', baseName(inv.file) + ': GJ-ban elszámolt távhő (1 GJ = 277,78 kWh).', inv.file);
        var share = 1, note = '';
        if (inv.start === null || inv.end === null) ctx.warn.push(baseName(inv.file) + ': nem található elszámolási időszak – a teljes mennyiség a tárgyévbe számít, időarányosítás és hiánypótlás nélkül. Ellenőrizendő!');
        if (inv.start !== null && inv.end !== null) {
          var tot = days(inv.start, inv.end);
          var os = Math.max(inv.start, Y0), oe = Math.min(inv.end, Y1);
          var ov = oe >= os ? days(os, oe) : 0;
          share = ov / tot;
          if (ov > 0 && ov < tot) {
            ctx.flag('IDOSZAK_ATNYULIK', baseName(inv.file) + ': az elszámolási időszak (' + dstr(inv.start) + ' – ' + dstr(inv.end) + ') átnyúlik a tárgyéven; ' + ov + '/' + tot + ' nap számít.', inv.file);
            note = 'időarányosítás: ' + ov + '/' + tot + ' nap a tárgyévben';
          } else if (ov === 0) note = 'tárgyéven kívüli időszak – nem számít';
        }
        var contrib = inv.val.value * share;
        inv.contrib = contrib;
        total += contrib;
        var label = inv.val.corrected ? 'helyesbített mennyiség (' + baseName(inv.superseded ? inv.superseded.by.file : inv.file) + ')' : (inv.qty ? inv.qty.label : (inv.m3hv ? 'm³ × hőérték / 3,6' : ''));
        var srcTxt = inv.val.corrected && inv.superseded ? 'eredeti ' + fmtNum(inv.superseded.origVal ? inv.superseded.origVal.value : NaN) + ' ' + unit + ' helyett ' : '';
        var hely = (inv.val.corrected && inv.superseded ? loc(inv.superseded.by.qty || {}) : (inv.qty ? loc(inv.qty) : (inv.m3hv ? loc(inv.m3hv.m3) + ' × ' + loc(inv.m3hv.hv) : '')));
        var conv = '';
        if (inv.val.srcUnit && inv.val.srcUnit !== unit) conv = fmtNum(inv.val.srcValue) + ' ' + inv.val.srcUnit + ' → ' + fmtNum(inv.val.value) + ' ' + unit;
        ctx.item(field, inv.file, (label ? label + ': ' : '') + hely, contrib, unit,
          [(srcTxt + (conv || '')).trim(), note, inv.period ? 'időszak ' + dstr(inv.start) + ' – ' + dstr(inv.end) : ''].filter(Boolean).join('; ') || undefined);
        if (inv.superseded) ctx.item(field, inv.superseded.by.file, 'helyesbítő számla – az eredeti mennyiséget felváltja', 0, unit, 'nem adódik hozzá, csak a helyesbített mennyiség számít');
        if (inv.green && kind === 'electricity') {
          var gk2 = inv.green.kwh !== null ? inv.green.kwh : (inv.green.pct !== null ? inv.val.value * inv.green.pct / 100 : inv.val.value);
          green += gk2 * share;
          ctx.item('E09', inv.file, 'származási garancia: ' + loc(inv.green.line), gk2 * share, 'kWh', 'megújuló vásárolt villamos energia (helyalapú Scope 2-t nem csökkenti)');
        }
        if (inv.start !== null && inv.end !== null && share > 0) monthly.push({ inv: inv, rate: inv.val.value / days(inv.start, inv.end), dur: days(inv.start, inv.end) });
      });
      // coverage gaps -> missing invoices
      var covered = base.filter(function (b) { return b.start !== null && b.end !== null; });
      if (covered.length >= 2) {
        var cursor = Y0, gaps = [];
        covered.forEach(function (b, idx) {
          if (b.start > cursor && b.start > Y0 && cursor <= Y1) gaps.push({ start: cursor, end: Math.min(b.start - DAY, Y1), prev: covered[idx - 1] || null, next: b });
          cursor = Math.max(cursor, b.end + DAY);
        });
        if (cursor <= Y1) gaps.push({ start: cursor, end: Y1, prev: covered[covered.length - 1], next: null });
        gaps.forEach(function (gp) {
          var gd = days(gp.start, gp.end);
          var label = dstr(gp.start) + ' – ' + dstr(gp.end);
          var qid = 'HIANYZO:' + KIND_ID[kind] + ':' + dstr(gp.start);
          var filled = null, how = '';
          if (gp.prev && gp.next && gp.prev.close && gp.next.open && gp.prev.close.unit === gp.next.open.unit) {
            var mu = gp.prev.close.unit;
            var diffU = gp.next.open.value - gp.prev.close.value;
            if (kind === 'water' || mu === unit) { filled = diffU; how = 'mérőállás-különbség: ' + fmtNum(gp.next.open.value) + ' − ' + fmtNum(gp.prev.close.value) + ' ' + mu; }
            else if (mu === 'm³' && kind === 'gas') {
              var hvs = [gp.prev.hv, gp.next.hv].filter(function (x) { return x; });
              if (hvs.length) { var hvAvg = sum(hvs) / hvs.length; filled = diffU * hvAvg / CONV.MJ_per_kWh; how = 'mérőállás-különbség ' + fmtNum(diffU) + ' m³ × átlagos hőérték ' + fmtNum(hvAvg) + ' MJ/m³ / 3,6'; }
            } else if (toKWh(1, mu) !== null) { filled = toKWh(diffU, mu); how = 'mérőállás-különbség ' + fmtNum(diffU) + ' ' + mu; }
          }
          var ans = answers[qid];
          var rates = monthly.filter(function (m) { return m.inv.meterKey === (gp.prev || gp.next || {}).meterKey; });
          var estimate = rates.length ? sum(rates.map(function (m) { return m.rate; })) / rates.length * gd : 0;
          ctx.flag('HIANYZO_SZAMLA', KIND_HU[kind] + ': hiányzik a(z) ' + label + ' időszak számlája' + (filled !== null ? ' – pótolva a szomszédos számlák mérőállásaiból (' + fmtNum(filled) + ' ' + unit + ').' : ' – a mérőállásokból nem pótolható, adatot kérünk.'), gp.prev ? gp.prev.file : (gp.next ? gp.next.file : null));
          if (filled !== null) {
            total += filled;
            ctx.item(field, (gp.prev ? gp.prev.file : '') + ' + ' + (gp.next ? gp.next.file : ''), 'pótolt hiányzó időszak ' + label + ': ' + loc(gp.prev.close) + ' → ' + loc(gp.next.open), filled, unit, how);
            monthly.push({ inv: { file: 'pótolt ' + label, meterKey: (gp.prev || {}).meterKey }, rate: filled / gd, dur: gd, filled: true });
            if (kind === 'electricity' && gp.prev.green && gp.next.green && gp.prev.green.kwh === null && gp.next.green.kwh === null) {
              var gpct = gp.prev.green.pct !== null && gp.next.green.pct !== null ? Math.min(gp.prev.green.pct, gp.next.green.pct) : 100;
              green += filled * gpct / 100;
              ctx.item('E09', gp.prev.file + ' + ' + gp.next.file, 'pótolt időszak ' + label + ' – a szomszédos számlák zöldáram-szerződése (' + gpct + '%) alapján', filled * gpct / 100, 'kWh', 'származási garanciás szerződés mindkét szomszédos hónapban');
            }
          } else {
            var useV = (ans !== undefined && ans !== null && ans !== '' && !isNaN(num(ans))) ? num(ans) : estimate;
            total += useV;
            ctx.item(field, null, 'hiányzó időszak ' + label, useV, unit, ans !== undefined && ans !== null && ans !== '' ? 'tulajdonosi válasz' : 'becslés: átlagos napi fogyasztás × ' + gd + ' nap (válasz hiányában)');
            questions.push({ id: qid, kerdes: 'Hiányzik a(z) ' + KIND_HU[kind] + ' számla a ' + label + ' időszakra. Mennyi volt a fogyasztás (' + unit + ')?', tipus: 'szam', mezok: [field], alapertelmezett: estimate, kotelezo: true, ok: 'A számla hiányzik és a mérőállásokból nem pótolható.' });
          }
        });
      }
    });
    // outliers on daily rates (monthly-ish periods only)
    var series = monthly.filter(function (m) { return m.dur <= 62; }).sort(function (a, b) { return (a.inv.start || 0) - (b.inv.start || 0); });
    detectOutliers(ctx, series.map(function (m) { return { v: m.rate, file: m.inv.file, label: (m.inv.start ? dstr(m.inv.start) : m.inv.file) }; }), KIND_HU[kind] + ' napi átlagfogyasztás', unit + '/nap', (kind === 'gas' || kind === 'heat') ? 3 : 1.8);
    return { total: total, green: green };
  }

  /** Neighbour-ratio outlier test; `hi` = ratio limit (seasonal heating series get a wider band). */
  function detectOutliers(ctx, seq, what, unit, hi) {
    hi = hi || 1.8;
    if (seq.length < 4) return;
    for (var i = 0; i < seq.length; i++) {
      // median of up to two neighbours on each side (robust against a neighbouring outlier)
      var nb = [];
      for (var k = Math.max(0, i - 2); k <= Math.min(seq.length - 1, i + 2); k++) if (k !== i) nb.push(seq[k].v);
      nb.sort(function (a, b) { return a - b; });
      var avg = nb.length % 2 ? nb[(nb.length - 1) / 2] : (nb[nb.length / 2 - 1] + nb[nb.length / 2]) / 2;
      if (avg <= 0) continue;
      var r = seq[i].v / avg;
      if (r > hi || r < 1 / (hi + 0.3)) {
        ctx.flag('KIUGRO_ERTEK', what + ' kiugró: ' + seq[i].label + ' = ' + fmtNum(seq[i].v, 1) + ' ' + unit + ' (szomszédos medián ' + fmtNum(avg, 1) + ', arány ' + fmtNum(r, 2) + ') – ellenőrizendő, a számításban az eredeti érték szerepel.', seq[i].file);
      }
    }
  }

  // ---------------------------------------------------------------- fuel
  var PLATE_SRC = '[A-Z]{2,4}(?:[ -][A-Z]{2})?[- ]\\d{2,3}';
  var FUEL_ROW_RE = new RegExp('^\\s*(\\d{4}\\s?[.\\-/]\\s?\\d{1,2}\\s?[.\\-/]\\s?\\d{1,2}\\.?)\\s+(.+?)\\s+(' + PLATE_SRC + ')\\s+(.+?)\\s+(' + NUM_RE_SRC + ')\\s*(l|liter|db|kg|m³|csomag|pár)\\s+(' + NUM_RE_SRC + ')\\s+(' + NUM_RE_SRC + ')\\s*(?:Ft)?\\s*$');
  function productKind(product, unit, answers) {
    var p = fold(product);
    if (answers) {
      var a = fold(answers['TERMEK:' + String(product).trim()]).trim();
      if (a) {
        if (/^(gazolaj|diesel|dizel)/.test(a)) return 'gazolaj';
        if (/^benzin/.test(a)) return 'benzin';
        if (/^(lpg|autogaz|pb)/.test(a)) return unit === 'kg' ? 'lpg_kg' : 'lpg_l';
        if (/^(nem|egyeb|nem_uzemanyag|kihagy)/.test(a)) return 'nem_uzemanyag';
      }
    }
    if (unit === 'db' || unit === 'csomag' || unit === 'pár') return 'nem_uzemanyag';
    if (/adblue|urea|mos[oa]|folyadek|kave|uditő|udito|ital\b|etel|snack|bolti|szendvics|olaj\s*(5w|10w|0w)|motorolaj|kenoanyag|matrica|autopalya|parkol|adalek|additiv|kanna|tisztito|fagyallo|hutofolyadek|desztillalt|ablaktorlo|izzo/.test(p)) return 'nem_uzemanyag';
    if (/gazolaj|diesel|dizel|\bd\b|eurodiesel|\bb7\b|\bhvo\b/.test(p)) return 'gazolaj';
    if (/benzin|\b9[58]\b|\b100\b|\be10\b|\be5\b|super|natura|v-?power|\bron\b/.test(p)) return 'benzin';
    if (/lpg|autogaz|propan|\bpb\b/.test(p)) return unit === 'kg' ? 'lpg_kg' : 'lpg_l';
    if (!p.replace(/[^a-z]/g, '')) return 'ismeretlen';
    // unknown product sold by volume/mass on a fuel card: never guess silently – ask
    if (unit === 'l' || unit === 'kg' || unit === 'm³') return 'ismeretlen';
    return 'nem_uzemanyag';
  }
  function parseFuelDoc(doc) {
    var rows = [];
    if (doc.fuelRows && doc.fuelRows.length) {
      doc.fuelRows.forEach(function (r, i) {
        var st = norm(r.status);
        if (r.deleted || st === 'deleted' || st === 'torolt' || st === 'törölt' || st === 'ignored') return;
        var liters = num(r.liters !== undefined ? r.liters : r.qty);
        var price = num(r.unitPrice !== undefined ? r.unitPrice : r.price);
        var total = num(r.total);
        var corrected = !!(r.corrected || r.userEdited || r.edited || st === 'corrected' || st === 'javitott' || st === 'javított' || st === 'confirmed' || st === 'jovahagyott' || st === 'jóváhagyott');
        var checksumOk = (liters !== null && price !== null && total !== null) ? Math.abs(liters * price - total) <= Math.max(3, total * 0.0005) : !!r.checksumOk;
        var where = (r.page ? r.page + '. oldal' + (r.line ? ', ' + r.line + '. sor' : '') : 'OCR sor ' + (i + 1));
        rows.push({ file: doc.path, hely: where + ': ' + [r.date, r.station, r.plate, r.product, liters + ' ' + (r.unit || 'l'), price, total].filter(function (x) { return x !== null && x !== undefined; }).join(' | '),
          date: parseDate(r.date), plate: r.plate, product: r.product || '', qty: liters, unit: normUnit(r.unit || 'l'), unitPrice: price, total: total,
          checksumOk: checksumOk, ocr: true, corrected: corrected, confidence: r.confidence, raw: r.raw, page: r.page, line: r.line });
      });
      return rows;
    }
    docLines(doc).forEach(function (l) {
      var m = l.text.match(FUEL_ROW_RE);
      if (!m) return;
      var qty = parseHu(m[5]), price = parseHu(m[7]), tot = parseHu(m[8]);
      rows.push({ file: doc.path, hely: l.page + '. oldal, "' + l.text.trim().replace(/\s{2,}/g, ' | ') + '"', date: parseDate(m[1]), station: m[2].trim(), plate: m[3].replace(' ', '-'), product: m[4].trim(), qty: qty, unit: normUnit(m[6]), unitPrice: price, total: tot, checksumOk: Math.abs(qty * price - tot) <= Math.max(1, tot * 0.002) });
    });
    return rows;
  }

  // ---------------------------------------------------------------- LPG invoices
  function parseLpgDoc(doc) {
    var lines = docLines(doc);
    var out = [];
    var per = findPeriod(lines);
    lines.forEach(function (l) {
      var t = l.text;
      if (/bérleti|bérlet|kaució|kiszállítás|szállítási díj|fuvar|összesen|áfa/i.test(t)) return;
      if (!/gáz|töltet|propán|lpg|pb|palack/i.test(t)) return;
      var mdb = t.match(new RegExp('(' + NUM_RE_SRC + ')\\s*db\\b', 'i'));
      if (mdb && /palack|töltet/i.test(t)) {
        var kgm = t.match(/(\d{1,2}(?:,\d+)?)\s*kg/i);
        var kgPer = kgm ? parseHu(kgm[1]) : CONV.kg_per_PB_palack;
        out.push({ file: doc.path, hely: loc(Object.assign({}, l, { raw: t })), kind: 'lpg_kg', qty: parseHu(mdb[1]) * kgPer, src: parseHu(mdb[1]) + ' db × ' + fmtNum(kgPer) + ' kg', bottles: true, period: per });
        return;
      }
      var ml = t.match(new RegExp('(' + NUM_RE_SRC + ')\\s*(l|liter)\\b', 'i'));
      if (ml) { out.push({ file: doc.path, hely: loc(Object.assign({}, l, { raw: t })), kind: 'lpg_l', qty: parseHu(ml[1]), src: ml[0], period: per }); return; }
      var mk = t.match(new RegExp('(' + NUM_RE_SRC + ')\\s*kg\\b', 'i'));
      if (mk && !/\d\s*kg\s*\)/.test(t.slice(0, mk.index + mk[0].length + 2))) out.push({ file: doc.path, hely: loc(Object.assign({}, l, { raw: t })), kind: 'lpg_kg', qty: parseHu(mk[1]), src: mk[0], period: per });
    });
    return out;
  }

  // ---------------------------------------------------------------- xlsx helpers
  function findCol(header, re) {
    for (var i = 0; i < header.length; i++) if (re.test(norm(header[i]))) return i;
    return -1;
  }
  function tableRows(rows, hdrIdx) {
    var out = [];
    for (var i = hdrIdx + 1; i < rows.length; i++) {
      var r = rows[i] || [];
      var nonEmpty = r.filter(function (c) { return c !== '' && c !== null && c !== undefined; });
      if (!nonEmpty.length) continue;
      if (nonEmpty.length === 1 && typeof nonEmpty[0] === 'string' && /fiktív|mintaadat|összesen/i.test(nonEmpty[0])) continue;
      out.push({ r: r, rowNo: i + 1 });
    }
    return out;
  }
  function yes(v) { var s = fold(v).trim(); return s === 'igen' || s === 'i' || s === 'yes' || s === 'true' || s === 'x' || v === true || v === 1; }

  // ---------------------------------------------------------------- main
  function normAnswer(q, v) {
    if (v === undefined || v === null || v === '') return undefined;
    if (q.tipus === 'igen_nem') {
      if (typeof v === 'boolean') return v;
      var s = fold(v).trim();
      if (/^(igen|i|true|yes|1)$/.test(s)) return true;
      if (/^(nem|n|false|no|0)$/.test(s)) return false;
      return undefined;
    }
    if (q.tipus === 'szam') { var n = num(v); return n === null ? undefined : n; }
    return v;
  }

  function compute(docs, answers, opts) {
    docs = docs || []; answers = answers || {}; opts = opts || {};
    var ctx = new Ctx();
    var E = {};
    var questions = [];
    var year = opts.year || 2025;

    // --- classify
    var byKind = {};
    var company = null;
    docs.forEach(function (d) {
      var k = classify(d);
      if (k === 'company') { company = d; return; }
      if (k === 'xlsx') {
        Object.keys(d.sheets || {}).forEach(function (sn) {
          var sk = classifyXlsxSheet(d.sheets[sn]);
          if (sk) (byKind[sk] = byKind[sk] || []).push({ doc: d, sheet: sn, rows: d.sheets[sn] });
        });
        return;
      }
      (byKind[k] = byKind[k] || []).push(d);
    });
    (byKind.unknown || []).concat(byKind.image_unknown || []).forEach(function (d) {
      ctx.warn.push(baseName(d.path) + ': a dokumentum típusa nem ismerhető fel (sem a tartalmából, sem az útvonalából) – NEM került feldolgozásra. Ellenőrizendő!');
    });
    if (company && company.json && company.json.targyev) year = +company.json.targyev || year;
    var Y0 = ymd(year, 1, 1), Y1 = ymd(year, 12, 31);
    var inYear = function (t) { return t === null || (t >= Y0 && t <= Y1); };

    // --- company data
    var cj = company ? company.json : {};
    var cegnev = cj.cegnev || opts.cegnev || '';
    var cegId = opts.cegId || null;
    if (!cegId) CEGEK.forEach(function (c) { if (fold(c.cegnev) === fold(cegnev)) cegId = c.azonosito; });
    if (!cegId) {
      var pm = String((docs[0] && docs[0].root) || '').match(/(\d{2})_/);
      if (pm) cegId = pm[1];
    }

    // --- scanned documents
    docs.forEach(function (d) {
      if (d.type === 'image') {
        var k = classify(d);
        if (k !== 'ignore') {
          ctx.flag('SZKENNELT_DOKUMENTUM', baseName(d.path) + ': csak képként érhető el – OCR-rel feldolgozva' + (d.fuelGroup ? ' (' + (d.fuelGroup.paths || []).length + ' oldalas kivonat része, soronkénti menny. × egységár ≈ összeg ellenőrzéssel)' : (d.fuelRows ? ' (' + d.fuelRows.length + ' tranzakció, soronkénti menny. × egységár ≈ összeg ellenőrzéssel)' : '')) + '.', d.path);
          if (!d.fuelRows && !d.ocr) ctx.warn.push(baseName(d.path) + ': OCR még nem futott – a dokumentum adatai hiányoznak.');
        }
      }
    });

    // --- utilities
    function utilityList(kind) { return (byKind[kind] || []).filter(function (d) { return d.type === 'pdf' || d.ocr; }).map(function (d) { return parseUtility(d, kind); }); }
    ctx.t('E01', 'Σ számlák "elszámolt fogyasztás" (kWh), tárgyévre időarányosítva, helyesbítő számlák a helyesbített mennyiséggel, hiányzó hónap mérőállásokból pótolva; / 1000');
    var el = processUtilities(ctx, utilityList('electricity'), 'electricity', year, 'E01', answers, questions);
    E.E01 = el.total / 1000;
    ctx.t('E03', 'Σ földgázszámlák elszámolt energiája (kWh; MJ/3,6; m³×hőérték/3,6), időarányosítva, helyesbítéssel; / 1000');
    var gas = processUtilities(ctx, utilityList('gas'), 'gas', year, 'E03', answers, questions);
    E.E03 = gas.total / 1000;
    ctx.t('E04', 'Σ távhőszámlák (GJ × 277,78 kWh/GJ; kWh), időarányosítva; / 1000');
    var heat = processUtilities(ctx, utilityList('heat'), 'heat', year, 'E04', answers, questions);
    E.E04 = heat.total / 1000;
    ctx.t('V01', 'Σ víziközmű-számlák vízfogyasztása (m³), időarányosítva');
    var water = processUtilities(ctx, utilityList('water'), 'water', year, 'V01', answers, questions);
    E.V01 = water.total;

    // green certificates as separate documents
    var greenKWh = el.green;
    (byKind.green_cert || []).forEach(function (d) {
      var lines = docLines(d);
      var q = findLabeled(lines, /megújuló|származási garancia|mennyiség|igazolt/i, 'kWh|MWh');
      if (q) {
        var v = toKWh(q.value, q.unit);
        greenKWh += v;
        ctx.item('E09', d.path, loc(q), v, 'kWh', 'származási garanciával igazolt megújuló villamos energia');
      }
    });

    // --- solar
    ctx.t('E02', 'Σ havi "helyben felhasznált" napelemes energia (kWh) / 1000; a hálózatba betáplált rész nem számít');
    var solarKWh = 0;
    (byKind.solar || []).forEach(function (s) {
      var h = xlsxHeader(s.rows, function (c) { return c.some(function (x) { return /helyben felhasznált|betáplált|megtermelt/.test(x); }); });
      var hdr = s.rows[h];
      var cSelf = findCol(hdr, /helyben|saját felhaszn/), cFeed = findCol(hdr, /betáplált/), cProd = findCol(hdr, /megtermelt|termelés|termelt/);
      var series = { self: [], feed: [], prod: [] };
      tableRows(s.rows, h).forEach(function (tr) {
        var label = String(tr.r[0]);
        if (/összesen|total/i.test(label)) return;
        var self = cSelf >= 0 ? num(tr.r[cSelf]) : null;
        var feed = cFeed >= 0 ? num(tr.r[cFeed]) : null;
        var prod = cProd >= 0 ? num(tr.r[cProd]) : null;
        if (self === null && prod !== null && feed !== null) self = prod - feed;
        if (self === null) return;
        solarKWh += self;
        ctx.item('E02', s.doc.path, s.sheet + ' munkalap, ' + tr.rowNo + '. sor (' + label + '), "' + (hdr[cSelf] || 'termelt − betáplált') + '"', self, 'kWh');
        series.self.push({ v: self, file: s.doc.path, label: label + ' helyben felhasznált' });
        if (feed !== null) series.feed.push({ v: feed, file: s.doc.path, label: label + ' betáplált' });
        if (prod !== null) series.prod.push({ v: prod, file: s.doc.path, label: label + ' termelt' });
      });
      // production is seasonal, so test the (non-seasonal) feed-in share when production is known
      if (series.prod.length === series.feed.length && series.feed.length) {
        detectOutliers(ctx, series.feed.map(function (f, i) { return { v: series.prod[i].v > 0 ? f.v / series.prod[i].v * 100 : 0, file: f.file, label: f.label + ' (' + fmtNum(f.v, 0) + ' kWh) aránya a termelésből' }; }), 'napelem hálózatba betáplált hányad', '%');
      } else {
        detectOutliers(ctx, series.feed, 'napelem hálózatba betáplált', 'kWh', 3);
        detectOutliers(ctx, series.self, 'napelem helyben felhasznált', 'kWh', 3);
      }
    });
    E.E02 = solarKWh / 1000;

    // --- fleet
    var fleet = {};
    (byKind.fleet || []).forEach(function (s) {
      var h = xlsxHeader(s.rows, function (c) { return c.some(function (x) { return /rendszám/.test(x); }); });
      var cP = findCol(s.rows[h], /rendszám/);
      tableRows(s.rows, h).forEach(function (tr) {
        var p = String(tr.r[cP] || '').trim().toUpperCase();
        if (p) fleet[p.replace(/\s+/g, '-')] = { file: s.doc.path, row: tr.rowNo };
      });
    });

    // --- fuel
    ctx.t('E05', 'Σ üzemanyagkártya "Gázolaj" tételek (liter) × 10,0 kWh/l / 1000');
    ctx.t('E06', 'Σ üzemanyagkártya "Benzin" tételek (liter) × 9,1 kWh/l / 1000');
    ctx.t('E07', 'PB-gáz: palack db × 11,5 kg × 12,8 kWh/kg; LPG liter × 6,9 kWh/l; / 1000');
    var fuelL = { gazolaj: 0, benzin: 0, lpg_l: 0, lpg_kg: 0 };
    var nonFuel = [];
    var foreignPlates = {};
    var monthlyFuel = {};
    var unknownProd = {};
    // scanned statements may arrive as one Doc per page sharing Doc.fuelGroup: dedupe rows within a group
    var groups = {};
    (byKind.fuel || []).forEach(function (d) {
      var rows = parseFuelDoc(d);
      if (!rows.length && !d.fuelGroup) ctx.warn.push(baseName(d.path) + ': nem található tranzakciós sor.');
      if (d.fuelGroup) {
        var gk = (d.fuelGroup.paths || [d.path]).slice().sort().join('|');
        var grp = groups[gk] = groups[gk] || { g: d.fuelGroup, seen: {}, rows: 0, total: 0, files: {}, dup: 0 };
        grp.files[d.path] = true;
        rows = rows.filter(function (r) {
          var key = [r.date, r.plate, r.product, r.qty, r.total].join('|') + (r.page !== undefined && r.page !== null ? '|' + r.page + '|' + (r.line || '') : '');
          if (grp.seen[key]) { grp.dup++; return false; }
          grp.seen[key] = true; grp.rows++; grp.total += r.total || 0;
          return true;
        });
      }
      rows.forEach(function (r) {
        if (!inYear(r.date)) { ctx.warn.push(baseName(r.file) + ': tárgyéven kívüli tranzakció kihagyva (' + dstr(r.date) + ').'); return; }
        var pk = productKind(r.product, r.unit, answers);
        if (pk === 'ismeretlen') {
          var pname = String(r.product || '').trim(), qt = 'TERMEK:' + pname;
          if (!unknownProd[qt]) {
            unknownProd[qt] = { n: 0, qty: 0 };
            questions.push({ id: qt, kerdes: 'Az üzemanyagkártyán ismeretlen termék szerepel: "' + pname + '" (' + r.unit + '). Mi ez? (gázolaj / benzin / lpg / nem üzemanyag)', tipus: 'szoveg', mezok: ['E05', 'E06', 'E07', 'G01'], kotelezo: true, ok: 'A terméknév alapján nem dönthető el, hogy üzemanyag-e és melyik fajta.' });
          }
          unknownProd[qt].n++; unknownProd[qt].qty += r.qty || 0;
          ctx.warn.push(baseName(r.file) + ': ismeretlen termék ("' + pname + '"), válaszig KIHAGYVA (' + qt + '): ' + r.hely);
          return;
        }
        if (pk === 'nem_uzemanyag') { nonFuel.push(r); return; }
        var field = pk === 'gazolaj' ? 'E05' : pk === 'benzin' ? 'E06' : 'E07';
        fuelL[pk] += r.qty;
        var ocrNote = r.ocr ? 'OCR (szkennelt kép)' + (r.corrected ? ', felhasználó által javítva/jóváhagyva' : '') + (r.checksumOk ? ', menny. × egységár ≈ összeg ellenőrizve' : ', ELLENŐRZÉS SIKERTELEN – kézi ellenőrzés javasolt') + (r.raw ? '; OCR nyers: "' + r.raw + '"' : '') : '';
        if (r.ocr && !r.checksumOk && !r.corrected) ctx.warn.push(baseName(r.file) + ': OCR-sor nem egyezik (menny. × egységár ≠ összeg): ' + r.hely);
        ctx.item(field, r.file, r.hely, r.qty, pk === 'lpg_kg' ? 'kg' : 'l', ocrNote || undefined);
        if (r.plate && Object.keys(fleet).length && !fleet[r.plate]) {
          (foreignPlates[r.plate] = foreignPlates[r.plate] || { n: 0, qty: 0, file: r.file, last: r.date }).n++;
          foreignPlates[r.plate].qty += r.qty;
          if (r.date > foreignPlates[r.plate].last) foreignPlates[r.plate].last = r.date;
        }
        if (r.date !== null) {
          var mk = pk + '|' + new Date(r.date).getUTCMonth();
          monthlyFuel[mk] = (monthlyFuel[mk] || 0) + r.qty;
        }
      });
    });
    Object.keys(groups).forEach(function (gk) {
      var grp = groups[gk], hd = grp.g.header || {};
      var names = (grp.g.paths || Object.keys(grp.files)).map(baseName).join(', ');
      var expTotal = num(hd.vegosszeg), expN = num(hd.tranzakciokSzama);
      if (grp.dup) ctx.warn.push(names + ': ' + grp.dup + ' ismétlődő OCR-sor kiszűrve (több oldalon is szerepelt).');
      if (expTotal !== null && Math.abs(grp.total - expTotal) > 5) ctx.warn.push(names + ': a beolvasott sorok összege (' + fmtNum(grp.total, 0) + ' Ft) eltér a kivonat végösszegétől (' + fmtNum(expTotal, 0) + ' Ft), eltérés ' + fmtNum(grp.total - expTotal, 0) + ' Ft – ellenőrizze az OCR-sorokat.');
      if (expN !== null && grp.rows !== expN) ctx.warn.push(names + ': ' + grp.rows + ' tranzakció beolvasva, a kivonat fejléce szerint ' + expN + ' – ellenőrizze a hiányzó/fölösleges sorokat.');
    });
    if (nonFuel.length) {
      var kinds = {};
      nonFuel.forEach(function (r) { kinds[r.product] = (kinds[r.product] || 0) + 1; });
      ctx.flag('NEM_UZEMANYAG_TETEL', nonFuel.length + ' nem üzemanyag tétel az üzemanyag-kivonatokon (' + Object.keys(kinds).map(function (k) { return k + ': ' + kinds[k]; }).join(', ') + ') – kihagyva.', nonFuel[0].file);
      nonFuel.forEach(function (r) { ctx.item('E05', r.file, r.hely, 0, r.unit, 'nem üzemanyag (' + r.product + ') – nem számít bele'); });
    }
    Object.keys(foreignPlates).forEach(function (p) {
      var fp = foreignPlates[p];
      ctx.flag('FLOTTA_VALTOZAS', p + ': tankolt a cégkártyával (' + fp.n + ' tranzakció, ' + fmtNum(fp.qty, 2) + ' l, utolsó ' + dstr(fp.last) + '), de nincs az év végi flottalistán – év közben megszűnt/eladott jármű; az üzemanyaga beleszámít.', fp.file);
      questions.push({ id: 'FLOTTA:' + p, kerdes: 'A(z) ' + p + ' rendszámú jármű tankolt a cégkártyával, de nincs a 12.31-i flottalistán. Mi történt vele (eladták, selejtezték, bérelt)? Az üzemanyaga a cég Scope 1 kibocsátásába beleszámít.', tipus: 'szoveg', mezok: ['E05', 'E06', 'G01'], kotelezo: false, ok: 'Flottaváltozás dokumentálása (forráskövethetőség).' });
    });
    ['gazolaj', 'benzin'].forEach(function (pk) {
      var seq = [];
      for (var mi = 0; mi < 12; mi++) if (monthlyFuel[pk + '|' + mi] !== undefined) seq.push({ v: monthlyFuel[pk + '|' + mi], file: null, label: (mi + 1) + '. hónap, ' + FUEL_HU[pk] });
      if (seq.length >= 6) {
        var med = seq.map(function (x) { return x.v; }).sort(function (a, b) { return a - b; })[Math.floor(seq.length / 2)];
        seq.forEach(function (x) { if (x.v > med * 3 || x.v < med / 3) ctx.flag('KIUGRO_ERTEK', 'üzemanyag kiugró havi érték: ' + x.label + ' = ' + fmtNum(x.v, 2) + ' l (medián ' + fmtNum(med, 2) + ' l).', null); });
      }
    });
    // LPG invoices
    (byKind.lpg || []).forEach(function (d) {
      parseLpgDoc(d).forEach(function (it) {
        var share = 1, note = '';
        if (it.period && it.period.start !== null) {
          var tot = days(it.period.start, it.period.end);
          var os = Math.max(it.period.start, Y0), oe = Math.min(it.period.end, Y1);
          var ov = oe >= os ? days(os, oe) : 0;
          share = ov / tot;
          if (ov > 0 && ov < tot) { ctx.flag('IDOSZAK_ATNYULIK', baseName(d.path) + ': a teljesítési időszak átnyúlik a tárgyéven; ' + ov + '/' + tot + ' nap számít.', d.path); note = 'időarányosítás ' + ov + '/' + tot + ' nap'; }
        }
        if (it.bottles) ctx.flag('MERTEKEGYSEG_DARAB_KG', baseName(d.path) + ': PB-gáz darabszámban (palack) számlázva – ' + it.src + '.', d.path);
        fuelL[it.kind] += it.qty * share;
        ctx.item('E07', d.path, it.hely, it.qty * share, it.kind === 'lpg_kg' ? 'kg' : 'l', [it.src, note].filter(Boolean).join('; '));
      });
    });
    E.E05 = fuelL.gazolaj * FACTORS.gazolaj.kwh / 1000;
    E.E06 = fuelL.benzin * FACTORS.benzin.kwh / 1000;
    E.E07 = (fuelL.lpg_l * FACTORS.lpg_l.kwh + fuelL.lpg_kg * FACTORS.lpg_kg.kwh) / 1000;
    ctx.t('E05').keplet += ' = ' + fmtNum(fuelL.gazolaj, 2) + ' l × 10,0 / 1000';
    ctx.t('E06').keplet += ' = ' + fmtNum(fuelL.benzin, 2) + ' l × 9,1 / 1000';
    ctx.t('E07').keplet += ' = (' + fmtNum(fuelL.lpg_kg, 2) + ' kg × 12,8 + ' + fmtNum(fuelL.lpg_l, 2) + ' l × 6,9) / 1000';

    // --- energy totals
    E.E08 = E.E01 + E.E02 + E.E03 + E.E04 + E.E05 + E.E06 + E.E07;
    E.E09 = E.E02 + greenKWh / 1000;
    E.E10 = E.E08 - E.E09;
    E.E11 = E.E08 > 0 ? E.E09 / E.E08 * 100 : 0;
    ctx.t('E08', 'E01 + E02 + E03 + E04 + E05 + E06 + E07');
    ['E01', 'E02', 'E03', 'E04', 'E05', 'E06', 'E07'].forEach(function (f) { ctx.item('E08', null, f, E[f], 'MWh'); });
    ctx.t('E09', 'E02 (saját napelem, helyben felhasznált) + származási garanciával igazolt zöldáram');
    ctx.item('E09', null, 'E02', E.E02, 'MWh');
    ctx.t('E10', 'E08 − E09'); ctx.item('E10', null, 'E08', E.E08, 'MWh'); ctx.item('E10', null, 'E09', E.E09, 'MWh');
    ctx.t('E11', 'E09 / E08 × 100');

    // --- GHG
    var s1 = {
      foldgaz: gas.total * FACTORS.foldgaz.kgco2e,
      gazolaj: fuelL.gazolaj * FACTORS.gazolaj.kgco2e,
      benzin: fuelL.benzin * FACTORS.benzin.kgco2e,
      lpg_l: fuelL.lpg_l * FACTORS.lpg_l.kgco2e,
      lpg_kg: fuelL.lpg_kg * FACTORS.lpg_kg.kgco2e
    };
    E.G01 = (s1.foldgaz + s1.gazolaj + s1.benzin + s1.lpg_l + s1.lpg_kg) / 1000;
    ctx.t('G01', '(földgáz kWh × 0,202 + gázolaj l × 2,66 + benzin l × 2,31 + LPG l × 1,61 + PB kg × 2,94) / 1000');
    ctx.item('G01', null, 'földgáz ' + fmtNum(gas.total) + ' kWh × 0,202', s1.foldgaz / 1000, 'tCO2e');
    ctx.item('G01', null, 'gázolaj ' + fmtNum(fuelL.gazolaj, 2) + ' l × 2,66', s1.gazolaj / 1000, 'tCO2e');
    ctx.item('G01', null, 'benzin ' + fmtNum(fuelL.benzin, 2) + ' l × 2,31', s1.benzin / 1000, 'tCO2e');
    if (fuelL.lpg_l) ctx.item('G01', null, 'LPG ' + fmtNum(fuelL.lpg_l, 2) + ' l × 1,61', s1.lpg_l / 1000, 'tCO2e');
    if (fuelL.lpg_kg) ctx.item('G01', null, 'PB-gáz ' + fmtNum(fuelL.lpg_kg, 2) + ' kg × 2,94', s1.lpg_kg / 1000, 'tCO2e');
    E.G02 = (el.total * FACTORS.villamos_halozat.kgco2e + heat.total * FACTORS.tavho.kgco2e) / 1000;
    ctx.t('G02', '(hálózati villamos energia kWh × 0,23 + távhő kWh × 0,18) / 1000 – helyalapú, a zöldáram nem csökkenti');
    ctx.item('G02', null, 'villamos energia ' + fmtNum(el.total) + ' kWh × 0,23', el.total * 0.23 / 1000, 'tCO2e');
    if (heat.total) ctx.item('G02', null, 'távhő ' + fmtNum(heat.total) + ' kWh × 0,18', heat.total * 0.18 / 1000, 'tCO2e');
    E.G03 = E.G01 + E.G02;
    ctx.t('G03', 'G01 + G02');
    var rev = num(cj.netto_arbevetel_mft);
    if (rev === null) {
      var ra = num(answers.ARBEVETEL);
      questions.push({ id: 'ARBEVETEL', kerdes: 'Mekkora volt a cég 2025. évi nettó árbevétele (millió Ft)?', tipus: 'szam', mezok: ['G04'], kotelezo: true, ok: 'A cégadatokban nincs nettó árbevétel; az ÜHG-intenzitáshoz kell.', valasz: ra === null ? undefined : ra });
      rev = ra;
    }
    E.G04 = rev ? E.G03 / rev : 0;
    ctx.t('G04', 'G03 / nettó árbevétel (millió Ft)');
    ctx.item('G04', company ? company.path : 'válasz', 'netto_arbevetel_mft', rev, 'millió Ft');

    // --- site
    var sites = Array.isArray(cj.telephelyek) ? cj.telephelyek : [];
    var t01 = sites.length ? sum(sites.map(function (s) { return num(s.osszterulet_m2) || 0; })) : null;
    var t02 = sites.length ? sum(sites.map(function (s) { return num(s.burkolt_beepitett_terulet_m2) || 0; })) : null;
    if (t01 === null) { t01 = num(answers.T01); questions.push({ id: 'T01', kerdes: 'Mekkora a telephely(ek) összterülete (m²)?', tipus: 'szam', mezok: ['T01'], kotelezo: true, ok: 'Nincs a cégadatokban.', valasz: t01 === null ? undefined : t01 }); }
    if (t02 === null) { t02 = num(answers.T02); questions.push({ id: 'T02', kerdes: 'Mennyi ebből a beépített vagy burkolt terület (m²)?', tipus: 'szam', mezok: ['T02'], kotelezo: true, ok: 'Nincs a cégadatokban.', valasz: t02 === null ? undefined : t02 }); }
    E.T01 = t01 || 0; E.T02 = t02 || 0;
    ctx.t('T01', 'Σ telephelyek összterülete'); ctx.t('T02', 'Σ telephelyek beépített/burkolt területe');
    sites.forEach(function (s, i) {
      ctx.item('T01', company.path, 'telephelyek[' + i + '].osszterulet_m2 (' + (s.cim || '') + ')', num(s.osszterulet_m2), 'm²');
      ctx.item('T02', company.path, 'telephelyek[' + i + '].burkolt_beepitett_terulet_m2', num(s.burkolt_beepitett_terulet_m2), 'm²');
    });

    // --- waste
    var W = { H01: 0, H02: 0, H03: 0, H04: 0, H05: 0, H06: 0 };
    ctx.t('H01', 'Σ átadási igazolások mennyisége tonnában (kg / 1000)');
    ctx.t('H02', 'Σ csillagos (*) hulladékkódú tételek'); ctx.t('H03', 'H01 − H02');
    ctx.t('H04', 'Σ R2–R11 kezelési kódú tételek'); ctx.t('H05', 'Σ R1 kezelési kódú tételek'); ctx.t('H06', 'Σ D kezelési kódú tételek');
    var tonnaRows = 0;
    (byKind.waste || []).forEach(function (s) {
      var h = xlsxHeader(s.rows, function (c) { return c.some(function (x) { return /hulladékkód|hulladek ?kod|\bhak\b|ewc/.test(x); }); });
      var hdr = s.rows[h];
      var cCode = findCol(hdr, /hulladékkód|hak|ewc/), cQty = findCol(hdr, /mennyiség/), cUnit = findCol(hdr, /mértékegység|egység/),
        cHaz = findCol(hdr, /veszélyes/), cTreat = findCol(hdr, /kezelési kód|kezelés kód|r\/d/), cDate = findCol(hdr, /dátum/), cId = findCol(hdr, /igazolás/), cName = findCol(hdr, /megnevezés/);
      tableRows(s.rows, h).forEach(function (tr) {
        var r = tr.r;
        var q = num(r[cQty]);
        if (q === null) return;
        var d = cDate >= 0 ? parseDate(r[cDate]) : null;
        if (!inYear(d)) return;
        var u = fold(cUnit >= 0 ? r[cUnit] : 'kg').trim();
        var hdrUnit = fold(hdr[cQty]);
        if (cUnit < 0 && /\(t\)|tonna/.test(hdrUnit)) u = 't';
        var t;
        if (/^(t|tonna|to)$/.test(u)) { t = q; tonnaRows++; }
        else if (/^g$/.test(u)) t = q / 1e6;
        else t = q / 1000;
        var code = String(cCode >= 0 ? r[cCode] : '');
        var haz = code.indexOf('*') >= 0 || (cCode < 0 && cHaz >= 0 && yes(r[cHaz]));
        var treat = String(cTreat >= 0 ? r[cTreat] : '').toUpperCase().replace(/\s/g, '');
        var hely = s.sheet + ' munkalap ' + tr.rowNo + '. sor' + (cId >= 0 ? ' (' + r[cId] + ')' : '') + ': ' + code + ' ' + (cName >= 0 ? r[cName] : '') + ', ' + r[cQty] + ' ' + (cUnit >= 0 ? r[cUnit] : '') + ', ' + treat;
        W.H01 += t; ctx.item('H01', s.doc.path, hely, t, 't', /^(t|tonna)$/.test(u) ? 'tonnában megadva' : undefined);
        if (haz) { W.H02 += t; ctx.item('H02', s.doc.path, hely, t, 't'); } else W.H03 += t;
        var rm = treat.match(/^R(\d{1,2})/), dm = /^D\d/.test(treat);
        if (rm) {
          var rn = +rm[1];
          if (rn === 1) { W.H05 += t; ctx.item('H05', s.doc.path, hely, t, 't'); }
          else if (rn >= 2 && rn <= 11) { W.H04 += t; ctx.item('H04', s.doc.path, hely, t, 't'); }
          else ctx.warn.push('Hulladék ' + hely + ': R' + rn + ' kód – csak az összesbe számít.');
        } else if (dm) { W.H06 += t; ctx.item('H06', s.doc.path, hely, t, 't'); }
      });
    });
    if (tonnaRows) ctx.flag('MERTEKEGYSEG_TONNA', tonnaRows + ' hulladéktétel tonnában megadva (a többi kg) – egységesen tonnára váltva.', (byKind.waste || [])[0] ? byKind.waste[0].doc.path : null);
    Object.keys(W).forEach(function (k) { E[k] = W[k]; });
    E.H07 = W.H01 > 0 ? W.H04 / W.H01 * 100 : 0;
    ctx.t('H07', 'H04 / H01 × 100');

    // --- HR
    computeHR(ctx, byKind, E, year, inYear, answers, questions);

    // --- owner answers
    QUESTIONS.forEach(function (q) {
      var v = normAnswer(q, answers[q.id]);
      var qq = Object.assign({}, q, { kotelezo: true, ok: 'Dokumentumból nem állapítható meg – a tulajdonos válasza kell.' });
      if (v !== undefined) qq.valasz = v;
      questions.push(qq);
      var f = q.mezok[0];
      E[f] = v !== undefined ? v : (q.tipus === 'igen_nem' ? false : 0);
      ctx.t(f, 'tulajdonosi válasz');
      ctx.item(f, null, 'kérdés ' + q.id + ': ' + q.kerdes, v !== undefined ? v : null, '', v === undefined ? 'MÉG NINCS VÁLASZ' : undefined);
    });

    // --- sources summary
    var fieldsFrom = {
      E01: 'villamos', E03: 'földgáz', E04: 'távhő', V01: 'víz', E05: 'üzemanyag', E06: 'üzemanyag', E07: 'PB/LPG', E02: 'napelem',
      H01: 'hulladék', M01: 'HR'
    };
    FIELDS.forEach(function (f) {
      var tr = ctx.trace[f.id];
      if (!tr) { ctx.trace[f.id] = { keplet: '', tetelek: [] }; tr = ctx.trace[f.id]; }
      var files = {};
      tr.tetelek.forEach(function (it) { if (it.fajl) String(it.fajl).split(' + ').forEach(function (x) { if (x) files[x] = (files[x] || 0) + 1; }); });
      var fl = Object.keys(files);
      var src;
      if (!fl.length) src = tr.keplet || (fieldsFrom[f.id] || '');
      else if (fl.length === 1) src = fl[0] + ' – ' + (tr.tetelek[0].hely || '').slice(0, 160);
      else {
        var dirs = {}; fl.forEach(function (x) { var dd = x.split('/').slice(0, -1).join('/'); dirs[dd] = (dirs[dd] || 0) + 1; });
        src = Object.keys(dirs).map(function (dd) { return (dd ? dd + '/' : '') + '* (' + dirs[dd] + ' fájl)'; }).join(', ') + ' – ' + tr.keplet;
      }
      ctx.forrasok[f.id] = src;
    });

    // --- assemble
    var ertekek = {};
    FIELDS.forEach(function (f) {
      var v = E[f.id];
      if (f.tipus === 'logikai') ertekek[f.id] = !!v;
      else ertekek[f.id] = (typeof v === 'number' && isFinite(v)) ? v : 0;
    });
    var anomaliak = ANOMALY_CODES.filter(function (c) { return ctx.anom[c]; });
    var hianyzo = questions.filter(function (q) { return q.kotelezo && (q.valasz === undefined || q.valasz === null) && !(answers[q.id] !== undefined && answers[q.id] !== null && answers[q.id] !== ''); }).map(function (q) { return q.id; });
    questions.forEach(function (q) { if (q.valasz === undefined && answers[q.id] !== undefined) q.valasz = answers[q.id]; });
    return {
      cegId: cegId, cegnev: cegnev, targyev: year,
      ertekek: ertekek,
      anomaliak: anomaliak,
      anomaliaReszletek: ctx.anomList,
      forrasok: ctx.forrasok,
      trace: ctx.trace,
      kerdesek: questions,
      hianyzoValaszok: hianyzo,
      figyelmeztetesek: ctx.warn
    };
  }

  function computeHR(ctx, byKind, E, year, inYear, answers, questions) {
    var Y0 = ymd(year, 1, 1), Y1 = ymd(year, 12, 31);
    var emps = [];
    (byKind.hr || []).forEach(function (s) {
      var h = xlsxHeader(s.rows, function (c) { return c.some(function (x) { return /belépés|törzsszám/.test(x); }); });
      var hdr = s.rows[h];
      var C = {
        id: findCol(hdr, /törzsszám|azonosító/), sex: findCol(hdr, /^nem$|^neme|nem \(/), entry: findCol(hdr, /belépés/), exit: findCol(hdr, /kilépés/),
        contract: findCol(hdr, /szerződés(?!.*kollektív)|munkaszerződés/), hours: findCol(hdr, /heti.*óra|munkaóra/), wage: findCol(hdr, /alapbér|bruttó bér|havi bér/),
        training: findCol(hdr, /képzés/), coll: findCol(hdr, /kollektív/)
      };
      if (C.contract === C.coll) C.contract = findCol(hdr, /^munkaszerződés|határozott/);
      tableRows(s.rows, h).forEach(function (tr) {
        var r = tr.r;
        if (C.id >= 0 && !String(r[C.id]).trim()) return;
        if (r.some(function (c) { return typeof c === 'string' && /fiktív mintaadat|mkik ai hackat/i.test(c); }) && parseDate(r[C.entry]) === null && num(r[C.wage]) === null) return;
        emps.push({
          file: s.doc.path, sheet: s.sheet, rowNo: tr.rowNo, id: String(r[C.id]),
          male: /^(f|ferfi|ffi|male|man|m)\b/.test(fold(r[C.sex]).trim()), female: /^(n|no|noi|female|woman|w)\b/.test(fold(r[C.sex]).trim()),
          entry: parseDate(r[C.entry]), exit: C.exit >= 0 ? parseDate(r[C.exit]) : null, sexRaw: r[C.sex],
          indefinite: /határozatlan/i.test(String(r[C.contract])), fixed: /határozott(?!lan)/i.test(String(r[C.contract])),
          hours: num(r[C.hours]), wage: num(r[C.wage]), training: num(r[C.training]) || 0, coll: C.coll >= 0 ? yes(r[C.coll]) : false
        });
      });
    });
    var hely = function (e) { return e.sheet + ' munkalap ' + e.rowNo + '. sor (' + e.id + ')'; };
    emps.forEach(function (e) {
      var sx = String(r0(e)).trim();
      if (!e.male && !e.female) ctx.warn.push('HR ' + e.sheet + ' ' + e.rowNo + '. sor (' + e.id + '): a nem nem értelmezhető ("' + sx + '") – sem férfi, sem nő oszlopba nem számít. Ellenőrizendő!');
      if (e.entry === null) ctx.warn.push('HR ' + e.sheet + ' ' + e.rowNo + '. sor (' + e.id + '): nincs értelmezhető belépési dátum – 01.01. előtti belépőként kezelve.');
    });
    function r0(e) { return e.sexRaw; }
    // exit dated exactly 12.31: employed on 12.31 (M01) and by default NOT a 2025 leaver (exit effective 2026) – owner may override
    var lastDay = emps.filter(function (e) { return e.exit !== null && e.exit === Y1; });
    var qLD = 'KILEPES_1231', aLD;
    if (lastDay.length) {
      aLD = normAnswer({ tipus: 'igen_nem' }, answers[qLD]);
      questions.push({ id: qLD, kerdes: lastDay.map(function (e) { return e.id; }).join(', ') + ': a kilépés dátuma ' + dstr(Y1) + '. Számítson-e 2025-ös kilépőnek (M09, és ne legyen a 12.31-i létszámban)?', tipus: 'igen_nem', mezok: ['M01', 'M09', 'M10'], kotelezo: false, alapertelmezett: false, ok: 'A 12.31-i kilépés értelmezése nem egyértelmű; alapértelmezés: 12.31-én még munkaviszonyban áll, a kilépés 2026-ban hatályos.', valasz: aLD });
      ctx.warn.push(lastDay.length + ' munkavállaló kilépési dátuma ' + dstr(Y1) + ' (' + lastDay.map(function (e) { return e.id; }).join(', ') + ') – ' + (aLD ? 'a válasz szerint 2025-ös kilépőként' : 'alapértelmezésben a 12.31-i létszámban, NEM kilépőként') + ' számolva (' + qLD + ').');
    }
    var exitLimit = aLD ? Y1 : Y1 - DAY; // endStaff: exit > exitLimit; leavers: exit <= exitLimit
    var endStaff = emps.filter(function (e) { return (e.entry === null || e.entry <= Y1) && (e.exit === null || e.exit > exitLimit); });
    var leavers = emps.filter(function (e) { return e.exit !== null && e.exit >= Y0 && e.exit <= exitLimit; });
    var opening = emps.filter(function (e) { return (e.entry === null || e.entry <= Y0) && (e.exit === null || e.exit >= Y0); });
    E.M01 = endStaff.length;
    E.M02 = endStaff.filter(function (e) { return e.male; }).length;
    E.M03 = endStaff.filter(function (e) { return e.female; }).length;
    E.M04 = E.M01 ? E.M03 / E.M01 * 100 : 0;
    E.M05 = endStaff.filter(function (e) { return e.indefinite; }).length;
    E.M06 = endStaff.filter(function (e) { return e.fixed; }).length;
    E.M07 = endStaff.filter(function (e) { return e.hours === null || e.hours >= 40; }).length;
    E.M08 = endStaff.filter(function (e) { return e.hours !== null && e.hours < 40; }).length;
    E.M09 = leavers.length;
    var avgHead = (opening.length + endStaff.length) / 2;
    E.M10 = avgHead ? leavers.length / avgHead * 100 : 0;
    ctx.t('M01', 'munkavállalói sorok kilépési dátum nélkül (12.31-én munkaviszonyban)');
    endStaff.forEach(function (e) { ctx.item('M01', e.file, hely(e), 1, 'fő', e.male ? 'férfi' : 'nő'); });
    ctx.t('M02', 'M01 sorai közül nem = férfi'); ctx.t('M03', 'M01 sorai közül nem = nő'); ctx.t('M04', 'M03 / M01 × 100');
    ctx.t('M05', 'M01 sorai: határozatlan'); ctx.t('M06', 'M01 sorai: határozott');
    ctx.t('M07', 'M01 sorai: heti munkaóra ≥ 40'); ctx.t('M08', 'M01 sorai: heti munkaóra < 40');
    endStaff.forEach(function (e) {
      ctx.item(e.male ? 'M02' : 'M03', e.file, hely(e), 1, 'fő');
      if (e.indefinite) ctx.item('M05', e.file, hely(e), 1, 'fő'); else if (e.fixed) ctx.item('M06', e.file, hely(e), 1, 'fő');
      ctx.item(e.hours !== null && e.hours < 40 ? 'M08' : 'M07', e.file, hely(e), e.hours, 'óra/hét');
    });
    ctx.t('M09', 'sorok, amelyek kilépési dátuma a tárgyévre esik');
    leavers.forEach(function (e) { ctx.item('M09', e.file, hely(e), 1, 'fő', 'kilépés ' + dstr(e.exit)); });
    ctx.t('M10', 'M09 / ((nyitó létszám 01.01. = ' + opening.length + ' + záró létszám 12.31. = ' + endStaff.length + ') / 2) × 100');
    opening.forEach(function (e) { ctx.item('M10', e.file, hely(e), 1, 'fő', 'nyitó létszám (belépés ' + dstr(e.entry) + (e.exit ? ', kilépés ' + dstr(e.exit) : '') + ')'); });

    // wages
    var below = [];
    endStaff.forEach(function (e) {
      if (e.wage === null) { ctx.warn.push('HR ' + hely(e) + ': nincs értelmezhető alapbér – a J01/J02 számításból kimarad. Ellenőrizendő!'); return; }
      var minW = MIN_WAGE * ((e.hours || 40) / 40);
      if (e.wage < minW - 1e-9) below.push(e);
    });
    E.J01 = below.length === 0;
    ctx.t('J01', 'minden év végi munkavállaló alapbére ≥ 290 800 Ft × (heti óra / 40)');
    below.forEach(function (e) {
      ctx.flag('MINIMALBER_ALATT', e.id + ': alapbér ' + fmtNum(e.wage, 0) + ' Ft < ' + fmtNum(MIN_WAGE * ((e.hours || 40) / 40), 0) + ' Ft (minimálbér × ' + (e.hours || 40) + '/40).', e.file);
      ctx.item('J01', e.file, hely(e), e.wage, 'Ft', 'minimálbér alatt (heti ' + e.hours + ' óra)');
    });
    var hourly = function (e) { return e.wage / ((e.hours || 40) * 52 / 12); };
    var men = endStaff.filter(function (e) { return e.male && e.wage !== null; });
    var women = endStaff.filter(function (e) { return e.female && e.wage !== null; });
    var mAvg = men.length ? sum(men.map(hourly)) / men.length : 0;
    var wAvg = women.length ? sum(women.map(hourly)) / women.length : 0;
    E.J02 = mAvg ? (mAvg - wAvg) / mAvg * 100 : 0;
    ctx.t('J02', '(férfi átlagos órabér ' + fmtNum(mAvg, 2) + ' − női átlagos órabér ' + fmtNum(wAvg, 2) + ') / férfi × 100; órabér = alapbér / (heti óra × 52 / 12)');
    endStaff.forEach(function (e) { if (e.wage !== null) ctx.item('J02', e.file, hely(e), hourly(e), 'Ft/óra', (e.male ? 'férfi' : 'nő') + ', alapbér ' + fmtNum(e.wage, 0) + ' Ft, heti ' + e.hours + ' óra'); });
    E.J03 = endStaff.length ? endStaff.filter(function (e) { return e.coll; }).length / endStaff.length * 100 : 0;
    ctx.t('J03', 'kollektív szerződés hatálya alá tartozók / M01 × 100');
    endStaff.forEach(function (e) { if (e.coll) ctx.item('J03', e.file, hely(e), 1, 'fő'); });
    var tr = function (list) { return list.length ? sum(list.map(function (e) { return e.training; })) / list.length : 0; };
    E.J04 = tr(endStaff.filter(function (e) { return e.male; }));
    E.J05 = tr(endStaff.filter(function (e) { return e.female; }));
    E.J06 = tr(endStaff);
    ctx.t('J04', 'férfiak képzési óráinak átlaga (év végi állomány)'); ctx.t('J05', 'nők képzési óráinak átlaga (év végi állomány)'); ctx.t('J06', 'összes képzési óra / M01');
    endStaff.forEach(function (e) { ctx.item(e.male ? 'J04' : 'J05', e.file, hely(e), e.training, 'óra'); ctx.item('J06', e.file, hely(e), e.training, 'óra'); });

    // hours worked
    var hoursTotal = 0;
    ctx.t('S03', 'Σ havi ledolgozott órák (munkaidő-nyilvántartás)');
    (byKind.hours || []).forEach(function (s) {
      var h = xlsxHeader(s.rows, function (c) { return c.some(function (x) { return /ledolgozott órá/.test(x); }); });
      var col = findCol(s.rows[h], /ledolgozott órá/);
      var rows = tableRows(s.rows, h);
      var totalRow = rows.filter(function (t) { return /összesen|egész év|total/i.test(String(t.r[0])); })[0];
      if (totalRow && num(totalRow.r[col]) !== null) { hoursTotal += num(totalRow.r[col]); ctx.item('S03', s.doc.path, s.sheet + ' ' + totalRow.rowNo + '. sor', num(totalRow.r[col]), 'óra'); return; }
      rows.forEach(function (t) { var v = num(t.r[col]); if (v !== null) { hoursTotal += v; ctx.item('S03', s.doc.path, s.sheet + ' munkalap ' + t.rowNo + '. sor (' + t.r[0] + ')', v, 'óra'); } });
    });
    E.S03 = hoursTotal;
    // accidents
    var acc = 0, fatal = 0;
    ctx.t('S01', 'nyilvántartás tételei legalább 1 nap munkaképtelenséggel (a „csak elsősegély” esemény nem baleset)');
    ctx.t('S02', 'halálos kimenetelű balesetek');
    (byKind.accidents || []).forEach(function (s) {
      var h = xlsxHeader(s.rows, function (c) { return c.some(function (x) { return /munkaképtelenség|kiesett nap|táppénzes nap/.test(x); }); });
      var hdr = s.rows[h];
      var cD = findCol(hdr, /munkaképtelenség|kiesett nap|táppénzes nap/), cF = findCol(hdr, /halál/), cDate = findCol(hdr, /dátum/), cDesc = findCol(hdr, /leírás|megnevezés/);
      tableRows(s.rows, h).forEach(function (t) {
        var d = cDate >= 0 ? parseDate(t.r[cDate]) : null;
        if (!inYear(d)) return;
        var dd = num(t.r[cD]) || 0;
        var isFatal = cF >= 0 && yes(t.r[cF]);
        var desc = cDesc >= 0 ? String(t.r[cDesc]) : '';
        var hl = s.sheet + ' munkalap ' + t.rowNo + '. sor: ' + (cDate >= 0 ? t.r[cDate] + ' ' : '') + desc.slice(0, 80) + ' (' + dd + ' nap)';
        if (isFatal) { fatal++; ctx.item('S02', s.doc.path, hl, 1, 'db'); }
        if (dd >= 1 || isFatal) { acc++; ctx.item('S01', s.doc.path, hl, 1, 'db'); }
        else ctx.item('S01', s.doc.path, hl, 0, 'db', 'esemény (elsősegély / 0 nap) – nem munkabaleset');
      });
    });
    E.S01 = acc; E.S02 = fatal;
    E.S04 = hoursTotal ? acc / hoursTotal * 1e6 : 0;
    ctx.t('S04', 'S01 / S03 × 1 000 000');
  }

  // ---------------------------------------------------------------- output
  /** Half-up rounding on the shortest decimal representation (same as Python Decimal(repr(x)).quantize). */
  function roundHalfUp(x, d) {
    if (!isFinite(x)) return x;
    var neg = x < 0; var s = String(Math.abs(x));
    if (/e/i.test(s)) s = Math.abs(x).toFixed(20).replace(/0+$/, '');
    var parts = s.split('.');
    var ip = parts[0], fp = parts[1] || '';
    if (fp.length <= d) return x;
    var keep = ip + fp.slice(0, d);
    var next = +fp.charAt(d);
    var digits = keep.split('').map(Number);
    if (next >= 5) {
      var i = digits.length - 1;
      while (i >= 0) { if (digits[i] === 9) { digits[i] = 0; i--; } else { digits[i]++; break; } }
      if (i < 0) digits.unshift(1);
    }
    var str = digits.join('');
    var res = d > 0 ? str.slice(0, str.length - d) + '.' + str.slice(str.length - d) : str;
    var v = Number(res);
    return neg ? -v : v;
  }

  function roundedValues(result) {
    var out = {};
    FIELDS.forEach(function (f) {
      var v = result.ertekek[f.id];
      if (f.tipus === 'logikai') out[f.id] = !!v;
      else if (f.tipus === 'egesz') out[f.id] = Math.trunc(roundHalfUp(Number(v) || 0, 0));
      else out[f.id] = roundHalfUp(Number(v) || 0, f.tizedes);
      if (Object.is(out[f.id], -0)) out[f.id] = 0;
    });
    return out;
  }

  function toSubmissionJSON(result) {
    return {
      formatum: 'MKIK-ESG-2026',
      ceg: result.cegId || '04',
      ertekek: roundedValues(result),
      anomaliak: result.anomaliak.slice(),
      forrasok: Object.assign({}, result.forrasok)
    };
  }

  function toCSV(result) {
    var v = roundedValues(result);
    var lines = ['#formatum;MKIK-ESG-2026', '#ceg;' + (result.cegId || '04'), 'mezo;ertek'];
    FIELDS.forEach(function (f) {
      var x = v[f.id];
      var s;
      if (f.tipus === 'logikai') s = x ? 'igen' : 'nem';
      else if (f.tipus === 'egesz') s = String(x);
      else s = x.toFixed(f.tizedes).replace('.', ',');
      lines.push(f.id + ';' + s);
    });
    lines.push('#anomaliak;' + result.anomaliak.join(','));
    return lines.join('\n') + '\n';
  }

  return {
    FIELDS: FIELDS,
    CEGEK: CEGEK,
    ANOMALY_CODES: ANOMALY_CODES,
    FACTORS: FACTORS,
    QUESTIONS: QUESTIONS,
    compute: compute,
    toSubmissionJSON: toSubmissionJSON,
    toCSV: toCSV,
    roundHalfUp: roundHalfUp,
    classify: classify,
    parseHu: parseHu,
    _internal: { parseUtility: parseUtility, parseFuelDoc: parseFuelDoc, parseLpgDoc: parseLpgDoc, docLines: docLines }
  };
});
