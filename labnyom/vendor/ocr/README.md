# Offline OCR assets (LabnyomOCR)

- `ocr-assets.js` (generated, ~4.6 MB) defines `self.LabnyomOCRAssets = {format:"gzip-base64", coreJs, wasm, lang:{hun}}`
  (tesseract.js-core 5 `tesseract-core-simd-lstm` loader + wasm, tessdata_fast `hun.traineddata`, all gzip+base64).
  Regenerate: `node vendor/ocr/build-assets.js [path/to/tesseract.js-core]`.
- Build: inline `<script>` **ocr-assets.js first, then `src/ocr.js`** (global `LabnyomOCR`). No other files needed at runtime.
- Runtime: assets are gunzipped with `DecompressionStream`, the core loader + worker code run in a **Blob worker**,
  wasm passed as `wasmBinary`, traineddata written into the Emscripten FS. No fetch, no network; works from file://.
- Required CSP: `script-src 'unsafe-inline' 'wasm-unsafe-eval'; worker-src blob:` (connect-src not needed).
- Tests: `node test/ocr/make_test_html.js` then `CHROME=... NODE_PATH=<playwright-core> node test/ocr/run_headless.js`;
  `node test/ocr/reparse.js raw_ocr_result.json x` re-runs the parser on saved OCR output.

## Fuel statements – API shape
- `r = await LabnyomOCR.recognize(img)` → `{lines, altLines, lineBoxes, confidence, skewDeg, width, height, timing}`.
  Rows that are not a clean read are OCR'd again (digits only, one line, whole strip + each column) inside recognize.
- `res = LabnyomOCR.parseFuelStatement([r1, r2, r3])` (pass recognize results, or plain `string[][]`) →
  `{rows, header:{ev,honap,tranzakciokSzama,vegosszeg,kivonatSzama}, problems, reconciliation, summary}`.
  row = `{date:"2025.08.01.", station, plate, product, liters, unitPrice, total, checksumOk, confidence,
  page, line, bbox:{page,x,y,w,h} (original image px), status:"ok"|"javitott"|"ellenorizendo", reasons[], how, alternatives[], raw}`.
- `LabnyomOCR.reviewList(res)` → `[{index, page, bbox, reasons, raw, fields:{date,plate,product,liters,unitPrice,total}, alternatives}]`.
- `LabnyomOCR.applyReview(res, index, fields)` → re-checks the checksum, sets status "ok", updates summary and reconciliation.
