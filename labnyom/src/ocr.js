/* Lábnyom – offline OCR module. UMD, global `LabnyomOCR`.
 * Browser: tesseract.js-core (simd-lstm wasm) runs in a Blob worker; wasm, core loader and traineddata
 * come from window.LabnyomOCRAssets (vendor/ocr/ocr-assets.js, gzip+base64) – no network, works from file://.
 * Node: only parseFuelStatement / helpers are usable (pure functions).
 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.LabnyomOCR = api;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // ---------------------------------------------------------------- worker body (stringified)
  function workerMain() {
    /* global TesseractCore */
    var Module = null, api = null;
    function post(m, t) { self.postMessage(m, t || []); }
    self.onmessage = function (ev) {
      var msg = ev.data, id = msg.id;
      Promise.resolve().then(function () {
        if (msg.type === 'init') {
          return TesseractCore({
            wasmBinary: msg.wasm,
            print: function () {}, printErr: function () {},
            locateFile: function (f) { return f; }
          }).then(function (M) {
            Module = M;
            var codes = Object.keys(msg.langs);
            codes.forEach(function (c) { M.FS.writeFile('/' + c + '.traineddata', msg.langs[c]); });
            api = new M.TessBaseAPI();
            var st = api.Init(null, msg.langCode || codes.join('+'), 1 /* OEM LSTM_ONLY */);
            if (st === -1) throw new Error('Tesseract Init failed');
            codes.forEach(function (c) { try { M.FS.unlink('/' + c + '.traineddata'); } catch (e) {} });
            return { ok: true };
          });
        }
        if (msg.type === 'setImage') {
          if (!api) throw new Error('OCR not initialised');
          api.Clear();
          Module.FS.writeFile('/input', msg.image);
          if (api.SetImageFile(1, 0) === 1) throw new Error('Error attempting to read image');
          try { Module.FS.unlink('/input'); } catch (e) {}
          return { ok: true };
        }
        if (msg.type === 'pass') {
          var p = msg.params || {};
          Object.keys(p).forEach(function (k) { api.SetVariable(k, String(p[k])); });
          if (msg.rect) api.SetRectangle(msg.rect[0], msg.rect[1], msg.rect[2], msg.rect[3]);
          api.Recognize(null);
          return { tsv: api.GetTSVText(0), confidence: api.MeanTextConf() };
        }
        throw new Error('unknown message ' + msg.type);
      }).then(function (res) { post({ id: id, ok: true, result: res }); },
        function (err) { post({ id: id, ok: false, error: String(err && err.message || err) }); });
    };
  }

  // ---------------------------------------------------------------- asset helpers
  function b64ToBytes(b64) {
    var bin = atob(b64), n = bin.length, out = new Uint8Array(n);
    for (var i = 0; i < n; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  function gunzip(bytes) {
    if (typeof DecompressionStream === 'undefined') return Promise.reject(new Error('DecompressionStream not supported by this browser'));
    var ds = new DecompressionStream('gzip');
    var stream = new Blob([bytes]).stream().pipeThrough(ds);
    return new Response(stream).arrayBuffer().then(function (ab) { return new Uint8Array(ab); });
  }
  function decodeAsset(s) { return gunzip(b64ToBytes(s)); }

  // ---------------------------------------------------------------- state
  var state = { worker: null, ready: null, seq: 0, pending: {}, langCode: 'hun', initMs: null };

  function call(type, payload, transfer) {
    return new Promise(function (resolve, reject) {
      var id = ++state.seq;
      state.pending[id] = { resolve: resolve, reject: reject };
      payload.type = type; payload.id = id;
      state.worker.postMessage(payload, transfer || []);
    });
  }

  function init(opts) {
    opts = opts || {};
    if (state.ready) return state.ready;
    var onProgress = opts.onProgress || function () {};
    var t0 = Date.now();
    var g = (typeof self !== 'undefined' ? self : this);
    var A = opts.assets || g.LabnyomOCRAssets;
    state.ready = (function () {
      if (!A) return Promise.reject(new Error('LabnyomOCRAssets missing (vendor/ocr/ocr-assets.js not inlined)'));
      var langs = opts.langs || Object.keys(A.lang);
      state.langCode = langs.join('+');
      onProgress({ status: 'decoding assets', progress: 0.05 });
      return Promise.all([decodeAsset(A.coreJs), decodeAsset(A.wasm)].concat(langs.map(function (l) { return decodeAsset(A.lang[l]); })))
        .then(function (parts) {
          onProgress({ status: 'starting worker', progress: 0.4 });
          var coreText = new TextDecoder().decode(parts[0]);
          var src = coreText + '\n;(' + workerMain.toString() + ')();\n';
          var url = URL.createObjectURL(new Blob([src], { type: 'text/javascript' }));
          var w = new Worker(url);
          state.worker = w;
          w.onmessage = function (ev) {
            var m = ev.data, p = state.pending[m.id];
            if (!p) return;
            delete state.pending[m.id];
            if (m.ok) p.resolve(m.result); else p.reject(new Error(m.error));
          };
          w.onerror = function (e) {
            var err = new Error('OCR worker error: ' + (e && e.message || 'unknown'));
            Object.keys(state.pending).forEach(function (k) { state.pending[k].reject(err); delete state.pending[k]; });
          };
          var langMap = {}, transfer = [parts[1].buffer];
          langs.forEach(function (l, i) { langMap[l] = parts[2 + i]; transfer.push(parts[2 + i].buffer); });
          onProgress({ status: 'initializing tesseract', progress: 0.6 });
          return call('init', { wasm: parts[1], langs: langMap, langCode: state.langCode }, transfer)
            .then(function () { URL.revokeObjectURL(url); });
        })
        .then(function () { state.initMs = Date.now() - t0; onProgress({ status: 'ready', progress: 1 }); return { initMs: state.initMs }; });
    })();
    state.ready.catch(function () { state.ready = null; });
    return state.ready;
  }

  // ---------------------------------------------------------------- image preprocessing
  // Decode -> grayscale -> upscale -> contrast stretch -> grid-line removal -> PGM bytes (Leptonica reads PNM).
  function toBlob(input) {
    if (typeof Blob !== 'undefined' && input instanceof Blob) return input;
    return new Blob([input]);
  }
  function makeCanvas(w, h) {
    if (typeof OffscreenCanvas !== 'undefined') return new OffscreenCanvas(w, h);
    var c = document.createElement('canvas'); c.width = w; c.height = h; return c;
  }
  // Deterministic across browsers: the browser only decodes the image at native size (no scaling, no
  // smoothing, no colour conversion); grayscale, despeckle, deskew and upscale are done in JS on raw arrays.
  function decodeGray(input) {
    var blob = toBlob(input);
    return createImageBitmap(blob, { colorSpaceConversion: 'none', premultiplyAlpha: 'none', imageOrientation: 'from-image' })
      .catch(function () { return createImageBitmap(blob); })
      .then(function (bmp) {
        var w = bmp.width, h = bmp.height, cv = makeCanvas(w, h), cx = cv.getContext('2d', { willReadFrequently: true });
        cx.imageSmoothingEnabled = false;
        cx.fillStyle = '#fff'; cx.fillRect(0, 0, w, h);
        cx.drawImage(bmp, 0, 0);
        bmp.close && bmp.close();
        var d = cx.getImageData(0, 0, w, h).data, g = new Uint8Array(w * h);
        for (var i = 0, j = 0; i < w * h; i++, j += 4) g[i] = (d[j] * 77 + d[j + 1] * 150 + d[j + 2] * 29 + 128) >> 8;
        return { g: g, w: w, h: h };
      });
  }
  // share of isolated dark pixels (salt & pepper noise indicator)
  function speckleRatio(g, w, h) {
    var iso = 0, dark = 0;
    for (var y = 1; y < h - 1; y++) for (var x = 1; x < w - 1; x++) {
      var i = y * w + x; if (g[i] >= 128) continue; dark++;
      if (g[i - 1] > 170 && g[i + 1] > 170 && g[i - w] > 170 && g[i + w] > 170 && g[i - w - 1] > 170 && g[i - w + 1] > 170 && g[i + w - 1] > 170 && g[i + w + 1] > 170) iso++;
    }
    return { iso: iso / (w * h), isoOfDark: dark ? iso / dark : 0 };
  }
  // median filter that only replaces isolated outliers (keeps thin strokes like commas)
  function despeckle(g, w, h) {
    var out = new Uint8Array(g), v = new Array(9);
    for (var y = 1; y < h - 1; y++) for (var x = 1; x < w - 1; x++) {
      var i = y * w + x, k = 0;
      for (var dy = -1; dy <= 1; dy++) for (var dx = -1; dx <= 1; dx++) v[k++] = g[i + dy * w + dx];
      v.sort(function (a, b) { return a - b; });
      var m = v[4];
      if (Math.abs(g[i] - m) > 60) out[i] = m;
    }
    return out;
  }
  // upscale + rotate through canvas (high-quality smoothing) from the JS gray array
  function canvasRotateScale(g, w, h, scale, angle) {
    var src = makeCanvas(w, h), sx = src.getContext('2d', { willReadFrequently: true }), id = sx.createImageData(w, h), d = id.data;
    for (var i = 0, j = 0; i < w * h; i++, j += 4) { d[j] = d[j + 1] = d[j + 2] = g[i]; d[j + 3] = 255; }
    sx.putImageData(id, 0, 0);
    var W = Math.round(w * scale), H = Math.round(h * scale), cv = makeCanvas(W, H), cx = cv.getContext('2d', { willReadFrequently: true });
    cx.imageSmoothingEnabled = true; cx.imageSmoothingQuality = 'high';
    cx.fillStyle = '#fff'; cx.fillRect(0, 0, W, H);
    if (angle) { cx.translate(W / 2, H / 2); cx.rotate(-angle); cx.translate(-W / 2, -H / 2); }
    cx.drawImage(src, 0, 0, W, H);
    var o = cx.getImageData(0, 0, W, H).data, out = new Uint8Array(W * H);
    for (i = 0, j = 0; i < W * H; i++, j += 4) out[i] = o[j];
    return { g: out, W: W, H: H };
  }
  // Mitchell–Netravali cubic (B = C = 1/3) – what Skia uses for high-quality canvas scaling
  function cub(x) {
    x = Math.abs(x); var B = 1 / 3, C = 1 / 3;
    if (x < 1) return ((12 - 9 * B - 6 * C) * x * x * x + (-18 + 12 * B + 6 * C) * x * x + (6 - 2 * B)) / 6;
    if (x < 2) return ((-B - 6 * C) * x * x * x + (6 * B + 30 * C) * x * x + (-12 * B - 48 * C) * x + (8 * B + 24 * C)) / 6;
    return 0;
  }
  function rotateScale(g, w, h, scale, angle) {
    var W = Math.round(w * scale), H = Math.round(h * scale), out = new Uint8Array(W * H);
    var ca = Math.cos(angle), sa = Math.sin(angle), cx = W / 2, cy = H / 2;
    for (var Y = 0; Y < H; Y++) for (var X = 0; X < W; X++) {
      var dx = X - cx, dy = Y - cy;
      var sx = (ca * dx - sa * dy + cx) / scale - 0.5, sy = (sa * dx + ca * dy + cy) / scale - 0.5;
      var x0 = Math.floor(sx), y0 = Math.floor(sy), fx = sx - x0, fy = sy - y0;
      if (x0 < 1 || y0 < 1 || x0 >= w - 2 || y0 >= h - 2) { out[Y * W + X] = 255; continue; }
      // bicubic (Catmull-Rom, a = -0.5)
      var wx0 = cub(fx + 1), wx1 = cub(fx), wx2 = cub(1 - fx), wx3 = cub(2 - fx);
      var wy0 = cub(fy + 1), wy1 = cub(fy), wy2 = cub(1 - fy), wy3 = cub(2 - fy);
      var i = (y0 - 1) * w + x0 - 1, acc = 0;
      acc += wy0 * (g[i] * wx0 + g[i + 1] * wx1 + g[i + 2] * wx2 + g[i + 3] * wx3); i += w;
      acc += wy1 * (g[i] * wx0 + g[i + 1] * wx1 + g[i + 2] * wx2 + g[i + 3] * wx3); i += w;
      acc += wy2 * (g[i] * wx0 + g[i + 1] * wx1 + g[i + 2] * wx2 + g[i + 3] * wx3); i += w;
      acc += wy3 * (g[i] * wx0 + g[i + 1] * wx1 + g[i + 2] * wx2 + g[i + 3] * wx3);
      out[Y * W + X] = acc < 0 ? 0 : acc > 255 ? 255 : Math.round(acc);
    }
    return { g: out, W: W, H: H };
  }
  function preprocess(input, o) {
    o = o || {};
    return decodeGray(input).then(function (img) {
      var g0 = img.g, w = img.w, h = img.h;
      var noise = speckleRatio(g0, w, h);
      var noisy = o.despeckle === true || (o.despeckle !== false && noise.iso > 0.0015);
      if (noisy) g0 = despeckle(g0, w, h);
      var scale = o.scale || (Math.max(w, h) < 2200 ? 2 : 1);
      var angle = o.deskew === false ? 0 : estimateSkew(g0, w, h);
      var rs = o.resampler === 'js' ? rotateScale(g0, w, h, scale, angle) : canvasRotateScale(g0, w, h, scale, angle), g = rs.g, W = rs.W, H = rs.H, n = W * H, i, k;
      var hist = new Uint32Array(256);
      for (i = 0; i < n; i++) hist[g[i]]++;
      var lo = 0, hi = 255, acc = 0;
      for (lo = 0; lo < 255; lo++) { acc += hist[lo]; if (acc > n * 0.01) break; }
      acc = 0; for (hi = 255; hi > 0; hi--) { acc += hist[hi]; if (acc > n * 0.02) break; }
      if (hi - lo > 30) {
        var lut = new Uint8Array(256);
        for (k = 0; k < 256; k++) lut[k] = Math.max(0, Math.min(255, Math.round((k - lo) * 255 / (hi - lo))));
        for (i = 0; i < n; i++) g[i] = lut[g[i]];
      }
      if (o.binarize === true) {
        var h2 = new Float64Array(256); for (i = 0; i < n; i++) h2[g[i]]++;
        var sumAll = 0; for (k = 0; k < 256; k++) sumAll += k * h2[k];
        var wB = 0, sumB = 0, best = 0, thr = 128;
        for (k = 0; k < 256; k++) {
          wB += h2[k]; if (!wB) continue; var wF = n - wB; if (!wF) break;
          sumB += k * h2[k]; var mB = sumB / wB, mF = (sumAll - sumB) / wF, between = wB * wF * (mB - mF) * (mB - mF);
          if (between > best) { best = between; thr = k; }
        }
        for (i = 0; i < n; i++) g[i] = g[i] <= thr ? 0 : 255;
      }
      if (o.removeLines !== false) removeGridLines(g, W, H, scale);
      var header = 'P5\n' + W + ' ' + H + '\n255\n';
      var out = new Uint8Array(header.length + n);
      for (i = 0; i < header.length; i++) out[i] = header.charCodeAt(i);
      out.set(g, header.length);
      return { pgm: out, width: W, height: H, scale: scale, skewDeg: angle * 180 / Math.PI, origWidth: w, origHeight: h, noise: noise.iso, despeckled: noisy };
    });
  }
  // Skew estimate by projection profile on a gray array: angle (radians) with the sharpest row projection.
  function estimateSkew(g, w, h) {
    var xs = [], ys = [];
    for (var yy = 0; yy < h; yy++) for (var xx = 0; xx < w; xx++) if (g[yy * w + xx] < 140) { xs.push(xx - w / 2); ys.push(yy); }
    if (xs.length < 500) return 0;
    function score(a) {
      var t = Math.tan(a), bins = new Float64Array(h + w), off = w / 2 + 1, sum = 0;
      for (var i = 0; i < xs.length; i++) { var b = Math.round(ys[i] - xs[i] * t + off); if (b >= 0 && b < bins.length) bins[b]++; }
      for (i = 0; i < bins.length; i++) sum += bins[i] * bins[i];
      return sum;
    }
    var best = 0, bs = -1, deg = Math.PI / 180, a, v;
    for (a = -3; a <= 3.0001; a += 0.25) { v = score(a * deg); if (v > bs) { bs = v; best = a; } }
    var c0 = best;
    for (a = c0 - 0.25; a <= c0 + 0.25001; a += 0.05) { v = score(a * deg); if (v > bs) { bs = v; best = a; } }
    best = Math.round(best * 100) / 100;
    return Math.abs(best) < 0.04 ? 0 : best * deg;
  }
  // Removes table rules by projection (image is deskewed first): columns / rows whose share of
  // non-white pixels is very high over a long span are painted white (±pad px).
  function removeGridLines(g, W, H, scale) {
    var T = 215, x, y, i, pad = Math.max(1, Math.round(scale));
    // vertical rules: longest dark run per column (allowing 3px gaps)
    var colRun = new Int32Array(W);
    for (x = 0; x < W; x++) {
      var run = 0, gap = 0, best = 0;
      for (y = 0; y < H; y++) {
        if (g[y * W + x] < T || (x > 0 && g[y * W + x - 1] < T) || (x < W - 1 && g[y * W + x + 1] < T)) { run += 1 + gap; gap = 0; if (run > best) best = run; }
        else if (++gap > 3 * scale) { run = 0; gap = 0; }
      }
      colRun[x] = best;
    }
    var minV = Math.round(H * 0.12);
    for (x = 0; x < W; x++) if (colRun[x] >= minV) {
      for (var xx = Math.max(0, x - pad); xx <= Math.min(W - 1, x + pad); xx++) for (y = 0; y < H; y++) g[y * W + xx] = 255;
    }
    // horizontal rules
    var minH = Math.round(W * 0.25);
    for (y = 0; y < H; y++) {
      var r = 0, gp = 0, bst = 0, row = y * W;
      for (x = 0; x < W; x++) {
        if (g[row + x] < T || (y > 0 && g[row - W + x] < T) || (y < H - 1 && g[row + W + x] < T)) { r += 1 + gp; gp = 0; if (r > bst) bst = r; }
        else if (++gp > 3 * scale) { r = 0; gp = 0; }
      }
      if (bst >= minH) for (var yy = Math.max(0, y - pad); yy <= Math.min(H - 1, y + pad); yy++) for (x = 0; x < W; x++) g[yy * W + x] = 255;
    }
  }

  // ---------------------------------------------------------------- recognize
  // TSV -> lines [{key, words:[{x,y,w,h,conf,text}], y, h}]
  function tsvLines(tsv, dx, dy) {
    var map = {}, order = [];
    String(tsv || '').split('\n').forEach(function (row) {
      var c = row.split('\t');
      if (c.length < 12 || c[0] !== '5') return;
      var text = c.slice(11).join('\t'); if (!text.trim()) return;
      var key = c[2] + '.' + c[3] + '.' + c[4];
      if (!map[key]) { map[key] = { key: key, words: [] }; order.push(key); }
      map[key].words.push({ x: +c[6] + (dx || 0), y: +c[7] + (dy || 0), w: +c[8], h: +c[9], conf: +c[10], text: text });
    });
    return order.map(function (k) {
      var L = map[k], ys = L.words.map(function (w) { return w.y + w.h / 2; }).sort(function (a, b) { return a - b; });
      L.y = ys[Math.floor(ys.length / 2)];
      L.h = Math.max.apply(null, L.words.map(function (w) { return w.h; }));
      L.conf = L.words.reduce(function (a, w) { return a + w.conf; }, 0) / L.words.length;
      return L;
    });
  }
  function joinWords(words) { return words.map(function (w) { return w.text; }).join(' '); }

  // opts: {onProgress, preprocess:{scale, deskew, binarize, removeLines}, params:{tesseract vars}, numericPass: true}
  function recognize(input, opts) {
    opts = opts || {};
    var onProgress = opts.onProgress || function () {};
    var t0 = Date.now(), timing = {}, pp, L1;
    var base = Object.assign({ tessedit_pageseg_mode: 6, preserve_interword_spaces: 1, user_defined_dpi: 300 }, opts.params || {});
    return init({ onProgress: opts.initProgress }).then(function () {
      onProgress({ status: 'preprocessing', progress: 0.05 });
      return preprocess(input, opts.preprocess);
    }).then(function (r) {
      pp = r; timing.preMs = Date.now() - t0;
      return call('setImage', { image: pp.pgm }, [pp.pgm.buffer]);
    }).then(function () {
      onProgress({ status: 'recognizing text', progress: 0.15 });
      return call('pass', { params: Object.assign({}, base, { tessedit_char_whitelist: '' }) });
    }).then(function (r1) {
      timing.pass1Ms = Date.now() - t0 - timing.preMs;
      L1 = tsvLines(r1.tsv);
      L1.conf0 = r1.confidence;
      // numeric pass: the amount columns of a table (header word "Menny." / "Mennyiség"), digits-only whitelist
      var hdr = null;
      L1.forEach(function (l) { l.words.forEach(function (w) { if (!hdr && /^[\(\[|!]?(menny|mennyis)/i.test(w.text)) hdr = w; }); });
      var xs = [];
      L1.forEach(function (l) { for (var i = 0; i < l.words.length - 1; i++) if (productOf(l.words[i].text) && /\d/.test(l.words[i + 1].text)) { xs.push(l.words[i + 1].x); break; } });
      xs.sort(function (a, b) { return a - b; });
      var xData = xs.length >= 3 ? xs[Math.floor(xs.length * 0.2)] : null;
      if (opts.numericPass === false || (!hdr && xData == null)) return null;
      var x0 = Math.max(0, Math.round((hdr ? Math.min(hdr.x, xData || 1e9) : xData) - 0.02 * pp.width));
      var y0 = hdr ? Math.max(0, Math.round(hdr.y + hdr.h * 0.5)) : 0;
      onProgress({ status: 'recognizing numbers', progress: 0.6 });
      return call('pass', {
        params: Object.assign({}, base, { tessedit_char_whitelist: '0123456789,.l ' }),
        rect: [x0, y0, pp.width - x0, pp.height - y0]
      }).then(function (r2) { return { x0: x0, lines: tsvLines(r2.tsv) }; });
    }).then(function (num) {
      timing.pass2Ms = Date.now() - t0 - timing.preMs - timing.pass1Ms;
      var out = [], alts = [], conf = [], boxes = [], used = {}, numIdx = [];
      L1.forEach(function (l) {
        var full = joinWords(l.words), line = full, alt = [], ni = null;
        if (num) {
          var best = null, bd = 1e9;
          num.lines.forEach(function (n, i) { var d = Math.abs(n.y - l.y); if (d < bd) { bd = d; best = i; } });
          var left = l.words.filter(function (w) { return w.x + w.w / 2 < num.x0; });
          if (best != null && bd < Math.max(l.h, 12) * 0.6 && !used[best] && left.length) {
            used[best] = 1; ni = best;
            line = joinWords(left) + '   ' + joinWords(num.lines[best].words).replace(/\s*l\s*$/, '');
            alt.push(full);
          }
        }
        out.push(line); alts.push(alt); conf.push(l.conf); numIdx.push(ni);
        var x1 = Math.min.apply(null, l.words.map(function (w) { return w.x; })), y1 = Math.min.apply(null, l.words.map(function (w) { return w.y; }));
        var x2 = Math.max.apply(null, l.words.map(function (w) { return w.x + w.w; })), y2 = Math.max.apply(null, l.words.map(function (w) { return w.y + w.h; }));
        boxes.push({ ppx: [x1, y1, x2, y2] });
      });
      if (!num || opts.rowRetry === false) return { out: out, alts: alts, conf: conf, boxes: boxes };
      // column starts (liters | unit price | total) from cleanly read rows
      var cols = [[], [], []];
      out.forEach(function (line, i) {
        var q = quickSolve(line, alts[i]);
        boxes[i].clean = !!(q && q.how === 'parse' && q.pen <= 2);
        if (boxes[i].clean && numIdx[i] != null) {
          var ws = num.lines[numIdx[i]].words.filter(function (w) { return /\d/.test(w.text); });
          if (ws.length >= 3) { cols[0].push(ws[0].x); cols[1].push(ws[1].x); cols[2].push(ws[2].x); }
        }
      });
      var med = function (a) { a = a.slice().sort(function (x, y) { return x - y; }); return a[Math.floor(a.length / 2)]; };
      var colX = cols[0].length >= 3 ? cols.map(med) : null;
      // re-OCR every row that is not a clean read: whole numeric strip (psm 7) + each column separately
      var todo = [];
      out.forEach(function (line, i) { if (!boxes[i].clean && parseRowLine(line) ) todo.push(i); });
      timing.retryRows = todo.length;
      var digits = { tessedit_pageseg_mode: 7, tessedit_char_whitelist: '0123456789, l' };
      return todo.reduce(function (pr, i) {
        return pr.then(function () {
          var bx = boxes[i].ppx, pad = Math.round((bx[3] - bx[1]) * 0.25);
          var y = Math.max(0, bx[1] - pad), h = Math.min(pp.height - y, bx[3] - bx[1] + 2 * pad);
          var left = out[i].split('   ')[0];
          var jobs = [call('pass', { params: Object.assign({}, base, digits), rect: [num.x0, y, pp.width - num.x0, h] })];
          if (colX) {
            var g = Math.round(0.006 * pp.width);
            jobs.push(call('pass', { params: Object.assign({}, base, digits), rect: [colX[0] - g, y, colX[1] - colX[0], h] }));
            jobs.push(call('pass', { params: Object.assign({}, base, digits), rect: [colX[1] - g, y, colX[2] - colX[1], h] }));
            jobs.push(call('pass', { params: Object.assign({}, base, digits), rect: [colX[2] - g, y, pp.width - colX[2] + g, h] }));
          }
          return Promise.all(jobs).then(function (rs) {
            var txt = rs.map(function (r) { return tsvLines(r.tsv).map(function (l) { return joinWords(l.words); }).join(' ').replace(/\s*l\s*$/, '').trim(); });
            alts[i].push(left + '   ' + txt[0]);
            if (txt.length === 4) alts[i].push(left + '   ' + txt[1].replace(/\s+/g, '').replace(/l$/, '') + ' ' + txt[2].replace(/\s+/g, '') + ' ' + txt[3].replace(/\s+/g, ''));
          });
        });
      }, Promise.resolve()).then(function () { return { out: out, alts: alts, conf: conf, boxes: boxes }; });
    }).then(function (m) {
      timing.totalMs = Date.now() - t0;
      onProgress({ status: 'done', progress: 1 });
      // map line boxes back to ORIGINAL image pixels (undo upscale + deskew rotation about the centre)
      var a = (pp.skewDeg || 0) * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a), cx = pp.width / 2, cy = pp.height / 2;
      function back(x, y) { var dx = x - cx, dy = y - cy; return [(ca * dx - sa * dy + cx) / pp.scale, (sa * dx + ca * dy + cy) / pp.scale]; }
      var lineBoxes = m.boxes.map(function (b) {
        var q = b.ppx, pts = [back(q[0], q[1]), back(q[2], q[1]), back(q[0], q[3]), back(q[2], q[3])];
        var xs = pts.map(function (p) { return p[0]; }), ys = pts.map(function (p) { return p[1]; });
        var x = Math.max(0, Math.floor(Math.min.apply(null, xs))), y = Math.max(0, Math.floor(Math.min.apply(null, ys)));
        return { x: x, y: y, w: Math.ceil(Math.max.apply(null, xs)) - x, h: Math.ceil(Math.max.apply(null, ys)) - y };
      });
      return { lines: m.out, altLines: m.alts, lineBoxes: lineBoxes, confidence: L1.conf0, lineConf: m.conf, skewDeg: pp.skewDeg, noise: pp.noise, despeckled: pp.despeckled, width: pp.origWidth, height: pp.origHeight, timing: timing };
    });
  }
  function quickSolve(line, alts) {
    var best = null;
    [line].concat(alts || []).forEach(function (s, k) {
      var r = parseRowLine(s); if (!r) return;
      [solveRow(r), solveTokens(r.tail, r.lim)].forEach(function (c) { if (c && (!best || c.pen + k < best.pen)) { best = c; if (k) best = Object.assign({}, c, { pen: c.pen + k }); } });
    });
    return best;
  }

  function terminate() {
    if (state.worker) state.worker.terminate();
    state.worker = null; state.ready = null;
  }

  // ================================================================= FUEL STATEMENT PARSER
  var PRODUCTS = [
    { name: 'Gázolaj', kind: 'diesel', re: /g[aáà]z[o0][l1iI|]a[jiy]|g[aá]zol|d[i1]e[sz]e[l1]/i },
    { name: 'AdBlue', kind: 'nonfuel', re: /ad\s*b[l1I|]?[uüv]e|adb[l1I|]/i },
    { name: 'Benzin 95', kind: 'petrol', re: /benz[i1l]n\s*9\s*[5S]/i },
    { name: 'Benzin 98', kind: 'petrol', re: /benz[i1l]n\s*9\s*8/i },
    { name: 'Benzin', kind: 'petrol', re: /benz[i1l]n|\bE10\b/i },
    { name: 'Autógáz (LPG)', kind: 'lpg', re: /\bLPG\b|aut[oó0]g[aá]z|\bL[PF]G\)/i },
    { name: 'CNG', kind: 'cng', re: /\bCNG\b/i },
    { name: 'Téli ablakmosó folyadék', kind: 'nonfuel', unit: 'db', re: /ablakm[o0]s|t[eé]l[i1]\s*abl|folyad[eé]k/i },
    { name: 'Autómosó', kind: 'nonfuel', unit: 'db', re: /aut[oó0]m[o0]s[oó0]|mos[aá]s|m[o0]s[oó]\s*[-–—]/i },
    { name: 'Bolti tétel', kind: 'nonfuel', unit: 'db', re: /bolti|t[eé]tel|k[aá]v[eé]|snack/i },
    { name: 'Kenőanyag', kind: 'nonfuel', re: /motorolaj|ken[oő]anyag/i }
  ];
  function productOf(s) {
    for (var i = 0; i < PRODUCTS.length; i++) if (PRODUCTS[i].re.test(s)) return PRODUCTS[i];
    return null;
  }
  // map OCR letter confusions to digits within numeric tokens
  var DIGITMAP = { O: '0', o: '0', D: '0', Q: '0', l: '1', I: '1', i: '1', '|': '1', '!': '1', ']': '1', '[': '1', S: '5', s: '5', B: '8', b: '6', G: '6', Z: '2', z: '2', g: '9', q: '9', A: '4', T: '7' };
  function digitize(s) { return s.replace(/[OoDQlIi|!\]\[SsBbGZzgqAT]/g, function (c) { return DIGITMAP[c]; }); }

  // plausibility limits for a single fuel-card transaction (liters, gross Ft/liter)
  var LIMITS = { maxLiters: 1500, minPrice: 100, maxPrice: 2000 };
  var LIMITS_WIDE = { maxLiters: 1500, minPrice: 100, maxPrice: 200000 };
  function cents(x) { return Math.round(x * 100); }
  // liters and unit price are printed rounded to 2 decimals, the total is computed from unrounded values:
  // allowed error = rounding of both factors (0.005 each) + 1 Ft rounding of the total.
  function checkRow(l, p, t) { return Math.abs(l * p - t) <= 0.005 * (l + p) + 1.0001; }

  // candidates for a decimal number with 2 decimals from a raw token (handles missing/extra comma, confusions)
  function decimalCandidates(raw) {
    var out = [], seen = {};
    function add(v, pen) { if (!(v > 0) || !isFinite(v)) return; var k = v.toFixed(2); if (seen[k] != null && seen[k] <= pen) return; seen[k] = pen; out.push({ v: +k, pen: pen }); }
    var s = String(raw).replace(/\s+/g, '');
    var base = digitize(s).replace(/[^0-9.,]/g, '');
    var digs = base.replace(/[.,]/g, '');
    var pen0 = digitize(s) === s ? 0 : 1;
    var m = base.match(/^(\d+)[.,](\d{2})1?$/);   // "339,14" or "339,141" (unit l read as 1)
    if (m) add(parseFloat(m[1] + '.' + m[2]), pen0);
    var mt = base.match(/^(\d+)[.,](\d{2})\d{1,3}$/); // "50,7517": unit + junk glued after the decimals
    if (mt && !m) add(parseFloat(mt[1] + '.' + mt[2]), pen0 + 1);
    var glued = /1$/.test(digs) && digs.length >= 4;   // liters: trailing "l" glued -> drop it first
    var sep = /\d[.,]\d/.test(base) ? 2 : 0;           // an explicit separator makes re-placing it less likely
    if (digs.length >= 4) add(parseFloat(digs.slice(0, -3) + '.' + digs.slice(-3, -1)), pen0 + (glued ? 1 : 2) + (m ? sep : 0)); // extra trailing digit
    if (digs.length >= 3) add(parseFloat(digs.slice(0, -2) + '.' + digs.slice(-2)), pen0 + (glued ? 2 : 1) + sep); // comma missing / misplaced
    if (digs.length >= 4) add(parseFloat(digs.slice(1, -2) + '.' + digs.slice(-2)), pen0 + 2); // extra leading digit
    return out.sort(function (a, b) { return a.pen - b.pen; });
  }
  // single-digit substitution variants of a digit string (common confusions)
  var SUBS = { '1': '7', '7': '1', '0': '8', '8': '06395', '6': '85', '5': '63', '3': '85', '9': '80', '2': '7', '4': '1' };
  function substVariants(digs) {
    var out = [];
    for (var i = 0; i < digs.length; i++) {
      var alts = SUBS[digs[i]] || '';
      for (var a = 0; a < alts.length; a++) out.push(digs.slice(0, i) + alts[a] + digs.slice(i + 1));
    }
    return out;
  }
  function intCandidates(raw) {
    var out = [], seen = {};
    function add(v, pen) { if (!(v > 0)) return; if (seen[v] != null && seen[v] <= pen) return; seen[v] = pen; out.push({ v: v, pen: pen }); }
    var d = digitize(String(raw)).replace(/[^0-9]/g, '');
    var pen0 = digitize(String(raw)) === String(raw) ? 0 : 1;
    if (d) add(parseInt(d, 10), pen0);
    // "24.268 37" / "203 170 7": thousands groups + trailing junk
    var gm = String(raw).trim().match(/^(\d{1,3}(?:[ .]\d{3})*)\s+\S+$/);
    if (gm) add(parseInt(gm[1].replace(/\D/g, ''), 10), pen0 + 1);
    if (d.length > 3) { add(parseInt(d.slice(1), 10), pen0 + 2); add(parseInt(d.slice(0, -1), 10), pen0 + 2); }
    return out;
  }

  // Parse a row line. Returns {date, station, plate, product, rawL, rawP, rawT} or null.
  var DATE_RE = /(20\d\d)\s*[.,:]?\s*([01]\d)\s*[.,:]?\s*([0-3]\d)\s*[.,:]?/;
  function cleanLine(s) {
    return String(s).replace(/[|¦_—–]/g, ' ').replace(/\s+/g, ' ').trim();
  }
  function parseRowLine(line) {
    var s = cleanLine(line);
    var dm = digitize(s.slice(0, 32)).match(DATE_RE);
    if (!dm || dm.index > 16) return null;
    if (dm.index > 3) { var pre = s.slice(0, dm.index); if (/[A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű]{3,}/.test(pre.replace(/\bTES\b/, ''))) return null; }
    var date = dm[1] + '-' + dm[2] + '-' + dm[3];
    // locate plate
    var pm = s.match(/([A-Z0-9]{3})\s*[-–—~.]?\s*([0-9OoIlSB]{3})\b/g);
    var plateM = s.match(/\b([MN][NM]T|[A-Z]{3})\s*[-–—~.]?\s*([0-9OoIlSB]{3})\b/);
    var plate = null, plateEnd = -1, plateStart = -1;
    if (plateM) { plate = plateM[1].replace(/^NNT|^MMT|^NMT/, 'MNT') + '-' + digitize(plateM[2]); plateStart = plateM.index; plateEnd = plateM.index + plateM[0].length; }
    var afterDate = s.slice(dm.index + dm[0].length);
    var prod = productOf(plateEnd > 0 ? s.slice(plateEnd) : afterDate) || productOf(s);
    // numeric tail: after product word
    var tail;
    if (prod) {
      var pr = (plateEnd > 0 ? s.slice(plateEnd) : afterDate);
      var mm = pr.match(prod.re);
      tail = mm ? pr.slice(mm.index + mm[0].length) : pr;
    } else {
      tail = plateEnd > 0 ? s.slice(plateEnd) : afterDate;
      // drop leading non-numeric words
      tail = tail.replace(/^[^\d]*?(?=\d)/, '');
    }
    var station = plateStart > 0 ? s.slice(dm.index + dm[0].length, plateStart).trim() : '';
    // tail format: "339,14 l 599,08 203 170" or "2,00 db 2 390,00 4 780"
    var t = tail.trim();
    var unit = /\bd[b6]\b/i.test(t) ? 'db' : (prod && prod.unit) || 'l';
    t = t.replace(/^[^0-9A-Za-z]+/, '').replace(/\s*\bd[b6]\b/gi, ' ').replace(/(^|\s)(\d{1,3})\s(\d{3}[.,]\d{2})(?=\s|$)/g, '$1$2$3').trim();
    var lm = t.match(/^(.*?)\s*\b[lIi1|]?\s*$/);
    // split on the liter unit: find first token with comma, followed by 'l'
    var m1 = t.match(/^\s*([0-9OoIlSBbDZ]+\s?[.,]\s?[0-9OoIlSBbDZ]{2}|[0-9OoIlSBbDZ]{3,6})\s*[lI1|i\\)\]]?\s+([0-9OoIlSBbDZ]+\s?[.,]\s?[0-9OoIlSBbDZ]{2}|[0-9OoIlSBbDZ]{3,6})\s+(.*)$/);
    var rawL = null, rawP = null, rawT = null;
    if (m1) { rawL = m1[1]; rawP = m1[2]; rawT = m1[3]; }
    else {
      var toks = t.split(' ').filter(Boolean);
      // fallback: first two comma-tokens then rest
      var ci = toks.map(function (x, i) { return /[.,]\d\d$/.test(digitize(x)) ? i : -1; }).filter(function (i) { return i >= 0; });
      if (ci.length >= 2) { rawL = toks[ci[0]]; rawP = toks[ci[1]]; rawT = toks.slice(ci[1] + 1).join(' '); }
      else if (ci.length === 1 && ci[0] + 1 < toks.length) { rawL = toks[ci[0]]; rawP = toks[ci[0] + 1]; rawT = toks.slice(ci[0] + 2).join(' '); }
    }
    if (rawT != null) rawT = rawT.replace(/\s*(Ft|HUF)\s*$/i, '').trim();
    var lim = (unit === 'db' || (prod && prod.kind === 'nonfuel' && prod.name !== 'AdBlue') || !prod) ? LIMITS_WIDE : LIMITS;
    return { date: date, station: station, plate: plate, product: prod ? prod.name : null, kind: prod ? prod.kind : null, unit: unit, lim: lim, rawL: rawL, rawP: rawP, rawT: rawT, tail: t, text: s };
  }

  function solveRow(r) {
    if (r.rawL == null || r.rawP == null || r.rawT == null) return null;
    var L = decimalCandidates(r.rawL), P = decimalCandidates(r.rawP), T = intCandidates(r.rawT), lim = r.lim || LIMITS;
    // direct
    var best = null, all = [];
    function consider(l, p, t, pen, how) {
      if (!(l >= 0.1 && l <= lim.maxLiters && p >= lim.minPrice && p <= lim.maxPrice)) return;
      if (!checkRow(l, p, t)) return;
      var c = { liters: l, unitPrice: p, total: t, pen: pen, how: how };
      all.push(c);
      if (!best || pen < best.pen) best = c;
    }
    var finish = function () { if (best) best.all = all; return best; };
    L.forEach(function (l) { P.forEach(function (p) { T.forEach(function (t) { consider(l.v, p.v, t.v, l.pen + p.pen + t.pen, 'parse'); }); }); });
    if (best && best.pen === 0) return finish();
    // single-digit substitutions in one field, keeping the other two
    var l0 = L[0], p0 = P[0], t0 = T[0];
    if (l0 && p0 && t0) {
      var ld = l0.v.toFixed(2).replace('.', ''), pd = p0.v.toFixed(2).replace('.', ''), td = String(t0.v);
      substVariants(ld).forEach(function (v) { consider(+(v.slice(0, -2) + '.' + v.slice(-2)), p0.v, t0.v, l0.pen + p0.pen + t0.pen + 3, 'liters digit'); });
      substVariants(pd).forEach(function (v) { consider(l0.v, +(v.slice(0, -2) + '.' + v.slice(-2)), t0.v, l0.pen + p0.pen + t0.pen + 3, 'unitPrice digit'); });
      substVariants(td).forEach(function (v) { consider(l0.v, p0.v, +v, l0.pen + p0.pen + t0.pen + 3, 'total digit'); });
    }
    if (P.length && T.length) {
      // derive one field from the other two when the OCR digits of that field are consistent with it
      // (same digits with <=2 substitutions, or OCR dropped digits / glued junk). Flagged as repaired.
      var rl = digitize(String(r.rawL || '')).replace(/[^0-9]/g, ''), rp = digitize(String(r.rawP)).replace(/[^0-9]/g, ''), rt = digitize(String(r.rawT)).replace(/[^0-9]/g, '');
      P.slice(0, 3).forEach(function (p) { T.slice(0, 3).forEach(function (t) {
        var lv = Math.round(t.v / p.v * 100) / 100, ls = lv.toFixed(2).replace('.', '');
        if (similar(ls, rl)) consider(lv, p.v, t.v, 6 + p.pen + t.pen, 'liters recomputed from total/unitPrice');
      }); });
      L.slice(0, 3).forEach(function (l) { P.slice(0, 3).forEach(function (p) {
        var tv = Math.round(l.v * p.v);
        if (similar(String(tv), rt)) consider(l.v, p.v, tv, 6 + l.pen + p.pen + (String(tv).length === rt.length ? 0 : 6), 'total recomputed from liters×unitPrice');
      }); });
      L.slice(0, 3).forEach(function (l) { T.slice(0, 3).forEach(function (t) {
        var pv = Math.round(t.v / l.v * 100) / 100, ps = pv.toFixed(2).replace('.', '');
        if (similar(ps, rp)) consider(l.v, pv, t.v, 6 + l.pen + t.pen, 'unitPrice recomputed from total/liters');
      }); });
    }
    if (!best && P.length && T.length && digitize(String(r.rawL || '')).replace(/[^0-9]/g, '').length < 3 && /^\d{3,4}[.,]?\d{2}$/.test(digitize(String(r.rawP)).replace(/\s/g, '')) && /^\d{3,7}$/.test(digitize(String(r.rawT)).replace(/[^0-9]/g, ''))) {
      // last resort: liters unreadable, unit price + total read cleanly -> liters = total / unitPrice
      var lv2 = Math.round(T[0].v / P[0].v * 100) / 100;
      consider(lv2, P[0].v, T[0].v, 12, 'liters derived (unreadable) from total/unitPrice');
    }
    return finish();
  }
  // Search over groupings of the numeric tail tokens: [junk] L [junk] P T(1-2 tokens) [junk]; checksum decides.
  function solveTokens(tail, lim) {
    var toks = String(tail || '').replace(/[()\[\]{}"'!:;—–_|]/g, ' ').split(/\s+/).filter(Boolean)
      .filter(function (t, i, all) { return /[0-9]/.test(t) || all.slice(0, i).some(function (u) { return /[0-9]/.test(u); }) || t.length <= 1; })
      .map(function (t) { return digitize(t).replace(/[^0-9.,]/g, ''); }).filter(function (t) { return /\d/.test(t); });
    if (toks.length < 3 || toks.length > 9) return null;
    var best = null, n = toks.length;
    for (var a = 0; a < n; a++) for (var b = a + 1; b < n; b++) for (var c = b + 1; c < n; c++) for (var d = c + 1; d <= Math.min(n, c + 2); d++) {
      var skipped = toks.slice(0, a).concat(toks.slice(a + 1, b), toks.slice(b + 1, c), toks.slice(d));
      if (skipped.some(function (t) { return t.replace(/[.,]/g, '').length > 1; })) continue;
      var r = { rawL: toks[a], rawP: toks[b], rawT: toks.slice(c, d).join(''), lim: lim };
      var sol = solveRow(r);
      if (sol) {
        sol.pen += skipped.length * 1 + (d - c - 1) * 0;
        if (!best || sol.pen < best.pen) best = sol;
      }
    }
    // L split in two tokens ("324 85")
    for (a = 0; a + 3 < n + 1 && !best; a++) {
      if (a + 4 > n) break;
      var r2 = { rawL: toks[a] + ',' + toks[a + 1], rawP: toks[a + 2], rawT: toks.slice(a + 3).join(''), lim: lim };
      best = solveRow(r2);
      if (best) best.pen += 2;
    }
    return best;
  }
  // true digits `a` vs OCR digits `b`: <=2 substitutions, or b is a subsequence of a missing <=2 digits,
  // or b equals a with <=1 extra junk digit.
  function similar(a, b) {
    if (!b) return false;
    if (a.length === b.length) return hamming(a, b) <= 1;
    function subseq(x, y) { var i = 0; for (var j = 0; j < y.length && i < x.length; j++) if (x[i] === y[j]) i++; return i === x.length; }
    if (b.length < a.length) return a.length - b.length <= 2 && b.length >= 2 && subseq(b, a);
    return b.length - a.length <= 1 && subseq(a, b);
  }
  function hamming(a, b) {
    if (a.length !== b.length) return 99;
    var d = 0; for (var i = 0; i < a.length; i++) if (a[i] !== b[i]) d++; return d;
  }

  function parseNumberHU(s) {
    var d = digitize(String(s)).replace(/[^0-9]/g, '');
    return d ? parseInt(d, 10) : null;
  }

  var HU_MONTHS = { 'január': '01', 'február': '02', 'március': '03', 'április': '04', 'május': '05', 'június': '06', 'július': '07', 'augusztus': '08', 'szeptember': '09', 'október': '10', 'november': '11', 'december': '12' };
  function monthOf(word) {
    var w = String(word).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
    var keys = Object.keys(HU_MONTHS);
    for (var i = 0; i < keys.length; i++) { var k = keys[i].normalize('NFD').replace(/[̀-ͯ]/g, ''); if (w.slice(0, 4) === k.slice(0, 4)) return HU_MONTHS[keys[i]]; }
    return null;
  }
  var STATUS_RANK = { ok: 0, javitott: 1, ellenorizendo: 2 };
  function setStatus(r, st, why) {
    if (STATUS_RANK[st] > STATUS_RANK[r.status]) r.status = st;
    if (why && r.reasons.indexOf(why) < 0) r.reasons.push(why);
  }

  // pages: one entry per page, in order; each entry is either string[] (OCR lines) or a recognize() result
  // ({lines, altLines?, lineBoxes?}). opts.altLines / opts.lineBoxes may also be given as page arrays.
  function parseFuelStatement(pages, opts) {
    opts = opts || {};
    if (typeof pages === 'string') pages = [pages.split('\n')];
    if (pages.length && typeof pages[0] === 'string') pages = [pages];
    var rows = [], problems = [], header = {};
    var P = pages.map(function (pg, pi) {
      if (Array.isArray(pg)) return { lines: pg, altLines: opts.altLines && opts.altLines[pi], lineBoxes: opts.lineBoxes && opts.lineBoxes[pi] };
      return pg || { lines: [] };
    });
    // statement period from the title ("... kivonat – 2025. augusztus")
    P.forEach(function (pg) { (pg.lines || []).forEach(function (line) {
      var m = String(line).match(/(20\d\d)\s*\.?\s*([A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű]{4,})/);
      if (m && !header.honap && monthOf(m[2])) { header.ev = m[1]; header.honap = monthOf(m[2]); }
      if (!header.honap && /augusztus/.test(line)) header.honap = '08';
    }); });
    P.forEach(function (pg, pi) {
      (pg.lines || []).forEach(function (line, li) {
        var s = cleanLine(line);
        var hm = s.match(/Tranzakci\S*\s*:?\s*sz[aá]ma\D{0,6}(\d[0-9OoIlSB]{0,4})\b/i);
        if (hm) { header.tranzakciokSzama = parseNumberHU(hm[1]); return; }
        var vm = s.match(/v[eé]g\W{0,3}[oöő0]?\s*;?\s*sszeg[^:]{0,15}:\s*\.?\s*([0-9OoIlSB][0-9OoIlSB .]{2,})\s*Ft/i) || s.match(/v[eé]g[oöő0]sszeg[eé]?\s*\(?\s*brutt[oó]\)?\s*:?\s*([0-9OoIlSB .]{3,})\s*Ft/i) || s.match(/v[eé]g[oöő0]sszeg[^:]*:\s*([0-9OoIlSB .]{3,})/i);
        if (vm) { header.vegosszeg = parseNumberHU(vm[1]); return; }
        var km = s.match(/Kivonat\s*sz[aá]ma\s*(\S+)/i);
        if (km && !header.kivonatSzama) header.kivonatSzama = km[1];
        var altList = pg.altLines ? pg.altLines[li] : null;
        if (typeof altList === 'string') altList = [altList];
        altList = (altList || []).filter(Boolean);
        var readings = [line].concat(altList).map(parseRowLine);
        var r = readings[0] || readings.filter(Boolean)[0];
        if (!r) return;
        var info = readings.filter(Boolean);
        if (!r.product) info.some(function (x) { if (x.product) { r.product = x.product; r.kind = x.kind; r.lim = x.lim; return true; } });
        if (r.unit !== 'db') info.some(function (x) { if (x.unit === 'db') { r.unit = 'db'; return true; } });
        if (!r.plate) info.some(function (x) { if (x.plate) { r.plate = x.plate; return true; } });
        // every reading x every grouping -> candidate solutions; direct reads (how 'parse') beat derived values
        var cands = [];
        readings.forEach(function (x, k) {
          if (!x) return;
          [solveRow(x), solveTokens(x.tail, x.lim)].forEach(function (c) { if (c) (c.all || [c]).forEach(function (a) { cands.push(Object.assign({}, a, { all: undefined, reading: k })); }); });
        });
        function rank(c) { return (c.how === 'parse' ? 0 : 100) + c.pen + c.reading * 0.5; }
        cands.sort(function (x, y) { return rank(x) - rank(y); });
        var sol = cands[0] || null;
        // alternatives: distinct value triples
        var seen = {}, alternatives = [];
        cands.forEach(function (c) { var k = c.liters + '|' + c.unitPrice + '|' + c.total; if (!seen[k]) { seen[k] = 1; alternatives.push({ liters: c.liters, unitPrice: c.unitPrice, total: c.total, how: c.how }); } });
        var directAgree = cands.filter(function (c) { return c.how === 'parse'; });
        // date: day from OCR, year+month from the statement header
        var day = r.date.slice(8, 10), date = r.date.replace(/-/g, '.') + '.';
        var bb = pg.lineBoxes ? pg.lineBoxes[li] : null;
        var row = {
          date: date, station: r.station || null, plate: r.plate, product: r.product, unit: r.unit || 'l',
          liters: sol ? sol.liters : null, unitPrice: sol ? sol.unitPrice : null, total: sol ? sol.total : null,
          checksumOk: !!sol, confidence: sol ? Math.max(0.3, Math.min(1, 1 - sol.pen * 0.06)) : 0.1,
          page: pi + 1, line: li + 1,
          bbox: bb ? { page: pi + 1, x: bb.x, y: bb.y, w: bb.w, h: bb.h } : null,
          status: 'ok', reasons: [], how: sol ? sol.how : null,
          alternatives: alternatives.length > 1 ? alternatives.slice(0, 5) : [],
          raw: r.text
        };
        if (header.honap) {
          var d2 = +day;
          var fixed = (header.ev || r.date.slice(0, 4)) + '.' + header.honap + '.' + (d2 >= 1 && d2 <= 31 ? day : '??') + '.';
          if (fixed !== date) { row.dateOcr = date; setStatus(row, d2 >= 1 && d2 <= 31 ? 'javitott' : 'ellenorizendo', 'dátum a kivonat hónapjából javítva'); }
          row.date = fixed;
        }
        if (!sol) setStatus(row, 'ellenorizendo', 'menny. × egységár ≠ összeg egyik olvasatban sem');
        else if (sol.how !== 'parse') setStatus(row, /derived/.test(sol.how) ? 'ellenorizendo' : 'javitott', sol.how);
        else if (sol.reading > 0) setStatus(row, 'javitott', 'sor újraolvasva (' + (sol.reading) + '. olvasat)');
        if (sol && sol.how !== 'parse' && directAgree.length) setStatus(row, 'javitott');
        rows.push(row);
      });
    });
    // product: the OCR'd product text wins; the unit-price band is only a tiebreak when no product was read
    var platePetrol = {};
    rows.forEach(function (r) { if (r.product && /benzin/i.test(r.product)) platePetrol[r.plate] = r.product; });
    rows.forEach(function (r) {
      if (r.product) return;
      if (!r.unitPrice) { setStatus(r, 'ellenorizendo', 'termék ismeretlen'); return; }
      var p = r.unitPrice, guess = null;
      if (r.unit === 'db') guess = 'Egyéb tétel (db)';
      else if (p >= 120 && p <= 260) guess = 'AdBlue';
      else if (p > 260 && p < 430) guess = 'Autógáz (LPG)';
      else if (p >= 430 && p <= 1200) guess = platePetrol[r.plate] || 'Gázolaj';
      if (guess) { r.product = guess; r.productInferred = true; setStatus(r, 'ellenorizendo', 'termék nem olvasható – egységár-sáv alapján: ' + guess); }
      else setStatus(r, 'ellenorizendo', 'termék ismeretlen');
    });
    // price outliers vs. product median
    var med = {};
    rows.forEach(function (r) { if (r.status === 'ok' && r.product) (med[r.product] = med[r.product] || []).push(r.unitPrice); });
    Object.keys(med).forEach(function (k) { var a = med[k].sort(function (x, y) { return x - y; }); med[k] = a[Math.floor(a.length / 2)]; });
    rows.forEach(function (r) {
      var m = med[r.product];
      if (m && r.unitPrice && Math.abs(r.unitPrice - m) / m > 0.12) {
        // one misread digit in the price? pick the variant inside the product's band, liters = total / price
        var pd = r.unitPrice.toFixed(2).replace('.', ''), vs = substVariants(pd).map(function (v) { return +(v.slice(0, -2) + '.' + v.slice(-2)); })
          .filter(function (v) { return Math.abs(v - m) / m <= 0.08; });
        if (vs.length === 1 && r.total) {
          r.alternatives.unshift({ liters: r.liters, unitPrice: r.unitPrice, total: r.total, how: 'eredeti olvasat' });
          r.unitPrice = vs[0]; r.liters = Math.round(r.total / vs[0] * 100) / 100; r.how = 'unitPrice digit (band) + liters derived';
        }
        setStatus(r, 'ellenorizendo', 'kiugró egységár (medián ' + m + ')' + (vs.length === 1 ? ', javítási javaslat ' + r.unitPrice : ''));
      }
    });
    rows.forEach(function (r) {
      if (r.status === 'ellenorizendo') problems.push({ kod: r.checksumOk ? 'OCR_ELLENORIZENDO' : 'OCR_CHECKSUM', uzenet: r.page + '. oldal ' + r.line + '. sor: ' + r.reasons.join('; ') + ' – "' + r.raw + '"', page: r.page, line: r.line });
    });
    var sum = rows.reduce(function (a, r) { return a + (r.total || 0); }, 0);
    if (header.tranzakciokSzama != null && header.tranzakciokSzama !== rows.length)
      problems.push({ kod: 'OCR_SORSZAM', uzenet: 'Tranzakciók száma ' + header.tranzakciokSzama + ', felismert sor ' + rows.length });
    var reconciliation = null;
    if (header.vegosszeg != null) {
      var gap = header.vegosszeg - sum;
      reconciliation = { vegosszeg: header.vegosszeg, sorokOsszege: sum, elteres: gap, jeloltek: [] };
      if (gap !== 0) {
        // try alternatives (one or two rows) that close the gap exactly (±1 Ft per row)
        var opts1 = [];
        rows.forEach(function (r, i) { (r.alternatives || []).forEach(function (a) { var d = a.total - (r.total || 0); if (d) opts1.push({ j: { index: i, page: r.page, line: r.line }, a: a, d: d }); }); });
        var fix = null;
        opts1.forEach(function (o) { if (!fix && Math.abs(o.d - gap) <= 1) fix = [o]; });
        for (var u = 0; !fix && u < opts1.length; u++) for (var v = u + 1; !fix && v < opts1.length; v++)
          if (opts1[u].j !== opts1[v].j && Math.abs(opts1[u].d + opts1[v].d - gap) <= 2) fix = [opts1[u], opts1[v]];
        if (fix) {
          reconciliation.javaslat = fix.map(function (o) { return { index: o.j.index, page: o.j.page, line: o.j.line, from: { liters: rows[o.j.index].liters, total: rows[o.j.index].total }, to: o.a }; });
          if (opts.autoReconcile !== false) fix.forEach(function (o) {
            var r = rows[o.j.index]; r.valuesOcr = { liters: r.liters, unitPrice: r.unitPrice, total: r.total };
            r.liters = o.a.liters; r.unitPrice = o.a.unitPrice; r.total = o.a.total; r.how = o.a.how + ' + végösszeg-egyeztetés';
            r.reasons.push('érték a végösszeg-egyeztetés alapján (alternatíva)'); r.status = 'ellenorizendo';
          });
          sum = rows.reduce(function (a, r) { return a + (r.total || 0); }, 0);
          reconciliation.sorokOsszegeJavitva = sum; reconciliation.elteresJavitva = header.vegosszeg - sum;
        }
        // rows whose value was not read directly (derived / missing / repaired) can explain the gap
        rows.forEach(function (r, i) {
          if (r.status === 'ok') return;
          var fits = (r.alternatives || []).filter(function (a) { return Math.abs((a.total - (r.total || 0)) - gap) <= 1; });
          reconciliation.jeloltek.push({ index: i, page: r.page, line: r.line, total: r.total, status: r.status, how: r.how, magyarazza: fits.length ? fits[0] : null });
          if (reconciliation.elteresJavitva == null || reconciliation.elteresJavitva !== 0) setStatus(r, 'ellenorizendo', 'végösszeg-eltérés (' + gap + ' Ft) lehetséges oka');
        });
        if (reconciliation.elteresJavitva === 0) problems.push({ kod: 'OCR_VEGOSSZEG_EGYEZTETVE', uzenet: 'Végösszeg ' + header.vegosszeg + ' Ft: ' + gap + ' Ft eltérés ' + reconciliation.javaslat.length + ' sor alternatív olvasatával megszűnt (' + reconciliation.javaslat.map(function (j) { return j.page + '. oldal ' + j.line + '. sor'; }).join(', ') + ') – emberi megerősítés kell.' });
        else problems.push({ kod: 'OCR_VEGOSSZEG', uzenet: 'Végösszeg ' + header.vegosszeg + ' Ft, sorok összege ' + sum + ' Ft (eltérés ' + (header.vegosszeg - sum) + ' Ft). Jelölt sorok: ' + reconciliation.jeloltek.map(function (j) { return j.page + '/' + j.line; }).join(', ') });
      }
    }
    return { rows: rows, header: header, problems: problems, reconciliation: reconciliation, summary: summarize(rows, header, sum) };
  }

  // rows a human should confirm (crop = row.bbox on page row.bbox.page of the original image)
  function reviewList(result) {
    return (result && result.rows || []).map(function (r, i) { return { index: i, row: r }; })
      .filter(function (x) { return x.row.status === 'ellenorizendo'; })
      .map(function (x) {
        var r = x.row;
        return { index: x.index, page: r.page, bbox: r.bbox, reasons: r.reasons, raw: r.raw,
          fields: { date: r.date, plate: r.plate, product: r.product, liters: r.liters, unitPrice: r.unitPrice, total: r.total },
          alternatives: r.alternatives };
      });
  }
  // apply a human correction; re-validates the checksum
  function applyReview(result, index, fields) {
    var r = result.rows[index];
    Object.keys(fields || {}).forEach(function (k) { r[k] = fields[k]; });
    r.checksumOk = r.liters != null && r.unitPrice != null && r.total != null && checkRow(+r.liters, +r.unitPrice, +r.total);
    r.status = 'ok'; r.reviewed = true; r.confidence = 1;
    var sum = result.rows.reduce(function (a, x) { return a + (x.total || 0); }, 0);
    result.summary = summarize(result.rows, result.header, sum);
    if (result.reconciliation) { result.reconciliation.sorokOsszege = sum; result.reconciliation.elteres = result.header.vegosszeg - sum; }
    return result;
  }

  function summarize(rows, header, sum) {
    var by = {}, kinds = { diesel: 0, petrol: 0, lpg: 0, cng: 0, nonfuel: 0, other: 0 }, nonFuelFt = 0;
    rows.forEach(function (r) {
      var p = r.product || '?';
      by[p] = by[p] || { qty: 0, unit: r.unit || 'l', total: 0, n: 0 };
      by[p].qty = Math.round((by[p].qty + (r.liters || 0)) * 100) / 100; by[p].total += r.total || 0; by[p].n++;
      var pr = productOf(p); var k = pr ? pr.kind : (/^Egy[eé]b/.test(p) ? 'nonfuel' : 'other');
      if (k === 'nonfuel') nonFuelFt += r.total || 0;
      if (r.unit === 'db') return;
      kinds[k] = Math.round((kinds[k] + (r.liters || 0)) * 100) / 100;
    });
    return {
      rowCount: rows.length, checksumOk: rows.filter(function (r) { return r.checksumOk; }).length,
      status: { ok: rows.filter(function (r) { return r.status === 'ok'; }).length, javitott: rows.filter(function (r) { return r.status === 'javitott'; }).length, ellenorizendo: rows.filter(function (r) { return r.status === 'ellenorizendo'; }).length },
      totalFt: sum, byProduct: by,
      dieselLiters: kinds.diesel, petrolLiters: kinds.petrol, lpgLiters: kinds.lpg, cngLiters: kinds.cng, nonFuelLiters: kinds.nonfuel, nonFuelFt: nonFuelFt, otherLiters: kinds.other,
      rowCountMatches: header.tranzakciokSzama == null ? null : header.tranzakciokSzama === rows.length,
      grandTotalMatches: header.vegosszeg == null ? null : header.vegosszeg === sum
    };
  }

  return {
    init: init,
    recognize: recognize,
    terminate: terminate,
    preprocess: preprocess,
    parseFuelStatement: parseFuelStatement,
    reviewList: reviewList,
    applyReview: applyReview,
    _internals: { parseRowLine: parseRowLine, solveRow: solveRow, decimalCandidates: decimalCandidates, intCandidates: intCandidates, digitize: digitize },
    get initMs() { return state.initMs; }
  };
});
