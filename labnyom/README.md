# Lábnyom

ESG-jelentés magyar KKV-knak a saját számláikból – egyetlen fájl, internet nélkül.

A cég mappáját (villany-, gáz-, víz-, üzemanyagszámlák PDF-ben, HR- és hulladék-Excelek, szkennelt képek)
a Lábnyom beolvassa, kiszámolja a VSME alapmodul 54 mutatóját (energia, Scope 1–2 kibocsátás, víz, hulladék,
létszám, balesetek, bérek, szabályzatok), megjelöli a buktatókat (hiányzó vagy helyesbítő számla, MJ/GJ mértékegység,
nem üzemanyag tétel stb.), és minden szám mellé megmutatja, melyik dokumentum melyik sorából jött.

## Használat (3 lépés)

1. **Nyissa meg** a `Labnyom.html` fájlt dupla kattintással (Chrome vagy Edge ajánlott; Safariban és Firefoxban
   is fut, de ott a szkennelt kivonatok több sorát kéri kézi ellenőrzésre).
2. **Húzza rá a cég mappáját** (vagy „Mappa kiválasztása” / „Fájlok kiválasztása” / ZIP). A program kiírja, mit talált
   („48 fájl: 40 számla/PDF, 4 táblázat, 3 szkennelt kép…”); a sérült, jelszavas vagy ismeretlen fájlokat érthetően jelzi és kihagyja. A program felteszi azt a néhány kérdést,
   amire a dokumentumokból nem derül ki a válasz – billentyűzettel: `I` igen, `N` nem, `Enter` tovább.
   A válaszokat a böngésző megjegyzi.
3. **Eredmény**: bármelyik számra kattintva látszik a képlet, a forrástételek és a kiemelt sor az eredeti
   számlán. Letölthető a **Beadandó JSON** (`<ceg>_esg_<cegnev>.json`), a **CSV** és a **PDF jelentés**
   (benne a kitöltött beszállítói kérdőív K01–K22).

**Telepítés: nincs — dupla katt a `Labnyom.html`-re.**

Terjesztés: `dist/index.html` egy apró letöltő oldal (egy „Letöltés” gomb + 3 lépés képekkel), `dist/Labnyom.zip`
a `Labnyom.html` + `OLVASSEL.txt` e-mailhez vagy pendrive-ra. A fejlécben a „0 Ft” mellett a panel megmutatja,
mennyibe került volna ugyanez a futás felhős OCR-rel / LLM-mel (`data/koltseg.json`), és hogy az EU-ban maradna-e az adat.

Önellenőrzés: egy referencia-JSON-t az eredményoldalra húzva (vagy „Önellenőrzés”) megjelenik a becsült
automatikus pontszám és mezőnként a ✓/✗ – ugyanazzal a szabállyal, mint az `ellenorzo.py`
(fél egység tűrés a mező tizedesein, E/G mezők háromszoros súllyal).

„Mi változtatna a legtöbbet?” – a három legnagyobb kibocsátási forrás tCO2e-részesedéssel és egy-egy
számszerű, helyben számolt „mi lenne, ha” (pl. a gázfelhasználás 30%-a hőszivattyúra → −X tCO2e/év).

## Adatvédelem

- **Nincs hálózat.** A fájl szigorú Content-Security-Policy-val indul: `connect-src blob: data:`, nincs külső
  szkript, stílus, betűtípus vagy kép. Minden könyvtár (pdf.js, SheetJS, Tesseract OCR + magyar nyelvi modell)
  bele van építve a HTML-be.
- **Észlelés, jelzés, megakadályozás.** Ha bármi (akár egy könyvtár) adatot próbálna küldeni, a böngésző
  blokkolja, a felület pedig pirosan kiírja: „Megakadályozva: adatküldési kísérlet → *host*”. A `fetch`,
  `XMLHttpRequest`, `sendBeacon` és `WebSocket` hívásokat a program a CSP előtt is elfogja.
  A fejlécben mindig látszik: „Offline · 0 hálózati kérés · minden adat ezen a gépen” – a számot a böngésző
  saját mérése (`PerformanceObserver`) adja. A panelben egy „Próba” gombbal ez élőben bemutatható.
- **Mi történik az adatokkal?** A fájlok csak a böngésző memóriájában vannak; semmi nem kerül szerverre, felhőbe,
  sem EU-n belül, sem kívül. A gépen csak a kérdésekre adott válaszok maradnak meg (`localStorage`, cégenként);
  a letöltött JSON/CSV/PDF oda kerül, ahová a felhasználó menti.
- A `tulajdonosi_valaszok.md` fájlt a program nem olvassa be – ezeket kérdésként teszi fel.

## Megjelenés

A felület a rendszer betűtípusát használja (Macen SF Pro, Windowson Segoe UI), beágyazott betűkészlet nincs.
A fejlécben a Magyar Kereskedelmi és Iparkamara logója látszik (`assets/mkik-logo.png`, az mkik.hu-ról),
a build data URI-ként teszi a fájlba, így ehhez sem kell hálózat.

## Fejlesztőknek

```
npm install
node build.js            # -> dist/Labnyom.html (egyetlen önálló fájl)
node test/run_refs.js    # motor: 3 mintacég + 04-szerű stresszcég, az ellenorzo.py szabályával
node cli.js <cégmappa> --answers valaszok.json --out 04.json   # parancssori tartalékút
node dev/e2e.js          # böngészős végigjátszás (headless Chromium, file://), képernyőképek: deck_assets/
node dev/xbrowser.js firefox|webkit|chromium <mappa>   # böngészők közötti füstteszt
node dev/errors.js <hibás-mappák> <kimenet>            # üres mappa, sérült/jelszavas fájl, rossz ZIP
```

Opcionális Docker (a zsűri kódszempontjához; a termékhez nem kell):

```
docker compose up        # http://localhost:8080 – letöltő oldal; /Labnyom.html az alkalmazás
```

## Szkennelt dokumentumok

A képként érkező üzemanyag-kivonatokat a beépített OCR olvassa (≈3 mp/oldal, a háttérben, amíg a kérdésekre
válaszol). Minden sort aritmetikailag ellenőriz (liter × egységár = összeg), a hibás számjegyeket ez alapján javítja,
végül a sorok összegét a kivonat végösszegével egyezteti. Ha marad eltérés, az „Szkennelt sorok ellenőrzése”
lépés csak a kétes sorokat mutatja, a kivágott képrészlettel együtt.

## Verseny: a rejtett 04-es cég 10 perc alatt

1. Zip kibontása, a `04_…` mappa ráhúzása a `Labnyom.html`-re (Chrome).
2. Kérdések megválaszolása a `tulajdonosi_valaszok.md` alapján (`I`/`N`/`Enter`), a kötelezők nélkül nincs export.
3. Ha megjelenik a szkennelt sorok ellenőrzése: a kétes sorok „Rendben” / javítás.
4. **Beadandó JSON** → feltöltés. Tartalékút: `node cli.js <mappa>` kiírja a hiányzó válaszokat.

## Felépítés

```
src/index.html      felület váza + CSP
src/style.css       megjelenés (+ nyomtatási stílus a PDF jelentéshez)
src/app.js          folyamat: beolvasás, kérdések, eredmény, forráskövetés, export, hálózati őr
src/engine.js       számítási motor (LabnyomEngine) – tiszta függvények, I/O nélkül
src/pdftext.js      pdf.js szövegelemek -> sorok
src/ocr.js          offline OCR (Tesseract, blob workerben) + üzemanyag-kivonat értelmező
vendor/ocr/         beépített OCR-motor és nyelvi modell
data/               mezok.json, kérdőív, emissziós tényezők (beépítve)
build.js            mindent egyetlen HTML-be inline-ol
test/               Node tesztek a mintacégekre
Dockerfile, docker-compose.yml
```

Gépi számítás, nem szakértői tanács — ellenőrizze a forrásokat.
