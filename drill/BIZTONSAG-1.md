# Biztonsági átnézés 1: C számítómotor és a C-t hívó API-útvonal

- Ág és változat: `c-szamitas`, HEAD `ba0592e`. A sorszámok mind a HEAD-re vonatkoznak.
- Az átnézés közben a munkapéldányban más session nem commitolt módosításokat végzett (`backend/esg/calc/energia.py`, `backend/esg/calc/kozos.py`, `ervenyes_szamlak` és a hiánypótlás). Ezeket nem néztem át. Az offline próbák egy része a munkapéldányon futott, a többi a HEAD-exporton. A megállapításokat érintő sorok mindkettőben azonosak.
- Környezet: Windows 10, Python 3.13.15, fastapi 0.167.0, starlette 1.10.0, pydantic 2.14.4, python-multipart 0.0.34. Tesztpéldány: `http://127.0.0.1:8861`, PID 3824. Nem indítottam és nem állítottam le.
- Módszer: kódolvasás, majd élő kérések a tesztpéldányra (httpx), végül offline próbák a `calc` modulon folyamaton belül. Az élő próbák csak saját futtatást és saját kanári-mappát érintettek. Minden saját futtatást töröltem, a `d9ec7d0e2522` érintetlen (200). A `tools/feltolt.py`-t nem futtattam, külső címre semmi nem ment.
- Jelölés: **ellenőrizve** = lefuttattam és láttam az eredményt. **feltételezés** = kódolvasásból vagy számításból következik, élőben nem próbáltam.
- Súlyosság: Kritikus / Magas / Közepes / Alacsony / Info. Helyi, egyfelhasználós, belépés nélküli eszközként értékelve. Ahol egy weboldal a böngészőn át eléri a helyi portot, azt külön jelzem.

---

## 1. rész: a C-ben (backend/esg/calc): ezt javítjuk most

### C1. Nem véges számok (NaN, ±inf) átmennek a számításon
- **Hely:** `backend/esg/calc/kozos.py:27-43` (`szam()`). Következményei: `energia.py:229-231` (E02), `energia.py:334-335` (G04), `munkaero.py:185-190` (S03), valamint minden `Tetel.mennyiseg` (a `models.py:37` megengedi a NaN-t és az inf-et).
- **Súlyosság:** Közepes. Elrontja a beadandót, és 500-as hibát okoz.
- **Mi a hiba:** a `szam()` a `float()`-ra támaszkodik, ezért elfogadja a `"nan"`, `"inf"`, `"-Infinity"`, `"1e400"` (→ inf), sőt az `"1_000"` (→ 1000.0) bemenetet is. A G04-nél az `if arbevetel` igaz a NaN-ra, így `g03 / nan` = nan.
- **Reprodukció (ellenőrizve, élő):**
  - `00_cegadatok.json`: `{"netto_arbevetel_mft": "nan"}`. A POST 200-at ad, de a G04 `null`, a `kimenet.json` **500**, a `kimenet.csv` sora `G04;nan`.
  - `napelem/napelem.xlsx`, „Helyben felhasznált (kWh)” = `"1e999"`. Az E02 és az E08 `null` a válaszban, a `kimenet.json` 500, a CSV-ben `E02;inf` és `E08;inf`.
  - `hr/ledolgozott_orak.xlsx`, „Ledolgozott óra” = `"nan"`. A `munkaero.py:190` `int(round(nan))` hívása ValueError-t dob, a POST /api/futtatas **500**, és a feltöltés árván marad (lásd A3).
  - Offline: `Tetel(mennyiseg=inf)` esetén az E03 inf, a JSON-szerializálás ValueError.
- **Javaslat:** a `szam()`-ban `x = float(s)`, utána `if not math.isfinite(x): return None`. Az `_`-t tartalmazó szöveget utasítsd el. Védőháló a `gyujto.py:15` `beallit()`-ban: nem véges float esetén ne kerüljön be az érték, helyette megjegyzés és kérdés a cégvezetőnek. A G04-nél `if arbevetel and arbevetel > 0`.

### C2. A cégadatok `telephelyek` mezője típusellenőrzés nélkül
- **Hely:** `backend/esg/calc/valaszmezok.py:29-40`.
- **Súlyosság:** Közepes. Egy elírt `00_cegadatok.json` elviszi a teljes futtatást.
- **Reprodukció:**
  - **Ellenőrizve, élő:** `{"telephelyek": [{"osszterulet_m2": "abc"}]}` → POST /api/futtatas **500** (TypeError a `sum()`-ban), és a mappa árván marad.
  - **Ellenőrizve, offline:** `osszterulet_m2: null` → TypeError. `telephelyek: "szöveg"` vagy `[1]` → AttributeError. `osszterulet_m2: 1e400` (a JSON-ból inf lesz) → T01 = inf, majd a `kimenet.tipusra_igazit` OverflowError-t dob.
- **Javaslat:** `telephelyek = [t for t in (cegadatok.get("telephelyek") or []) if isinstance(t, dict)] if isinstance(..., list) else []`. Az értékek mennek a `szam()`-on át (C1), a `None` kimarad, a nem véges érték kimarad és megjegyzés lesz belőle.

### C3. A cégvezetői válaszok tartomány-ellenőrzés nélkül kerülnek a kimenetbe
- **Hely:** `backend/esg/calc/valaszmezok.py:24-27, 31-32, 36-37`. A gyökérok a `models.py:112-116` (`Optional[int]` korlát nélkül), az 500-as hibát a `kimenet.py:20` adja.
- **Súlyosság:** Közepes. Mérgezett futtatás és hamis beadandó.
- **Reprodukció (ellenőrizve, élő):**
  - `POST /api/futtatas/{fid}/valaszok` `{"korrupcios_birsag_ft": 1000…0}` (401 jegy) → **500**. Utána ugyanerre a futtatásra a `GET /api/futtatas/{fid}`, a `kimenet.json` és a `kimenet.csv` is **500**, mert a `szerver.py:107` a szerializálás előtt elmenti az eredményt. Csak egy új, ép válaszküldés állítja helyre. A `/jelentes` 200, mert az nem hívja a `tipusra_igazit`-et.
  - `{"osszterulet_m2": -5, "korrupcios_eliteles_db": -3}` → 200, és a `kimenet.csv`-ben `T01;-5`, `C01;-3`. A `beepitett_terulet_m2 = 10**12` is átmegy.
- **Javaslat (C):** a `valaszmezok.szamol`-ban tartomány-ellenőrzés: egész, `0 <= x <= 10**12` (a terület, a darab és a forint is). A rossz érték ne kerüljön be, a kérdés maradjon nyitott. **Más modulnak:** a `models.py` `Field(ge=0, le=...)` korlátja, és a `szerver.py:107` csak sikeres szerializálás után írjon a `_FUTASOK`-ba.

### C4. Nullával osztás fordított számlaidőszaknál (KIUGRO_ERTEK)
- **Hely:** `backend/esg/calc/anomaliak.py:83`. A `kozos.py:103-104` `napok()` értéke 0, ha `idoszak_ig = idoszak_tol - 1 nap`.
- **Súlyosság:** Alacsony. Egy rosszul kinyert dátum az egész számítást leállítja.
- **Reprodukció:** offline (ellenőrizve) egy villamos tétel `idoszak_tol="2025-02-01"`, `idoszak_ig="2025-01-31"` adatokkal → ZeroDivisionError a `calc.szamol`-ban. Élőben jelenleg nem érhető el, mert a `extract/pdf.py` még üres listát ad (feltételezés, hogy a B elkészülte után elérhető lesz).
- **Javaslat:** a `targyev_arany` mintájára cseréld meg a fordított végpontokat, vagy `n = napok(...)`, és `if n <= 0: continue`.

### C5. Dátum-túlcsordulás 9999-12-31-nél
- **Hely:** `backend/esg/calc/energia.py:118, 120, 123` (`_hiany_idoszakok`, `date + timedelta`).
- **Súlyosság:** Alacsony.
- **Reprodukció:** offline (ellenőrizve) egy földgáz tétel `2025-01-01 – 9999-12-31` és egy másik `2025-06-01 – 2025-06-30` időszakkal → `OverflowError: date value out of range`. Az élő elérés ugyanúgy a B-n múlik (feltételezés).
- **Javaslat:** a `kozos.datum()` csak egy ésszerű tartományt fogadjon el (például 1990 és 2100 között), a többire `None`.

### C6. Nullával osztás és negatív bér a munkaerő-számításban
- **Hely:** `backend/esg/calc/munkaero.py:157` (J02 `(fa - na) / fa`) és `munkaero.py:96-98` (a negatív alapbér és a negatív heti óra is átmegy).
- **Súlyosság:** Alacsony.
- **Reprodukció:** offline (ellenőrizve) HR-tábla két férfival (alapbér 400 000 és -400 000) és egy nővel → ZeroDivisionError. Élőben ugyanazon az xlsx-úton érhető el, mint a C1 S03-esete, ami élőben 500-at adott (ez az eset feltételezés).
- **Javaslat:** `if fa > 0`, a negatív és a nulla alapbér, illetve heti óra legyen `None`, és jelölje anomália vagy kérdés.

### C7. `tb.fejlec[0]` üres fejlécnél
- **Hely:** `backend/esg/calc/anomaliak.py:129` (a `:108` csak akkor fut, ha van fejléc).
- **Súlyosság:** Alacsony (robusztusság).
- **Reprodukció:** offline (ellenőrizve) `Tablazat(kategoria="flotta", fejlec=[])` → IndexError. Valódi xlsx-ből most nem érhető el (ellenőrizve): az üres lapot a B kihagyja, a ritka lapon a fejléc `oszlop_N` lesz.
- **Javaslat:** `c = oszlop(...) or (tb.fejlec[0] if tb.fejlec else None)`, és `if not c: continue`.

### C8. Teljesítmény: sok tétel és hosszú szöveg (DoS)
- **Hely:** `backend/esg/calc/__init__.py:35, 42` (az `anomaliak.elemez` kétszer fut le: `felismer` és `kerdesek`), `kozos.py:21-24` (`norm`, tételenként kb. tízszer, gyorsítótár nélkül), `anomaliak.py:139-145` (ismeretlen rendszámonként egy kérdés, felső korlát nélkül).
- **Súlyosság:** Alacsony. Egyfelhasználós eszköz, és a futásidő lineáris.
- **Mérés (ellenőrizve, offline):**
  - 3000 üzemanyag-tétel flottalistával 1,5 s, ebből 1,1 s a két `elemez`.
  - 10 000 tétel + 10 000 hulladéksor: 25,6 s, 10 009 kérdés, 6 MB API-JSON.
  - 100 000 tétel + 100 000 sor: 257 s, 100 009 kérdés, 60,7 MB API-JSON, 416 MB memóriacsúcs. Ez párhuzamos terhelés mellett mért, felső becslés.
  - A `norm()` a CPython NFKD-je miatt négyzetes: 100 000 „á” 0,03 s, 300 000 0,5 s, 1 000 000 5,8 és 7,3 s között. Xlsx-cellán át nem érhető el, mert az openpyxl 32 767 karakternél levágja (ellenőrizve: 3 sor 1M karakterrel, calc 0,0 s). PDF-szövegből a B-n át (feltételezés).
- **Javaslat:** egy `elemez` hívás, és a `felismer` meg a `kerdesek` ennek az eredményéből dolgozzon. A `norm` kapjon `functools.lru_cache`-t, és vágja le a bemenetet (például `str(s)[:500]`), mert csak rövid fejléceket és címkéket hasonlít. A kérdések száma legyen korlátozva (például 50 + egy összesítő kérdés). A `reszletek[*].forrasok` listát az API-válaszban érdemes csonkolni (ez más modul).

### C9. Kulcsütközés a flottakérdéseknél
- **Hely:** `backend/esg/calc/anomaliak.py:137-145` (`egyeb.flotta_{norm(rsz)}`) és `anomaliak.py:186-188`.
- **Súlyosság:** Alacsony (adatintegritás).
- **Mi a hiba:** a `norm` mindent eldob, ami nem ASCII betű vagy szám. Az `ABC-123` és az `abc 123` ugyanazt a kulcsot kapja, a cirill vagy egyéb ékezetes rendszám (`ЖЖ123` → `123`), illetve a csak írásjelből álló érték (`flotta_`) is ütközhet. Egy válasz így több járműre szóló kérdést is elnémít, a `latott` halmaz miatt a második kérdés meg sem jelenik (feltételezés, kódolvasásból).
- **Javaslat:** a kulcs legyen `flotta_<norm>_<rövid hash az eredeti rendszámból>`, vagy a kérdés sorolja fel az összes eredeti írásmódot.

### C-ben ellenőrizve, rendben
- **Regex-katasztrófa (ReDoS) nincs** (ellenőrizve, mért). `kozos.datum()` (`kozos.py:54`): 1M karakteres ellenséges minták (`"0000-"+szóközök`, `"1234."` ismételve, csupa számjegy) 0,06 és 0,12 s között. `hulladek.KEZELES` (`hulladek.py:50`): `"R "` ismételve és `"R"+szóközök` 1M hosszon 0,12 és 0,14 s között. A `szam()` regexet nem használ (1M számjegy 0,007 s). Mindegyik lineáris.
- **`Valaszok.egyeb`** (ellenőrizve): a C csak tagságot vizsgál (`anomaliak.py:188`), értéket nem használ és nem tárol. A `Kimenet` nem őrzi meg a válaszokat, így injekciós út nincs. A 200 000 kulcs 0,9 s, az 5000 mély egymásba ágyazás 400 (a pydantic rekurziós korlátja).
- **Speciális karakterek a kérdés- és képletszövegekben** (ellenőrizve): a C nyersen illeszti a rendszámot és a fájlnevet a `Kerdes.kerdes`-be és a képletbe (`anomaliak.py:144`, `energia.py` képletei). Ez JSON-ban biztonságos, a React kiírja, a `jelentes.html_jelentes` escape-el (lásd A8). A CLI stderr-re írt CR/LF csak naplóhamisítás, itt nem kockázat.
- **Külső szolgáltatás:** a C-ben nincs (sem LLM, sem hálózat, `git grep` ellenőrizve). Az LLM csak a `/api/allapot`-ban jelenik meg, konfigurációolvasásként. A C nem naplóz.

---

## 2. rész: más modulban (API, kimenet, extract, jelentes): a csapatnak

### A1. Tetszőleges fájlírás a feltöltött fájl nevén át (útvonal-kiszökés)
- **Hely:** `backend/esg/api/szerver.py:35-40` (`_biztonsagos_ut`) és `szerver.py:92-96`.
- **Súlyosság:** **Kritikus**.
- **Mi a hiba:** a `_biztonsagos_ut` csak a `..`, `.` és `/` részeket szűri. Windowson a `C:` meghajtó-előtag megmarad, és a `Path / "C:/…"` összefűzés abszolút utat ad. Az UNC-előtag (`//host/share`) szintén megmarad. Linuxon (Dockerben) a `PurePosixPath("//etc/x").parts` = `('//','etc','x')`, és a `//` nincs a szűrőben, tehát ott is kiszökik.
- **Reprodukció:**
  - **Ellenőrizve, élő:** multipart `filename="C:/Users/LENOVO/AppData/Local/Temp/claude/s/621536366677/scratchpad/drill-b/kanari_iras/pwn.txt"` → 200, és a fájl a feltöltési mappán **kívül** létrejött. A futtatás fájllistája üres, a felhasználó semmit nem lát belőle. A visszaperjeles változatot (`C:\…`) a python-multipart a fájlnévre vágja, az nem szökik ki.
  - **Ellenőrizve, offline:** `\\server\share\x` és `//server/share/x` → `\\server\share\x`. Linuxon `//etc/cron.d/x` → `//etc/cron.d/x`.
  - **Feltételezés:** UNC úttal a gép SMB-n kifelé csatlakozik (NTLM-hash szivárgás), az indítópultba írt fájllal pedig kódfuttatás. A multipart POST „egyszerű kérés”, előkérés (preflight) nincs, így bármely meglátogatott weboldal elküldheti a 127.0.0.1:8861-re. A CORS csak a válasz olvasását tiltja. Az újabb Chrome helyihálózat-védelme ezt blokkolhatja, a Firefox nem. Dockerben a `USER esg` korlátozza a hatást.
- **Javaslat:** részenként `re.fullmatch(r"[\w .\-()áéíóöőúüűÁÉÍÓÖŐÚÜŰ]+", r)`, a kettőspont és a vezető `//` tiltva. Az összefűzés után legyen kötelező a `cel.resolve().is_relative_to(mappa.resolve())` ellenőrzés, különben 400. Érdemes a feltöltésre CSRF-védelmet tenni (például kötelező egyedi fejléc, amit egyszerű kérés nem küldhet).

### A2. Tetszőleges mappa törlése a DELETE /api/futtatas/{fid} végponton
- **Hely:** `backend/esg/api/szerver.py:143-148`.
- **Súlyosság:** **Kritikus**.
- **Mi a hiba:** a `fid`-et a kód nem veti össze a `_FUTASOK`-kal és a formátumával sem, csak a `_biztonsagos_ut`-on megy át (lásd A1). A `%5C` (`\`) dekódolva perjel lesz, a `C:` megmarad.
- **Reprodukció:**
  - **Ellenőrizve, élő:** `DELETE /api/futtatas/C%3A%5CUsers%5CLENOVO%5CAppData%5CLocal%5CTemp%5Cclaude%5Cs%5C621536366677%5Cscratchpad%5Cdrill-b%5Ckanari_torles` → `200 {"torolve": "C:\\Users\\…\\kanari_torles"}`, és a kanári-mappa almappástul törlődött.
  - **Ellenőrizve, offline (élőben szándékosan nem futtattam):** `DELETE /api/futtatas/C:` → a cél maga a `FELTOLTES` gyökér, vagyis minden futtatás feltöltése törlődne.
  - **Ellenőrizve, élő:** egy nem létező fid 200-at ad (`nincs_ilyen_fid`), a `a%00b` 500-at. A `..%2F..` 404, a `%2e%2e` és a `%2e` 400.
  - **Feltételezés:** böngészőből idegen oldal nem éri el, mert a DELETE előkérést igényel, és a CORS csak az 5173-as portot engedi. Helyi folyamat vagy szkript viszont igen.
- **Javaslat:** `if not re.fullmatch(r"[0-9a-f]{12}", fid): raise HTTPException(404)`, plusz `is_relative_to(FELTOLTES)`. Ismeretlen fid-re 404.

### A3. Árva feltöltések hibás futtatás után (adatvédelem)
- **Hely:** `backend/esg/api/szerver.py:89-99`.
- **Súlyosság:** Közepes.
- **Mi a hiba:** a fájlok a lemezre kerülnek, mielőtt a `futtat()` vagy a `Valaszok.model_validate_json` lefutna. Kivételnél nincs takarítás, a fid nem jut vissza, így a felhasználó a felületről nem tudja törölni a feltöltött cégdokumentumokat.
- **Reprodukció:** ellenőrizve, élő: a C2 és a C1/S03 esete után a mappa (`486e759e4fb1`, `b3e8c29bffba`) a lemezen maradt. Ezeket utólag töröltem. Feltételezés (kódolvasásból): hibás `valaszok` JSON a formban ValidationError, 500, árva mappa.
- **Javaslat:** `try: … except: shutil.rmtree(mappa); raise`, vagy 422 a fid-del és a hibaüzenettel. A `Valaszok`-ot a mentés előtt ellenőrizd.

### A4. Nincs méret- és mennyiségi korlát
- **Hely:** `backend/esg/api/szerver.py:86-99` és `102-108`.
- **Súlyosság:** Közepes (DoS, lemez telítése).
- **Reprodukció:** ellenőrizve, élő: 50 MB-os `egyeb` érték → 200 (1,2 s). 200 000 kulcs → 200 (0,9 s). Feltételezés: a fájlok száma és mérete korlátlan, így a lemez betelhet. A `_FUTASOK` a memóriában korlátlanul nő.
- **Javaslat:** kéréstörzs-korlát (például 50 MB feltöltés, 1 MB válasz-JSON), legfeljebb 500 fájl, `egyeb` legfeljebb 200 kulcs és 2000 karakteres értékek, a `_FUTASOK` korlátja (LRU).

### A5. A szerializálás hibája mérgezi a futtatást
- **Hely:** `backend/esg/kimenet.py:11-23` és `backend/esg/api/szerver.py:107`.
- **Súlyosság:** Közepes (lásd C3, ott a reprodukció).
- **Javaslat:** a `tipusra_igazit` legyen hibatűrő (nem véges érték vagy túlcsordulás esetén 0 és megjegyzés). A `szerver.py:107` csak sikeres `_valasz()` után írjon a `_FUTASOK`-ba.

### A6. Következetlen NaN-kezelés a kimenetekben
- **Hely:** `backend/esg/api/szerver.py:129-140` és `kimenet.py:36-46`.
- **Súlyosság:** Alacsony.
- **Mi a hiba (ellenőrizve, élő):** ugyanaz a NaN vagy inf a fő válaszban `null` (a FastAPI szerializálója miatt), a `kimenet.json`-ban 500 (a Starlette `allow_nan=False`), a `kimenet.csv`-ben `nan` vagy `inf` szöveg. Utóbbi hibás beadandó. A gyökérok a C1.
- **Javaslat:** a C1 javítása után nem fordul elő. A `csv_szoveg` utasítsa el a nem véges értéket.

### A7. CSV-injekció a kimenet.csv-ben
- **Hely:** `backend/esg/kimenet.py:36-46`.
- **Súlyosság:** Info. Ma nem kihasználható.
- **Ellenőrizve, élő és offline:** minden cella szám, logikai érték, katalógusbeli anomáliakód vagy cégazonosító. A cégazonosítót a `katalogus.ceg_azonosito` katalógus-id-re, kétjegyű számra vagy `"04"`-re kényszeríti: az `"azonosito": "=cmd|' /C calc'!A0"` → `#ceg;04`. A `-5` kezdetű cella sima szám, nem képlet.
- **Javaslat (védekező):** a nem numerikus, `= + - @ \t \r` kezdetű cellák elé `'` kerüljön. A `;` és az új sor legyen tiltva, ha a cégazonosító valaha szabad szöveg lesz (a CLI `--ceg` ma megbízható bemenet).

### A8. XSS a jelentésben
- **Hely:** `backend/esg/jelentes.py:118-196` és `frontend/src/App.jsx`.
- **Súlyosság:** Info. Nem kihasználható.
- **Ellenőrizve:** offline `<script>` és `onerror=` hasznos teherrel a cégnévben, a fájlnévben, a lapnévben, a rendszámban, a megjegyzésben és a figyelmeztetésben: a `html_jelentes` mindent escape-el, nyers tag nincs a kimenetben. Élőben a `/api/futtatas/{fid}/jelentes` `application/json`-t ad (a nyers `<script>` csak JSON-szöveg). A frontend React, `dangerouslySetInnerHTML`, `innerHTML` és `v-html` nincs benne (grep). A `html_jelentes`-t csak a CLI hívja.

### A9. Ritka xlsx felfúvódása beolvasáskor
- **Hely:** `backend/esg/extract/xlsx.py:43-46` (`[tuple(r) for r in ws.iter_rows(...)]`).
- **Súlyosság:** Alacsony (DoS).
- **Reprodukció:** ellenőrizve, offline: egy 4,8 KB-os xlsx egyetlen cellával a 20 000. sor 2000. oszlopában 5,6 s beolvasás (2000 fejléc-oszlop) és 1,6 s calc. A 2000×200-as változat 0,3 s. Feltételezés: az `XFD1048576` cellával (1M sor × 16 384 oszlop) ugyanez a pár KB-os fájl több tíz perc CPU-t köt le.
- **Javaslat:** a `ws.max_row` és `ws.max_column` ellenőrzése a beolvasás előtt (például legfeljebb 50 000 sor és 200 oszlop), különben a fájl hibás és kimarad.

### A10. Titkok és naplók
- **Súlyosság:** Info. Rendben.
- **Ellenőrizve:**
  - `.env` nincs a munkapéldányban, és a git-történetben sem szerepelt soha (`git log --all`). A `.gitignore` tartalmazza.
  - A `.env.example` `HACKX_KOD=` és `LLM_API_KEY=` sora üres.
  - A `HACKX_KOD`-ot csak a `tools/feltolt.py` olvassa. Az LLM-kulcs csak az LLM-hívás fejlécébe kerül, és a C/API-útvonalon nincs LLM-hívás.
  - Az API 500-as válasza csak „Internal Server Error”, stack trace nem szivárog. Az uvicorn hozzáférési naplója csak az útvonalat (a fid-et) írja.

---

## Összesítő tábla

| # | Modul | Fájl:sor | Súlyosság | Állapot | Rövid leírás |
|---|---|---|---|---|---|
| A1 | API | szerver.py:35-40, 92-96 | Kritikus | ellenőrizve (élő, kanári); UNC/CSRF feltételezés | Tetszőleges fájlírás `C:/…` vagy `//…` fájlnévvel |
| A2 | API | szerver.py:143-148 | Kritikus | ellenőrizve (élő, kanári); `C:` offline | DELETE tetszőleges mappát töröl, `C:` = minden futtatás |
| C1 | **C** | kozos.py:27-43; energia.py:229-231, 334-335; munkaero.py:190 | Közepes | ellenőrizve (élő) | NaN és inf átmegy: null, 500, `nan` a CSV-ben |
| C2 | **C** | valaszmezok.py:29-40 | Közepes | ellenőrizve (élő + offline) | Rossz `telephelyek` → 500 |
| C3 | **C** (+models, kimenet, API) | valaszmezok.py:24-37; models.py:112-116; kimenet.py:20; szerver.py:107 | Közepes | ellenőrizve (élő) | Negatív és óriási válasz; 10**400 mérgezi a futtatást |
| A3 | API | szerver.py:89-99 | Közepes | ellenőrizve (élő) | Árva feltöltés 500-as hiba után |
| A4 | API | szerver.py:86-108 | Közepes | részben ellenőrizve | Nincs méret- és mennyiségi korlát |
| A5 | kimenet + API | kimenet.py:11-23; szerver.py:107 | Közepes | ellenőrizve (élő) | Szerializálási hiba után beragadt 500 |
| C4 | **C** | anomaliak.py:83 | Alacsony | ellenőrizve (offline); élő elérés feltételezés | Nullával osztás fordított időszaknál |
| C5 | **C** | energia.py:118-123 | Alacsony | ellenőrizve (offline) | Dátum-túlcsordulás 9999-12-31-nél |
| C6 | **C** | munkaero.py:96-98, 157 | Alacsony | ellenőrizve (offline) | J02 nullával osztás, negatív bér |
| C7 | **C** | anomaliak.py:129 | Alacsony | ellenőrizve (offline); xlsx-ből nem érhető el | Üres fejléc → IndexError |
| C8 | **C** | __init__.py:35, 42; kozos.py:21-24; anomaliak.py:139-145 | Alacsony | ellenőrizve (mért) | Kétszeres `elemez`, korlátlan kérdés, négyzetes NFKD |
| C9 | **C** | anomaliak.py:137-145, 186-188 | Alacsony | feltételezés (kódolvasás) | Rendszám-kulcs ütközés |
| A6 | API + kimenet | szerver.py:129-140; kimenet.py:36-46 | Alacsony | ellenőrizve (élő) | NaN háromféleképpen jelenik meg |
| A9 | extract (B) | xlsx.py:43-46 | Alacsony | ellenőrizve (offline); extrapoláció feltételezés | Ritka xlsx felfúvódás |
| A7 | kimenet | kimenet.py:36-46 | Info | ellenőrizve | CSV-injekció ma nem lehetséges |
| A8 | jelentes + frontend | jelentes.py:118-196 | Info | ellenőrizve | XSS nincs |
| A10 | repó, naplók | .gitignore, .env.example | Info | ellenőrizve | Titok nincs a repóban és a naplóban |
| (C) | **C** | kozos.py:54; hulladek.py:50 | Info | ellenőrizve (mért) | ReDoS nincs, lineáris |

## Javítási sorrend a C-ben

1. **C1:** véges szám a `szam()`-ban, plus védőháló a `Gyujto.beallit()`-ban.
2. **C3, C2:** a válaszok és a telephelyek ellenőrzése.
3. **C4, C5, C6, C7:** nullával osztás, dátum és fejléc őrfeltételei.
4. **C8:** egy `elemez` hívás, `norm` gyorsítótár és levágás, kérdéskorlát.
5. **C9:** egyedi kérdéskulcs.

Mindegyikhez érdemes egy negatív tesztet tenni a `backend/tests/test_calc.py`-ba (NaN-cella, fordított időszak, 9999-es dátum, negatív bér, üres fejléc).

## Próbaszkriptek (scratchpad, nem a repóban)

`C:\Users\LENOVO\AppData\Local\Temp\claude\s\621536366677\scratchpad\drill-b\`:

- `api_elo.py` és `api_nan.py`: élő API-próbák. Csak saját futtatás és kanári-mappa, a végén takarítás.
- `c_offline.py`, `c_profil.py`, `xlsx_hosszu.py`, `xlsx_ritka.py`, `xlsx_ures_fejlec.py`, `norm_resz.py`, `ut_proba.py`: offline próbák.
- `head\backend`: a HEAD-export.
- Kimenetek: `api_elo.out`, `c_offline.out`.
