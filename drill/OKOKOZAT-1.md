# Ok-okozati ellenőrzés 1: C számítómotor (ág: c-szamitas)

Dátum: 2026-12-11, 19:10-19:35. Vizsgált kód: `backend/esg/calc/*`, `models.py`, `api/szerver.py`, `extract/*`,
a frontend-ág `frontend/src/App.jsx`. A projekt forrásaihoz nem nyúltam, folyamatot nem indítottam és nem állítottam le.
A 8861-es példányon csak egy GET futott. Minden más mérés folyamaton belül történt (saját szkript, saját FastAPI TestClient).

Előrejelzések: 19:21-kor rögzítve, az első mérő parancs előtt (E1-E14), 19:27-kor kiegészítve (E15-E18), amikor még
csak az E1-hez tartozó GET futott le. Az előrejelzés-fájl és a mérő szkriptek:
`C:\Users\LENOVO\AppData\Local\Temp\claude\s\621536366677\scratchpad\drill-c\` (elorejelzes.md, kiserlet.py,
kiserlet2.py, eredmeny.txt, eredmeny2.txt). Ami a mérés előtt már látszott: a kód szövege (pdf.py és ocr.py `return []`,
az `egyeb`-et csak a kérdésszűrő olvassa). A futási következményeket akkor még nem láttam.

Kiinduló állapot: `tests/test_calc.py` 20/20 zöld (a 01-03 mintacégen 30/30 pont). Ez a teszt kézzel írt
`fixtures/tetelek_0X.json`-ból táplálja C-t, a valódi B-kinyerést kikerüli.

Minősítés: a motor determinisztikus, ezért egy találat **igazolt**, ha a hiba a beavatkozással előáll, nélküle (alapállapot)
nem, és közben semmi más nem változott. Minden kísérlet ugyanahhoz az alapállapothoz mér (01-es fixture + valódi xlsx +
`peldak/valaszok/01.json`: E01 = 78,512 MWh, E03 = 402,44 MWh, V01 = 733 m³).

---

## Ok-okozati lánc

A teljes út egy számlaadattól a beadott számig:

```
PDF/JPG számla
  -> B: extract.beolvas -> pdf.pdf_tetelek / ocr.kep_tetelek -> Tetel     [MEGSZAKAD: csonk, [] jön vissza, hiba nélkül]
  -> C: energia.sorozat: ervenyes_szamlak (helyesbítő) -> kwh() (MJ/GJ/m³) -> targyev_arany (napok aránya)
        -> _hiany_idoszakok -> mérőállásos pótlás                            [nincs duplikátumszűrés, nincs ép-e vizsgálat]
  -> Gyujto.beallit(mező, érték, képlet, források)                            [hiányzó mező: _alap() 0/False, képlet nélkül]
  -> anomaliak.elemez -> Talalat(kod, leiras, Kerdes(kulcs="egyeb.<id>"))      [a pótolhatóságot külön, másképp dönti el]
  -> Kimenet.kerdesek -> UI (App.jsx) -> POST /api/futtatas/{id}/valaszok      [a UI "egyeb.x" felső szintű kulcsot küld: elnyelve]
  -> Valaszok.egyeb -> csak anomaliak.kerdesek() olvassa, hogy a kérdést eltüntesse   [ZSÁKUTCA: számot, jelentést nem érint]
```

Az alábbi 13 találat súlyosság szerint. Mindegyiknél a skill hét lépése.

### 1. KRITIKUS: B nem ad tételt, és ez csendben nullává válik (E1)

1. **Megfigyelés:** a 8861-es példányon a `d9ec7d0e2522` futtatás (01-es cég, 44 fájl, ebből 40 PDF) `tetelek_szama = 0`,
   E01-E11, G01-G04, V01 mind 0, `figyelmeztetesek = []`, minden fájl `feldolgozva: true, hiba: null`. A májusi hiányzó
   villanyszámla kérdése sincs a listában.
2. **Feltételezett ok és mechanizmus:** `extract/pdf.py` `pdf_tetelek` és `extract/ocr.py` `kep_tetelek` csonk
   (`return [], False` / `return []`) a `c-szamitas`, `main` és `frontend` ágon is. Mivel nem dob kivételt, a `beolvas`
   sikeresnek könyveli a fájlt, ezért figyelmeztetés sem keletkezik. C üres listát kap, az összeg 0.
3. **Alternatíva:** a 8861 más kódból fut (egy másik klónban kész B), és a 0 csak ennek a futtatásnak a sajátja.
4. **Előrejelzés (19:21):** ha az ok igaz, a folyamaton belüli `extract.beolvas(01)` is 0 tételt ad 40 PDF-re; ha az
   alternatíva, ott tételek jönnek.
5. **Legkisebb teszt:** `extract.beolvas` a 01-es mappán, saját folyamatban.
6. **Mért eredmény:** `tetelek 0, figyelmeztetesek [], pdf-ek 40`. Egyezik a 8861 állapotával.
7. **Frissített vélemény: igazolt.** A 21:50-es 04-es futtatás (PapírPont Nyomda) a mostani kóddal az E, G és V01 mezőben
   15+1 nullát ad be, anomália és kérdés nélkül. A `docs/LEADAS.md` 4. pontja a `FIGYELEM:` sorokra hivatkozik, de ilyen
   sor ebben az esetben nem keletkezik. A 30/30 nem mond semmit erről, mert a teszt B-t kikerüli.

### 2. KRITIKUS: üres sorozatból nincs hiány-jelzés, a hiányzó bemenet érvényes 0 vagy hamis lesz (E2, E11)

1. **Megfigyelés:** `calc.szamol([], ...)` eredménye E01 = 0, E08 = 0, anomália nincs, energia-kérdés nincs (csak a 9 P/C/T03
   kérdés). Válaszok nélkül C01, C02, P01-P06, T03 értéke 0/False, és ezeknek nincs sem `reszletek`, sem `forrasok` bejegyzése.
   A 8861-es futtatásban ugyanígy hiányzik a képlet C01, C02, P02, P04, P05, P06, T03, V01 mellől.
2. **Ok és mechanizmus:** `calc.szamol` a be nem állított mezőt `_alap()`-pal tölti (0 vagy False), és a `kimenet.tipusra_igazit`
   ugyanígy `bool(None) = False`-t ír. `_hiany_idoszakok` üres listára `[]`-t ad, így a "nincs egy számla sem" eset nem
   HIANYZO_SZAMLA. A beadandóba tehát bemenet nélküli, de érvényesnek látszó szám kerül.
3. **Alternatíva:** a nulla szándékos és helyes (a cégnek tényleg nincs gáza, nincs ISO-ja).
4. **Előrejelzés:** ha az ok igaz, a nulla mellett nincs képlet/forrás, és nincs kérdés, ami a hiányt jelezné. Ha az alternatíva,
   lenne "nincs ilyen fogyasztás" képlet vagy forrás.
5. **Teszt:** üres tétellista és üres `Valaszok()` a 01-es táblákkal.
6. **Eredmény:** lásd 1.; 9 mező képlet és forrás nélkül 0/False.
7. **Vélemény: igazolt.** A "nincs adat" és a "nulla" állapot nem különül el. A P-mezőknél a megválaszolatlan kérdés hamis
   állításként kerül a beadandóba ("nincs ISO 14001"). A formátum ezt megengedi, de a lánc szerint ez bemenet nélküli kimenet.

### 3. MAGAS: a cégvezetői válasz zsákutca: semmit nem változtat, sehol nem jelenik meg (E3, E3b, E3c, E18)

1. **Megfigyelés:** a 01-es cégen a `egyeb.hianyzo_villamos_2025_05` válasza ("6000", 6000, "Nem hiányzik, 9000 kWh volt",
   vagy nincs válasz) mellett E01 különbsége mind a négy esetben pontosan 0,0. Ha a mérőállásokat törlöm (nem pótolható lyuk),
   a 6500-as számválasz mellett is 72,236 marad E01, különbség 0,0. Egyedi jelölőszöveg ("QXJELOLO-6543") válaszként: nincs benne
   a Kimenetben, a HTML-jelentésben, a VSME-ben és a kérdőívben sem. Ismeretlen kulcs (`egyeb.barmi`) hiba nélkül elfogadva.
2. **Ok és mechanizmus:** `Valaszok.egyeb`-et a kódban egyetlen hely olvassa: `anomaliak.kerdesek()`, és csak annyit néz, hogy
   a kulcs benne van-e (`if kulcs not in valaszok.egyeb`). A C-TERV szerint "a szám ettől nem változik, a válasz a jelentésbe
   kerül", de a Kimenetben nincs mező a válaszoknak, a `jelentes.py` nem kapja meg őket. A válasz tehát csak eltünteti a kérdést.
3. **Alternatíva:** a válasz egy másik úton (frontend, jelentés-végpont) mégis megjelenik; vagy a "6000" valahol számként hat.
   (Az első mérésnél a "6000" részszövegként a kimenetben is szerepelt, ezért ismételtem egyedi jelölővel: az mindenhol hiányzik,
   tehát az első találat véletlen számegyezés volt.)
4. **Előrejelzés (E3):** ΔE01 = 0, a válasz szövege sehol, a kérdés eltűnik.
5. **Teszt:** négy válaszváltozat, majd nem pótolható lyuk számválasszal, majd egyedi jelölő.
6. **Eredmény:** ΔE01 = 0,0 mindenhol; a kérdés válasz után eltűnik; a jelölő 0 helyen.
7. **Vélemény: igazolt.** Mind a négy kérdéses helyzet ugyanoda fut: (a) számmal érkező válasz a hiányzó hónapra: nincs hatása,
   pedig a módszertan szerint "ha erre nincs mód, a hiányt jelezni kell" és ez az egyetlen út a pótlásra; (b) a dokumentumnak
   ellentmondó válasz: nem észlelt, nem jelzett; (c) a pótolt hónapra is kérdez ("Mi történt vele?"), pedig a válasz semmit nem
   változtat, és a jelentésbe sem jut el: kérdés cél nélkül. A `Kerdes.tipus` "szoveg", tehát számot nem is vár.

### 4. MAGAS: a UI más kulcsformát küld, mint amit az API vár; a kérdésből nincs kiút (E4, E4b)

1. **Megfigyelés:** a frontend (`App.jsx`, `Kerdesek`) a választ `v[q.kulcs]`-ba teszi, vagyis `{"egyeb.hianyzo_villamos_2025_05": 6000}`
   felső szintű kulccsal küldi. A végpont 200-at ad, `egyeb = {}`, a kérdés nyitva marad.
2. **Ok és mechanizmus:** a `Kerdes.kulcs` pontozott útvonal ("egyeb.<id>"), a Valaszok viszont beágyazott `egyeb` objektumot
   vár. A pydantic alapból elnyeli az ismeretlen mezőt (nincs `extra="forbid"`), így nincs 422. A UI a "szoveg" típusú kérdést
   ráadásul számmezőként rajzolja ki.
3. **Alternatíva:** a pydantic hibát dob, és a felhasználó legalább látja, hogy rossz a kulcs.
4. **Előrejelzés (E4):** elnyelve, kérdés nyitva.
5. **Teszt:** `Valaszok.model_validate` és TestClient POST a frontend-alakú törzzsel.
6. **Eredmény:** 200, `egyeb={}`, a kérdés nyitva.
7. **Vélemény: igazolt.** A felhasználó minden mentés után ugyanazt a kérdést kapja vissza, hibaüzenet nélkül: ebből az
   állapotból a UI-n nincs kiút.

### 5. MAGAS: mérőcsere vagy rossz mérőállás negatív energiát ad, jelzés nélkül (E9)

1. **Megfigyelés:** ha a júniusi számla nyitó mérőállása 100 (mérőcsere), E01 = -168,864 MWh (alap 78,512), új anomália nincs.
2. **Ok és mechanizmus:** `energia.sorozat` a pótlásnál `kul = b.meroallas_nyito - a.meroallas_zaro`, és ezt előjel- és
   nagyságrend-vizsgálat nélkül hozzáadja. A KIUGRO_ERTEK csak a számlákat nézi, a pótolt sort nem.
3. **Alternatíva:** valahol később (E08, beadás) van negatív-szűrő.
4. **Előrejelzés (E9):** negatív kWh E01-ben, jelzés nélkül.
5. **Teszt:** egy mező átírása a fixture másolatában.
6. **Eredmény:** E01 negatív; a beadandó E08, G02, G03 is ebből számol.
7. **Vélemény: igazolt.** Egy OCR-hiba a mérőállásban (például elhagyott számjegy) ugyanezt okozza.

### 6. KÖZEPES: ugyanaz a tétel kétszer jön, kétszer számít (E5, E5b)

1. **Megfigyelés:** a januári villanyszámla második példánya után ΔE01 = +6,694 MWh (pontosan a számla 6694 kWh-ja), új anomália
   nincs. Egy tankolás (43,47 l) duplán: ΔE05 = +0,4347 MWh, jelzés nincs.
2. **Ok és mechanizmus:** C-ben nincs tétel-azonosság (számlaszám, vagy fájl+oldal+sor). Az egyetlen szűrő az `ervenyes_szamlak`,
   ami csak a helyesbített eredetit ejti ki. A `_hiany_idoszakok` az átfedő időszakot sem jelzi. B a mappa minden fájlját
   beolvassa, tehát ha egy számla PDF-ként és JPG-szkenként is ott van, kétszer jön.
3. **Alternatíva:** számlaszám szerinti szűrés van, és E01 nem változik.
4. **Előrejelzés (E5):** ΔE01 = a számla kWh / 1000, anomália nincs.
5. **Teszt:** egy tétel megkettőzése.
6. **Eredmény:** pontosan az előrejelzett különbség.
7. **Vélemény: igazolt.**

### 7. KÖZEPES: helyesbítő láncban és eltérő írásmódú számlaszámnál dupla számolás (E6, E7)

1. **Megfigyelés:** (a) lánc A <- H1 <- H2 (H2 = H1 + 1000 kWh): ΔE03 = +35,508 MWh, a helyes +1,0 lenne (H1 és H2 is
   beszámít). (b) ha a `helyesbitett_szamlaszam` kisbetűs és szóközzel jön (" kmg-2025-0201003 "), ΔE03 = +42,6 MWh: az eredeti
   42 600 kWh is beszámít, miközben a HELYESBITO_SZAMLA kód kimegy, tehát a jelentés azt állítja, hogy kezelte.
2. **Ok és mechanizmus:** `ervenyes_szamlak` csak azt ejti ki, aminek nincs saját `helyesbitett_szamlaszam`-ja (egy szint), és
   nyers szöveg-egyezéssel keres (nincs normalizálás).
3. **Alternatíva:** a lánc ritka, az írásmód B-n múlik, ezért a gyakorlatban nem jön elő.
4. **Előrejelzés (E6, E7):** dupla számolás mindkét esetben.
5. **Teszt:** egy plusz tétel (lánc), egy mező átírása (írásmód).
6. **Eredmény:** mindkettő dupla.
7. **Vélemény: igazolt** a mechanizmusra; a 04-es cégen való előfordulás **feltételezés**. Ellenpróba (E8): ha csak a
   helyesbítő jön meg, az eredeti nem, ΔE03 = 0,0 és HELYESBITO_SZAMLA jelez: ez az ág helyes. Ha csak az eredeti jön meg,
   a hibás mennyiség (+8,092 MWh) jelzés nélkül számít, ezt a dokumentumokból nem lehet észrevenni.

### 8. KÖZEPES: évhatáron átnyúló lyuk pótlása arányosítás nélkül (E10)

1. **Megfigyelés:** 2024-11-es számla (záró 1000) és 2025-02-es számla (nyitó 1620) között a 620 kWh-s pótlás teljes egészében
   2025-be kerül: E01 = 920 kWh, a napok arányában helyes 300 + 620 × 31/62 = 610 kWh.
2. **Ok és mechanizmus:** `sorozat` a pótolt sort `targyev_arany` nélkül adja hozzá; a lyuk csak akkor esik ki, ha teljesen a
   tárgyéven kívül van. A kérdés kulcsa ráadásul `hianyzo_villamos_2024_12`.
3. **Alternatíva:** a lyukat a tárgyévre vágja.
4. **Előrejelzés (E10):** teljes különbség 2025-ben.
5. **Teszt:** két szintetikus számla.
6. **Eredmény:** 920 a 610 helyett (+310 kWh).
7. **Vélemény: igazolt.**

### 9. KÖZEPES: az anomália szövege "pótoltuk"-ot ír, a szám nem pótolt; a víznél pótlás egyáltalán nincs (E14, E15)

1. **Megfigyelés:** (a) víz Q2 hiányzik, a mérőállás 100 és 220: V01 = 300 (helyes 420), a kérdés szövege: "A mennyiséget a
   szomszédos számlák mérőállásaiból pótoltuk." (b) gáz február hiányzik, mérőállás m³-ben, hőérték nincs: E03 nem pótolt
   (a megjegyzés "Hiányzó időszak"), az anomália szövege mégis "pótoltuk".
2. **Ok és mechanizmus:** a pótolhatóságot két helyen, kétféleképpen döntik el: `anomaliak.elemez` csak azt nézi, van-e két
   mérőállás; `energia.sorozat` az egységet és a hőértéket is. A `hulladek._viz` (V01) egyáltalán nem hívja a pótlást.
3. **Alternatíva:** a víz pótlása szándékosan maradt ki, mert a módszertan csak "havi számlát" említ.
4. **Előrejelzés (E14, E15):** szöveg és szám ellentmond.
5. **Teszt:** két szintetikus sorozat.
6. **Eredmény:** mindkettőnél "pótoltuk" a szöveg, a szám nem pótolt.
7. **Vélemény: igazolt** az ellentmondásra. Az alternatíva a víz pótlására nyitva marad (módszertani döntés), az ellentmondó
   szöveg viszont mindkét esetben hiba: a cégvezető azt olvassa, hogy nincs teendője.

### 10. KÖZEPES: alfajta nélkül a márkás benzin gázolaj lesz (E16)

1. **Megfigyelés:** literben, `alfajta` nélkül: "EVO 95", "Shell FuelSave 95", "Shell V-Power", "MOL EVO 100", "Super 95 E10"
   mind gázolaj; csak a "Benzin 95" benzin.
2. **Ok és mechanizmus:** `uzemanyag_fajta` a benzint csak a "benzin" szóból vagy 95/98/100-zal kezdődő névből ismeri fel, a
   végső ág pedig literes tételnél `gazolaj`. Hatás: E05 helyett E06 (10,0 helyett 9,1 kWh/l), G01-ben 2,66 helyett 2,31 kg/l.
3. **Alternatíva:** B mindig kitölti az `alfajta`-t, így ez az ág nem fut. (Most B csonk, tehát nincs ki kitöltse.)
4. **Előrejelzés (E16):** gázolajnak sorolja.
5. **Teszt:** `energia.elokeszit` hét terméknévvel.
6. **Eredmény:** 5/7 tévesen gázolaj.
7. **Vélemény: igazolt** a mechanizmusra; a 04-es hatás **feltételezés** (a 01-03 mintában csak "Benzin 95", "benzin",
   "Gázolaj" szerepel, ezért a `test_alfajta_nelkul_is_pontos` nem fogja meg).

### 11. ALACSONY: a válasz-POST mindent felülír (E12)

1. **Megfigyelés:** teljes válasz után P03 = True; egy csak `egyeb`-et küldő POST után P03 = False, és a P-kérdések újra nyitottak.
2. **Ok:** a végpont az előző válaszokat nem tárolja, az új `Valaszok` teljes egészében lecseréli. A frontend összefésüli
   (`{...valaszok, ...uj}`), ezért a UI-n nem jön elő; a CLI-n és a drill terheléses lépésénél igen.
3. **Alternatíva:** a végpont összefésül. 4. **Előrejelzés (E12):** felülír. 5. **Teszt:** két POST TestClienttel.
6. **Eredmény:** felülír. 7. **Vélemény: igazolt;** ez a szerződés része lehet, de nincs leírva.

### 12. ALACSONY: a futtatás csak memóriában él (E13)

1. **Megfigyelés:** új folyamatban `GET /api/futtatas/d9ec7d0e2522` -> 404, bár a feltöltött mappa megvan.
2. **Ok:** `_FUTASOK` szótár; a docstring szerint "újraszámolható a mappából", de ilyen kód nincs.
3. **Alternatíva:** induláskor visszatölt. 4. **Előrejelzés (E13):** 404. 5. **Teszt:** TestClient saját importtal.
6. **Eredmény:** 404. 7. **Vélemény: igazolt.** Szerver-újraindítás után a válaszok nem küldhetők be, újra kell tölteni.

### 13. ALACSONY: OCR-hibából nincs kiút (E17)

1. **Megfigyelés:** az API-ban nincs tételt javító végpont (csak futtatás, válasz, lekérdezés, letöltés, törlés), és a
   SZKENNELT_DOKUMENTUM-ból nem lesz kérdés.
2. **Ok:** a "érdemes az értékeket ellenőrizni" szöveg mögött nincs művelet. 3. **Alternatíva:** a válaszokon át javítható
   (nem: lásd 3. találat). 4-6. **Előrejelzés, teszt, eredmény:** a végpontlista (E17) egyezik az előrejelzéssel.
7. **Vélemény: igazolt.** Rosszul olvasott szkennél az egyetlen út a kézi fájlcsere és újrafuttatás.

---

## Közös okok

**K1. A válaszcsatornának nincs fogyasztója (3., 4., részben 9. és 13. találat).** A C-TERV döntése ("a szám ettől nem változik,
a válasz a jelentésbe kerül") csak félig valósult meg: a kérdés létrejön, a válasz csak a kérdést kapcsolja ki. Nincs séma a
kulcsokra és típusokra (ezért nyeli el a UI rossz kulcsát és az ismeretlen kulcsot), nincs Kimenet-mező a válaszoknak (ezért
nem jut a jelentésbe), és nincs szabály, hogy egy számmal érkező válasz mikor pótolhat (ezért a nem pótolható hónapra adott
szám elvész, és az ellentmondás észrevétlen). Egy javítás mindhármat kezeli: típusos kérdés (szám a pótolhatatlan hónapra),
a válasz forrásként a pótolt sorban ("cégvezetői válasz" forrással, anomáliával), és a válaszok listája a jelentésben.

**K2. Nincs tétel-azonossági réteg (6. és 7. találat).** Az egyetlen azonossági szabály az `ervenyes_szamlak` egyszintű,
nyers szöveg-egyezése. Ugyanez okozza a duplikátumot, a lánchelyesbítést és az írásmód-eltérést. Egy közös előszűrő
(normalizált számlaszám, fájl+oldal+sor kulcs, lánc feloldása, átfedő időszak jelzése) mindhármat kezeli.

**K3. A "nincs adat" állapot nullaként halad tovább, és a teszt ezt nem látja (1., 2., részben 5. találat).** A csonk B nem
hibát, hanem üres listát ad; az üres sorozat nem hiány; a be nem állított mező `_alap()` 0/False; a P-mező `bool(None)`.
A 30/30 a kézi fixture-ön mér, tehát a B -> C kapcsolatot egyetlen teszt sem fedi. Ugyanez a minta a negatív pótlásnál:
nincs ép-e vizsgálat, ami a lehetetlen értéket megállítaná.

**K4. Az időszak-logika szét van szórva (8. és 9. találat).** A pótolhatóságot az `energia.sorozat` és az `anomaliak.elemez`
külön dönti el, a víz (`hulladek._viz`) pedig nem használja a `sorozat`-ot. Ezért mond mást a szöveg, mint a szám, és ezért
nincs pótlás a víznél és arányosítás a pótolt soron. Ha minden időszakos sorozat (villamos, gáz, távhő, víz) ugyanazt a
`sorozat`-ot használná, és az anomália annak `potolt`/`hianyzo` listájából épülne, a két forrás nem válhatna el.

## Ami rendben van

- Csak helyesbítő, eredeti nélkül (E8): a helyesbítő számít, HELYESBITO_SZAMLA jelez. Helyes.
- Helyesbítő + eredeti együtt (alapállapot): nem adja össze. Helyes.
- A 01-03 fixture-ön minden mező és anomália egyezik (20/20 teszt).

## Javasolt sorrend 21:50 előtt

1. B: legalább egy szöveges PDF-felismerő (villamos, gáz, víz, üzemanyag-kivonat); addig a csonk dobjon kivételt vagy írjon
   figyelmeztetést, hogy a `FIGYELEM:` sor megjelenjen (K3).
2. C: ha egy időszakos sorozat üres, de a mappában van hozzá fájl, HIANYZO_SZAMLA + kérdés; negatív vagy évhatáron átnyúló
   pótlás jelzése, arányosítás (K3, K4).
3. Válaszcsatorna: a UI `egyeb` objektumba tegye a pontozott kulcsot; `Valaszok` `extra="forbid"`; a válaszok a jelentésbe (K1).
4. Duplikátumszűrő normalizált számlaszámmal (K2).
5. Végpontig tartó teszt: `extract.beolvas` + `calc.szamol` a valódi 01-03 mappán, a fixture nélkül.
