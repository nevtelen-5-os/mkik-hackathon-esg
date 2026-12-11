# Lábnyom – közös szerződés (minden ágens ehhez igazodik)

Termék: **Lábnyom** – ESG-jelentés KKV-knak a számláikból. EGYETLEN offline HTML fájl (`dist/Labnyom.html`),
dupla katt, bármely böngésző (Chrome/Edge/Safari/Firefox), file:// alól fut, NINCS hálózat, NINCS telepítés.
Minden lib és adat (pdf.js, SheetJS, tesseract core wasm + traineddata) inline-olva a build során.

Csomag: `../csomag/MKIK_ESG_versenyzoi_csomag/` (mintacégek, referencia, modszertan.md, mezok.json, ellenorzo.py).
Rejtett 4. cég: "PapírPont Nyomda Kft." (azonosító "04") – valószínű távhő (GJ), MJ-os gáz, stb. Általánosan kell működni!

## Könyvtár / tulajdon
- `src/pdftext.js`   – ENGINE ágens. pdf.js text items -> layout-szerű sorok (UMD: böngésző + Node).
- `src/engine.js`    – ENGINE ágens. UMD, global `LabnyomEngine`. Tiszta számítás, nincs I/O.
- `src/ocr.js`       – OCR ágens. UMD, global `LabnyomOCR`. Böngészőben tesseract.js/core blob workerrel, memóriából betöltött wasm+traineddata.
- `src/app.js`, `src/index.html`, `src/style.css`, `build.js` – UI ágens. build -> `dist/Labnyom.html`.
- `test/run_refs.js` – ENGINE ágens: Node harness, 3 mintacég vs referencia, mezőnkénti pontszám (ellenorzo.py logika).
- `deck/` – PREZENTÁCIÓ ágens.
- `test/fixtures/04_like/` – STRESSZ ágens.

## Doc (kinyerés kimenete, extract réteg -> engine bemenete)
```
Doc = {
  path: "szamlak/foldgaz/2025-03_foldgaz_szamla.pdf",   // a cégmappán belüli relatív út, '/' elválasztó
  type: "pdf" | "xlsx" | "image" | "json" | "md" | "other",
  pages?: [ { lines: string[] } ],      // pdf: layout-sorok (oszlopok közt >=3 szóköz, mint `pdftotext -layout`)
  sheets?: { [sheetName]: any[][] },    // xlsx: SheetJS sheet_to_json(header:1, raw:true, defval:'')
  json?: object,                        // .json (pl. 00_cegadatok.json)
  ocr?: { pages: [ { lines: string[], confidence: number } ] },   // image: OCR-sorok
  fuelRows?: [ {date, station, plate, product, liters, unitPrice, total, checksumOk, confidence} ] // OCR ágens tölti ki üzemanyag-kivonat képeknél
}
```
A `tulajdonosi_valaszok.md`-t az eszköz NEM olvassa be (szabály) – a kérdéseket a UI teszi fel, a válasz `answers`-be kerül.

## Engine API
```
LabnyomEngine.compute(docs: Doc[], answers: {[qid]: any}, opts?: {cegId?: string}) -> Result
Result = {
  cegId: "01"|"02"|"03"|"04"|null, cegnev: string,
  ertekek: { E01: number, ..., T03: boolean, ... },   // KEREKÍTETLEN, mind az 54
  anomaliak: string[],                                 // mezok.json anomalia_kodok
  anomaliaReszletek: [ {kod, uzenet, fajl} ],
  forrasok: { [mezo]: string },                        // rövid ember-olvasható forrás
  trace: { [mezo]: { keplet: string, tetelek: [ {fajl, hely, ertek, egyseg, megjegyzes?} ] } },
  kerdesek: [ {id, kerdes, tipus: "igen_nem"|"szam"|"szoveg", mezok: string[], valasz?: any, alapertelmezett?: any, kotelezo: bool, ok?: string} ],
  hianyzoValaszok: string[],    // kérdés-id-k, amikre még nincs válasz
  figyelmeztetesek: string[]
}
LabnyomEngine.toSubmissionJSON(result) -> object  // {formatum:"MKIK-ESG-2026", ceg, ertekek (kerekítve a mezok.json szerint), anomaliak, forrasok}
LabnyomEngine.toCSV(result) -> string
LabnyomEngine.FIELDS  // mezok.json mezők (beégetve)
```
Kérdés-id-k (fix): P01..P06, C01, C02, T03, T01, T02 (ha cegadatokban nincs), ARBEVETEL (ha nincs), plusz anomália-specifikusak
(pl. `HIANYZO:<fajl-minta>`, `FLOTTA:<rendszam>`), mindegyik `ok` mezővel indokolva.

## OCR API
```
LabnyomOCR.init({ onProgress }) -> Promise
LabnyomOCR.recognize(blobOrUint8, {onProgress}) -> Promise<{ lines: string[], confidence, words? }>
LabnyomOCR.parseFuelStatement(linesArrays: string[][]) -> { rows: [...fuelRows], header: {tranzakciokSzama?, vegosszeg?}, problems: [] }
```
Ellenőrzés soronként: liters × unitPrice ≈ total (±1 Ft) → checksumOk. Hibás soroknál számjegy-javítási kísérlet.
