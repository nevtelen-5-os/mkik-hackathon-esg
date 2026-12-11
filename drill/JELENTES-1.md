# 100 fős drill, 1. jelentés: a C számítómotor (backend/esg/calc/)

Dátum: 2026-12-11, 19:15 és 19:35 között. Ág: `c-szamitas`, alap: `ba0592e`.

**Fontos:** a drill alatt valaki élőben javította a kódot (a `calc/energia.py`, `kozos.py`, `hulladek.py`,
`anomaliak.py`, `__init__.py` és a `tests/test_calc.py` commit nélkül módosult 19:28 és 19:35 között). Ezért
háromszor mértem: az alapon (v1), 19:31-kor (v2) és 19:34-kor (v3). A sorszámok a v3 állapotra vonatkoznak
(fájl-ujjlenyomatok: energia.py `a41a29491962`, kozos.py `98cbfd308466`, anomaliak.py `201bb68b5411`,
munkaero.py `f6eae1364f01`, hulladek.py `ce39b8029437`, valaszmezok.py `bffec05cffed`, __init__.py `94ddf8b0832c`).
A projekt forrásait nem módosítottam, folyamatot nem indítottam és nem állítottam le. A tesztpéldány
(`d9ec7d0e2522`) válaszait a végén visszaállítottam, és a GET-tel ellenőrizve egyezik az eredetivel.

A drill szkriptjei (a forgatókönyvek számai erre utalnak):
`C:\Users\LENOVO\AppData\Local\Temp\claude\s\621536366677\scratchpad\drill-a\` (`keret.py`, `drill_c.py`,
`drill_c2.py`, `drill_c3.py`, `drill_c4.py`, `api_drill.py`; naplók: `drill_c_v3.log`, `api_eredmeny.json`).
Futtatás: `cd backend && python <útvonal>\drill_c.py`.

Jelölés: **ellenőrizve** = lefuttattam, a mért eredmény a jelentésben áll. **feltételezés** = kódolvasásból
vagy a 04-es cég formátumára vonatkozó becslés, nincs mérve.

## Mit néztem minden futásnál

1. Kivétel nélkül lefut-e a `calc.szamol`.
2. Mind az 54 mező megvan-e, és a nyers `Kimenet.ertekek` típushelyes-e (egesz: int vagy egész float,
   szam: véges szám, logikai: bool).
3. `kimenet.beadando_dict` + szigorú JSON (`allow_nan=False`) + a hivatalos `ellenorzo.validate` hiba nélkül.
4. Csak katalógusbeli anomáliakód.
5. Forgatókönyvenként kézzel számolt elvárt értékek, anomáliák és kérdések.

## Mért számok (v3)

| Mérés | Eredmény |
|---|---|
| Forgatókönyv („vállalkozó”) összesen | 147 (drill_c 136, drill_c2 1, drill_c3 5, drill_c4 5) |
| Kivétellel elszálló futás | 7 / 136 (cégadat 4, anomália 2, munkaerő 1) |
| Nyers típushiba | 4 / 136 (T01/T02 tört; inf; NaN kétszer) |
| Beadandó/JSON formátumhiba | 4 / 136 (inf vagy NaN miatt nem írható szabályos JSON) |
| Értékeltérés a kézi elvárttól | 38 / 136 (v1: 42, v2: 39) |
| Anomáliaeltérés | 4 / 136 |
| Hibátlan | 86 / 136 (v1: 82) |
| A 01–03 mintacég az alapon és 04-szerű átalakítással (gáz MJ-ban, gáz helyett távhő GJ-ban) | 9 / 9 egyezik a referenciával |
| `tests/test_calc.py` a v3 kódon | 25 passed |
| Determinisztika: 02 kétszer | azonos |
| Folyamaton belüli párhuzamosság: 300 futás 100 szálon (01–03, MJ-változattal) | 0 eltérés a soros eredménytől, 29,7–36,2 s |
| 100 000 üzemanyag-tranzakció egy futásban | 8,3 s (v1), 10,8 s (v2) |
| Üzemanyag-osztályozás alfajta nélkül, 31 terméknév | v1: 10 téves, v3: 4 téves |
| API: 500 párhuzamos POST /valaszok (100, 100, 200, 100 egyszerre) | 500 × 200, 0 válasz-keveredés |
| API késleltetés 100 egyidejű kérésnél | p50 0,7–1,7 s, p95 1,3–3,1 s |
| API késleltetés 200 egyidejű kérésnél | p50 2,9 s, p95 5,2 s, max 5,4 s |
| API hibás bemenet (18 eset) | 0 db 500-as; 422/400/404 a várt helyen |
| Üres cégnél képlet és forrás nélküli mező | 39 / 54 |

## A 04-es cég (PapírPont Nyomda) szempontjából a legfontosabb

A 01–03 mintacég MJ-os gázzal és GJ-os távhővel átalakítva **hibátlan** (130_*, 131_*; ellenőrizve), és
a 01-es MJ-os gáz egy hiányzó hónappal, m³-es mérőállással és hőértékkel is helyesen pótolódik (132;
ellenőrizve: 28,608 MWh pótolva, a teljes E03 eltérése 0,008 MWh a referenciától). A valódi kockázat a
hiányzó hónap pótlása a nem kWh-s mérőállásoknál (H1, H2) és az, hogy a B milyen egységben adja a
mérőállást és a mellékmennyiségeket (H3).

## Hibák súlyosság szerint

### Magas

**H1. Távhő GJ-ban: a hiányzó hónap mérőállásból nem pótolódik.**
- Hely: `backend/esg/calc/energia.py:189-208` (`meroallas_potlas`): ha a számla egysége nem kWh, csak a
  hőértékes (m³) ág van; GJ-os mérőállásnál `None`, a hónap kimarad.
- Reprodukció (54_tavho_GJ_hiany_meroallasbol): 11 havi számla 30 GJ, február hiányzik, mérőállás GJ-ban
  folyamatos. Várt E04 = 100,0008 MWh, kapott 91,6674. Érintett mezők: E04, E08, E10, E11, G02, G03, G04 (7 mező).
- A válaszból pótlás (új kód) sem segít: „30 GJ” válasz elutasítva, a puszta „30” 30 kWh-nak számít
  (152; ellenőrizve: E04 91,6674).
- Javaslat: a `meroallas_potlas`-ban egységfüggő ág: `a.egyseg == "GJ"` esetén `kul * 277.78`,
  `"MJ"` esetén `kul / 3.6`, ha a mérőállás-különbség a mennyiséggel egyezik (ugyanaz a próba, mint `_mero_kwh`).
  A `valasz_szam` fogadja el a GJ és MJ utótagot, és váltsa át.
- **ellenőrizve** (kód), a 04-re **feltételezés** (csak akkor számít, ha a 04-nél hiányzik egy távhőszámla).

**H2. Földgáz MJ-ban, mérőállás MJ-ban és van hőérték: a pótolt hónap 9,5-szeres.**
- Hely: `backend/esg/calc/energia.py:201-206`: MJ-os számlánál a mérőállás-különbséget m³-nek veszi, és
  megszorozza a hőértékkel.
- Reprodukció (43_gaz_MJ_hiany_meroallas_MJ_hoertekkel): 11 × 36 000 MJ, július hiányzik, mérőállás MJ-ban
  (a szerződés szerint „ugyanabban az egységben, mint a mennyiség”), hőérték 34,2. Várt E03 = 120 MWh,
  kapott **452 MWh**. Hőérték nélkül (44) nem pótol: 110 MWh.
- Ha a mérőállás m³-ben van és van hőérték, helyes (132, 143). Ha m³-ben van, de nincs hőérték, nem pótol,
  pedig a szomszédos számla MJ / m³ arányából kijön (142; ellenőrizve: 110 a várt 120 helyett).
- Javaslat: a `_mero_kwh` mintájára döntsön a mérőállás egységéről: ha `zaro − nyito ≈ mennyiseg`, a
  mérőállás a mennyiség egységében van (MJ: /3,6; GJ: ×277,78); különben m³, és a hőérték hiányában
  `mennyiseg / (zaro − nyito)` legyen a hőérték.
- **ellenőrizve** (kód); hogy a B melyik egységben adja a gázmérőállást: **feltételezés**.

### Közepes

**K1. Kivétel a cégadatokon (az egész futás elszáll, nincs kimenet).**
- `backend/esg/katalogus.py:46` (hívja `calc/__init__.py:37`): `{"cegnev": null}` → `AttributeError`.
- `backend/esg/calc/valaszmezok.py:34` és `:39`: `telephelyek` objektum lista helyett → `AttributeError`;
  `"osszterulet_m2": null` → `TypeError`; `"1 200"` szöveg → `TypeError`.
- Reprodukció: 03, 05, 06, 07. Javaslat: `_norm(cegadatok.get("cegnev") or "")`; a telephelyeknél
  `szam(t.get(...)) or 0`, és dict esetén `[telephelyek]`.
- **ellenőrizve**. Hogy a 04 cégadata ilyen: **feltételezés**, valószínűtlen (01–03 azonos szerkezetű).

**K2. Nullával osztás egynapos fordított időszaknál.**
- `backend/esg/calc/anomaliak.py:86`: `napok(tol, ig)` = 0, ha `idoszak_ig` = `idoszak_tol` − 1 nap.
- Reprodukció (24): egy villamos tétel `2025-02-01` → `2025-01-31` → `ZeroDivisionError`, a teljes `szamol` elszáll.
- Javaslat: a KIUGRO vizsgálat előtt cserélje meg a fordított dátumokat (mint `targyev_arany`), és hagyja ki a
  `napok <= 0` sort. **ellenőrizve**.

**K3. NaN és végtelen átmegy a kimenetbe, a beadandó nem szabályos JSON.**
- `backend/esg/calc/kozos.py:27-42` (`szam`): float NaN-t és a „nan” szöveget is elfogadja; a `Tetel.mennyiseg`
  sem szűr.
- Reprodukció: 23 (egy villamos tétel `nan`): E01, E08, E10, E11, G02, G03 NaN; 120 (hulladék-cella NaN):
  H01, H03, H07 NaN; 22 (1e306 GJ): inf. `json.dumps(..., allow_nan=False)` ValueError.
- Következmény: az API-n `Starlette JSONResponse` 500-at ad (**feltételezés**, a JSON-kódoló `allow_nan=False`),
  a `kimenet.json_iras` `NaN`-t ír, amit a webes ellenőrző `JSON.parse` elutasít (**feltételezés**).
- Javaslat: `szam` adjon `None`-t, ha `not math.isfinite(x)`; a `Gyujto.beallit` nem véges számot 0-ra
  cseréljen megjegyzéssel. **ellenőrizve** (C-oldal).

**K4. Magyar ezres pont szövegben: 1000-szeres hiba.**
- `backend/esg/calc/kozos.py:36-39`: ha csak pont van, tizedespontnak veszi. `"375.500"` → 375,5.
- Reprodukció: 86 (alapbér szövegként „375.500”): J01 hamis lesz és fölösleges MINIMALBER_ALATT; 102
  (ledolgozott óra „2.925”): S03 34 a 34 227 helyett; 119 (hulladék „1.175” kg): 1,176 t a 2,35 helyett;
  154 (válasz „1.000” kWh): 1 kWh.
- Javaslat: ha pont után pontosan 3 számjegyű csoportok jönnek (`^\d{1,3}(\.\d{3})+$`), ezres elválasztó.
- **ellenőrizve**; számként tárolt xlsx-cellánál nem jön elő (a mintacégeknél számok vannak).

**K5. Összesítő sor dupla számolása.**
- `backend/esg/calc/kozos.py:95-98`: csak az „összesen”, „összes”, „total”, „mindösszesen” kezdetet ismeri.
- Reprodukció: 100 („Éves összesen”) és 101 („Össz.:”): S03 68 454 a 34 227 helyett, S04 a fele; 103
  (címke nélküli SZUM-sor): ugyanez; 115 („Össz.”, „Σ”, „Éves összesen”): H01 8 t a 2 t helyett.
- Javaslat: `"ossz" in norm(v)` vagy `"Σ"`/„szum” bárhol; ha a sor értéke egyenlő a fölötte lévők összegével,
  hagyja ki. **ellenőrizve**.

**K6. Átfedő időszakok: hamis lyuk és hamis pótlás, éves elszámoló duplán.**
- `backend/esg/calc/energia.py:111-125` (`_hiany_idoszakok`): csak az előző számla végével hasonlít, nem az
  eddigi legkésőbbi véggel; az év végi lyukat is az utolsó *kezdetű* számla végéből számolja.
- Reprodukció: 33 (jan–jún + feb + júl–dec): fölösleges HIANYZO_SZAMLA márc–jún; 33b ugyanez mérőállással:
  a hamis lyukat „pótolja”, E01 = 17 MWh a 13 helyett; 32 (12 havi részszámla + éves elszámoló): E01 24,5 a 12,5 helyett.
- Javaslat: futó `max(ig)`; ha egy számla időszaka teljesen lefed másokat (éves elszámoló), a lefedett
  részszámlák essenek ki, és erről legyen kérdés. **ellenőrizve**; az éves elszámolós eset gyakorisága
  a 04-nél **feltételezés**.

**K7. Üzemanyag-helyesbítő és kettős helyesbítés.**
- `backend/esg/calc/energia.py:270`: az üzemanyag ciklus `egyedi()`-t használ, nem `ervenyes_szamlak()`-ot,
  így az üzemanyagszámla helyesbítője az eredeti mellé adódik (62: E05 9,5 MWh a 4,5 helyett).
- `backend/esg/calc/kozos.py:126-148`: két különböző helyesbítő ugyanarra az eredetire mindkettő számít
  (50: E03 130 a 120 helyett).
- A lánc (A ← B ← C) és az azonos számla kétszer a v2-től jó (49, 34; ellenőrizve).
- Javaslat: az üzemanyagnál is `ervenyes_szamlak`; ugyanarra hivatkozó helyesbítők közül a későbbi
  (dátum vagy sorszám szerint) számítson, és legyen kérdés. **ellenőrizve**.

**K8. Az m³-es gáz hőérték nélkül szó nélkül elvész.**
- `backend/esg/calc/energia.py:68-86` (`kwh` → `None`), `:136` csak megjegyzés.
- Reprodukció (46): 12 × 1000 m³, hőérték nélkül: E03 = 0, nincs anomália, nincs kérdés a cégvezetőnek.
  Ugyanígy szó nélkül kiesik a kg-os gázolaj (61) és a kWh-s PB-gáz (71: E07 0 az 1,28 helyett).
- Javaslat: ismeretlen egységnél kérdés (`egyeb.hoertek_foldgaz` vagy „adja meg kWh-ban”), a PB-nél
  `kWh` ág. **ellenőrizve**.

**K9. Egységjelölő anomália csak a fő egységből.**
- `backend/esg/calc/anomaliak.py:152-155`: MERTEKEGYSEG_MJ / _GJ csak `t.egyseg == "MJ"/"GJ"` esetén.
- Reprodukció: 140 (fő egység m³, MJ a `tovabbi_mennyisegek`-ben): az E03 helyes, de MERTEKEGYSEG_MJ
  hiányzik; 141 (távhő kWh + GJ mellékmennyiség): MERTEKEGYSEG_GJ hiányzik.
- Javaslat: a `tovabbi_mennyisegek` egységét is nézze. **ellenőrizve**; hogy a B így adja: **feltételezés**.

**K10. Hulladék: szerkezetváltozatok.**
- `backend/esg/calc/hulladek.py:74-128`.
- A tételként (PDF-ből) jövő hulladékot (`tipus="hulladek"`) egyáltalán nem számolja: 116, H01 = 0 a 2 t helyett.
- `:98`: egységoszlop nélkül mindig kg; „Mennyiség (t)” fejlécnél 1000-szer kisebb (111: H01 0,002 a 2 helyett).
- `:83`: „Kezelés módja” fejlécet nem ismeri fel, H04–H06 = 0 (113).
- `:79`: „Súly (kg)” fejléc: az egész tábla kimarad (118).
- Javaslat: tételes hulladék beszámítása (kód és kezelési kód a `termek`/`megjegyzes`-ből); az egységet a
  mennyiség-fejlécből is olvassa („(t)”, „tonna”); „kezelés” és „súly” kulcsszó.
- **ellenőrizve**; a 04 hulladéka a 01–03 alapján valószínűleg ugyanilyen xlsx (**feltételezés**).

**K11. HR-tábla változatai.**
- `backend/esg/calc/munkaero.py:67-104`.
- `:89`: a fel nem ismert nemű sor teljesen kiesik a létszámból is: „ffi” (80: M01 6 a 18 helyett),
  1/2 kód (81: M01 0), üres cella (82: M01 16).
- `:68`: az `oszlop(t, "Nem")` az első „nem”-et tartalmazó fejlécet veszi: „Nemzetiség” a „Nem (F/N)” előtt
  → M01 = 0 (85).
- `:73` és `:81`: „Jogviszony kezdete” fejlécnél az egész tábla kimarad, M01–M10 = 0 (83).
- `:76`: „40 óra” szöveg vagy „Napi munkaidő” → M07 = M08 = 0 (93, 94), és a minimálbér-próba sem fut.
- `:77`: „375 500 Ft” → `None`, J02 = 0 (87).
- Ugyanaz a dolgozó kétszer (havi pillanatkép): M01 36 a 18 helyett (90).
- Excel-sorszámos dátum (45 000 körüli szám) figyelmen kívül: M10 eltér (88).
- Javaslat: létszámba minden sor, a nem csak M02/M03-hoz kell; „ffi”, „1/2” leképezés; pontos „Nem” egyezés
  előnyben; „jogviszony”, „felvétel” kulcsszó; törzsszám szerinti egyedítés; `szam` vágja le a szöveges
  utótagot; Excel-sorszám dátummá. **ellenőrizve**; a 04 fejlécei a 01–03 alapján valószínűleg azonosak
  (**feltételezés**), ezért a 04-re alacsony valószínűség.

**K12. Munkabaleset-tábla.**
- `backend/esg/calc/munkaero.py:196`: a „nap” kulcsszó az „Esemény napja” dátumoszlopot is elkapja, ha nincs
  „munkaképtelenség” fejléc (104: S01 0 az 1 helyett).
- „6 nap” szöveg nem szám (105: S01 1 a 2 helyett).
- Nincs tárgyév-szűrés: a 2024-es baleset is beszámít (109: S01 2 az 1 helyett).
- Javaslat: „nap” csak dátum-fejléc kizárásával; `szam` számkivonással; dátumoszlop szerinti szűrés.
  **ellenőrizve**.

**K13. Üzemanyag-osztályozás alfajta nélkül (élőben változó kód).**
- `backend/esg/calc/energia.py:55`: az új márkanév-regex `evo` része az „EVO D” (MOL dízel) és a „Levonás”
  tételt is benzinnek veszi; `:57`: ismeretlen literes tétel alapból gázolaj („Szélvédőtisztító”,
  „Desztillált víz”).
- Reprodukció: drill_c 58-as előtti osztályozó lista és drill_c4: v1-ben 10/31 téves (EVO 95, Super 95 stb.
  gázolajnak), v2-ben a regex a kizárólista előtt volt, és „Kávé 100”, „Szélvédőmosó 1000 ml”, „Super Clean
  autómosó” is benzin lett; v3-ban 4/31 téves.
- Javaslat: `\bevo\s*(95|100)\b` és `\bevo\s*d\b` → gázolaj; számjegyeknél szóhatár (`\b95\b`); ismeretlen
  literes tételnél `nem_uzemanyag` + NEM_UZEMANYAG_TETEL helyett kérdés.
- **ellenőrizve**. A 04-re alacsony kockázat: a mintacégek tételeinek van `alfajta`-ja, és a nevek (Gázolaj,
  Benzin 95, AdBlue, Autómosó, Téli ablakmosó folyadék) helyesen osztályozódnak.

**K14. Válaszból pótlás (új kód): m³-es válasz kWh-nak számít.**
- `backend/esg/calc/energia.py:177-187` (`valasz_szam`): az „m3” utótagot elfogadja, de mindig kWh-nak veszi.
- Reprodukció (151): gáz, „1000 m3” válasz, hőérték 36: várt +10 MWh, kapott +1 MWh (E03 111 a 120 helyett).
- Javaslat: m³-nél hőértékkel váltson, vagy utasítsa el és kérdezzen kWh-t. **ellenőrizve**.

### Alacsony

**A1. Üres flottatábla fejléccel együtt:** `backend/esg/calc/anomaliak.py:132` `tb.fejlec[0]` IndexError (66).
Az `extract/xlsx.py` ilyet a gyakorlatban nem ad (**feltételezés**). Javaslat: `if not tb.fejlec: continue`. **ellenőrizve**.

**A2. Bérszakadék nullával osztás:** `backend/esg/calc/munkaero.py:157`, ha a férfi átlagos órabér 0
(negatív alapbérrel: 92). Javaslat: `if fa` feltétel. **ellenőrizve**.

**A3. NN.HH.ÉÉÉÉ dátum nem olvasható:** `backend/esg/calc/kozos.py:54`. Átnyúló számla egészében számít
(27: E01 6,2 a 3,1 helyett, IDOSZAK_ATNYULIK hiányzik), a 2024-es tankolás beszámít (60). A szerződés ISO-t
ír elő, ezért alacsony. **ellenőrizve**.

**A4. Árbevétel csak `netto_arbevetel_mft` kulccsal és tiszta számként:** `backend/esg/calc/energia.py:369`.
„312,4 MFt” vagy `netto_arbevetel_ft` → G04 = 0 szó nélkül (14, 15). Negatív árbevétel negatív G04-et ad (13). **ellenőrizve**.

**A5. Nyers típus:** törtszámú telephely-terület esetén a nyers `Kimenet.ertekek` T01/T02 értéke float
(1200,5), a `Kimenet.beadando()` így elbukik az ellenőrzőn (08). A `kimenet.beadando_dict` kerekít, ezért
csak a nyers `beadando()` közvetlen használata (`tests/test_calc.py` hivatalos pont-teszt) érintett. **ellenőrizve**.

**A6. Negatív értékek elfogadva:** válaszban C01 = −1, C02 = −5, T01 = −100 (124, API: 422 helyett 200);
víz −3 m³ → V01 = −3 (77). Javaslat: `Field(ge=0)` a `Valaszok`-ban (szerződésmódosítás, A-val egyeztetve). **ellenőrizve**.

**A7. Megválaszolatlan igen/nem kérdés hamisként kerül a beadandóba:** P01–P06, T03 alapérték `False`,
C01/C02 0 (`calc/__init__.py:46-47`, drill_c2: 01 válaszok nélkül 10 nyitott kérdés, P-k hamisak). Tervezett
viselkedés, de a UI-nak a leadás előtt jeleznie kell. **ellenőrizve**.

**A8. Képlet és forrás nélküli mezők:** adat hiányában a T, V, H, M, S, J, C, P mezőknek nincs `reszletek`
bejegyzése (üres cégnél 39/54). A pontszámot nem érinti; a forráskövethetőséghez érdemes „nincs adat” képletet
írni. **ellenőrizve**.

**A9. Víz KIUGRO vegyes egységgel:** `backend/esg/calc/anomaliak.py:84` víznél a nyers mennyiséget
hasonlítja (l és m³ keverve): fölösleges KIUGRO_ERTEK (78). **ellenőrizve**.

**A10. Kollektív és szerződéstípus értékek:** „✓” nem igen (98: J03 0), „Állandó” nem határozatlan
(99: M05 0) (`munkaero.py:96`, `:100`). **ellenőrizve**.

**A11. Teljesítmény:** az `anomaliak.elemez` minden `szamol`-ban kétszer fut (`calc/__init__.py:35` és `:42`);
100 000 tankolás 8–11 s. A 04 méretén ez nem gond (03: 1439 tétel, 0,1–0,3 s). **ellenőrizve**.

**A12. API: elméleti versenyhelyzet és nagy szám:** `backend/esg/api/szerver.py:107-108`: a mentés és a
válasz összeállítása között egy másik kérés felülírhatja a tárolt eredményt. 500 párhuzamos kérésből 0
keveredés, tehát **feltételezés**, nem reprodukált. Az 1e40-es C02 a `kimenet.py:20` float-átalakítása miatt
pontatlan (`10000000000000000303786028427003666890752`). Az `"egyeb": null` 422-t ad. A „yes” igennek számít,
az „igen” 422. **ellenőrizve**.

## Ami jól működik (ellenőrizve)

- Üres cég, csak cégnév, csak egy számla, csak 2024-es számlák, 0 és nagyon nagy (1e15 kWh) mennyiség,
  negatív hónap (jóváírás), sztornó tankolás: mind lefut, 54 típushelyes mező.
- MJ → kWh, GJ → kWh, m³ + hőérték, m³ + kWh mellékmennyiség, villamos MJ-ban, távhő MJ-ban és kWh-ban.
- Átnyúló számla (2024-12 → 2025-01, 2025-12 → 2026-01, negyedéves távhő), napok arányában, IDOSZAK_ATNYULIK.
- Helyesbítő lánc, helyesbítő eredeti nélkül, sorszám nélküli helyesbítő, azonos számla kétszer (v2-től).
- Villamos és víz pótlása mérőállásból (víz a v3-tól), kérdés a pótolhatatlan hiányra, a válasz eltünteti a kérdést.
- Zöldáram (E09, E11 = 100 %), napelem tétel és tábla együtt (csak a tétel számít), betáplált kizárva.
- PB-palack (alapértelmezett 11,5 kg, egyedi `palack_kg`), PB tonnában és literben, LPG literben és kg-ban.
- Hulladék: kg/t/„Tonna”/„t.”, „R 3”, „R03”, „R13” (nem hasznosítás), „D 10”, csillag szóközzel, tárgyéven kívüli sor kiszűrve.
- Válaszok: mind null, mind igaz, 0-s terület (felülírja a cégadatot), ékezetes, emojis, 500 karakteres és
  beágyazott `egyeb` kulcsok.
- API: üres, hibás típusú, nem JSON, tömb gyökerű, 1 MB-os és 5000 mélységű test; ismeretlen, ékezetes és
  útvonal-bejárós azonosító: 422/400/404, egyszer sem 500.

## Összesítő tábla

| # | Hiba | Hely | Súlyosság | Állapot | Forgatókönyv |
|---|---|---|---|---|---|
| H1 | Távhő GJ: hiányzó hónap nem pótolódik mérőállásból, GJ-válasz elutasítva | energia.py:189-208, :177-187 | Magas | ellenőrizve (04: feltételezés) | 54, 152 |
| H2 | MJ-os gáz MJ-os mérőállással és hőértékkel: 9,5-szeres pótlás; hőérték nélkül nincs pótlás | energia.py:201-206 | Magas | ellenőrizve | 43, 44, 142 |
| K1 | Kivétel: cégnév null, telephely dict/null/szöveg | katalogus.py:46, valaszmezok.py:34, :39 | Közepes | ellenőrizve | 03, 05, 06, 07 |
| K2 | Nullával osztás egynapos fordított időszaknál | anomaliak.py:86 | Közepes | ellenőrizve | 24 |
| K3 | NaN/inf a kimenetben, nem szabályos JSON | kozos.py:27-42 | Közepes | ellenőrizve (API 500: feltételezés) | 22, 23, 120 |
| K4 | Ezres pont tizedesnek olvasva | kozos.py:36-39 | Közepes | ellenőrizve | 86, 102, 119, 154 |
| K5 | Összesítő sor duplán | kozos.py:95-98 | Közepes | ellenőrizve | 100, 101, 103, 115 |
| K6 | Átfedő időszak: hamis lyuk, hamis pótlás, éves elszámoló duplán | energia.py:111-125 | Közepes | ellenőrizve | 32, 33, 33b |
| K7 | Üzemanyag-helyesbítő duplán, két helyesbítő ugyanarra | energia.py:270, kozos.py:126-148 | Közepes | ellenőrizve | 50, 62 |
| K8 | m³-es gáz hőérték nélkül, kg-os gázolaj, kWh-s PB szó nélkül kiesik | energia.py:68-86, :136, :290-300 | Közepes | ellenőrizve | 46, 61, 71 |
| K9 | MERTEKEGYSEG_MJ/_GJ csak fő egységből | anomaliak.py:152-155 | Közepes | ellenőrizve (B: feltételezés) | 140, 141 |
| K10 | Hulladék: tételes nincs számolva, „(t)” fejléc, „Kezelés módja”, „Súly” | hulladek.py:74-128 | Közepes | ellenőrizve | 111, 113, 116, 118 |
| K11 | HR: nem-felismerés, fejlécváltozatok, duplikált sorok, szöveges óra/bér | munkaero.py:67-104 | Közepes | ellenőrizve | 80-88, 90, 93, 94 |
| K12 | Baleset: „nap” oszlop, „6 nap”, 2024-es eset | munkaero.py:194-215 | Közepes | ellenőrizve | 104, 105, 109 |
| K13 | Üzemanyag-osztályozás: EVO D, Levonás benzin; ismeretlen liter gázolaj | energia.py:55, :57 | Közepes | ellenőrizve | 58, drill_c4 |
| K14 | Válaszból pótlás: „m3” kWh-nak véve | energia.py:177-187 | Közepes | ellenőrizve | 151 |
| A1 | Üres flottafejléc IndexError | anomaliak.py:132 | Alacsony | ellenőrizve | 66 |
| A2 | Bérszakadék nullával osztás | munkaero.py:157 | Alacsony | ellenőrizve | 92 |
| A3 | NN.HH.ÉÉÉÉ dátum | kozos.py:54 | Alacsony | ellenőrizve | 27, 60 |
| A4 | Árbevétel kulcs/formátum, negatív árbevétel | energia.py:369 | Alacsony | ellenőrizve | 13, 14, 15 |
| A5 | Nyers T01/T02 float | valaszmezok.py:34, :39 | Alacsony | ellenőrizve | 08 |
| A6 | Negatív válaszok és víz | models.py Valaszok, hulladek.py:34-56 | Alacsony | ellenőrizve | 77, 124 |
| A7 | Megválaszolatlan P/T03 hamisként | calc/__init__.py:46-47 | Alacsony | ellenőrizve | drill_c2 |
| A8 | Adat nélkül nincs képlet/forrás (39/54) | calc/__init__.py:38 | Alacsony | ellenőrizve | 01 |
| A9 | Víz KIUGRO vegyes egységgel | anomaliak.py:84 | Alacsony | ellenőrizve | 78 |
| A10 | „✓”, „Állandó” értékek | munkaero.py:96, :100 | Alacsony | ellenőrizve | 98, 99 |
| A11 | Anomáliaelemzés kétszer fut | calc/__init__.py:35, :42 | Alacsony | ellenőrizve | 65 |
| A12 | API versenyhelyzet; 1e40 pontatlan | api/szerver.py:107-108, kimenet.py:20 | Alacsony | versenyhelyzet: feltételezés | api_drill |

A drill alatt az élő javítások ezeket már megoldották (ellenőrizve v1 → v3): helyesbítő lánc (49), azonos
számla kétszer (34), „EVO 95”, „Super 95”, „E10” benzinként (58), víz pótlása mérőállásból (75).
