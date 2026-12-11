# Adatszerződés (egyetlen igazságforrás)

Kód: `backend/esg/models.py` (pydantic). Ha ez a fájl és a kód eltér, a kódot kell ehhez igazítani – módosítás csak itt + models.py-ban együtt.

```
cégmappa ──extract.beolvas()──▶ Beolvasas ──calc.szamol()──▶ Kimenet ──▶ kimenet.json / .csv / API
              (B)                                  (C)                       (A, D)
```

## 1. Tetel – egy számla/kivonat mennyiségi tétele (B → C)

Alapmezők (eredeti szerződés, változatlan):

```json
{"tipus":"villamos_energia|foldgaz|uzemanyag|viz|tavho|pb_gaz|hulladek|egyeb",
 "mennyiseg":6191, "egyseg":"kWh|m3|l|MJ|GJ|kg|t|db",
 "idoszak_tol":"2025-04-01", "idoszak_ig":"2025-04-30",
 "osszeg_ft":452377, "szamlaszam":"DTM-2025-0101004", "helyesbitett_szamlaszam":null,
 "forras":{"fajl":"szamlak/villamos_energia/2025-04_villamos_energia_szamla.pdf","oldal":1},
 "megjegyzes":""}
```

Kötelező: `tipus`, `mennyiseg`, `egyseg`, `forras.fajl`. Minden más opcionális.

Bővítések (opcionálisak, visszafelé kompatibilisek):

| mező | mikor | példa |
|---|---|---|
| `alfajta` | villamos: `halozat`, `napelem_sajat`, `napelem_betaplalt`, `napelem_termelt`; uzemanyag: `gazolaj`, `benzin`, `lpg`, `nem_uzemanyag`; pb_gaz: `palack`, `kg`, `l` | `"gazolaj"` |
| `datum` | üzemanyagkártya-tranzakció napja | `"2025-01-04"` |
| `rendszam` | jármű/gép azonosító | `"MNT-203"` |
| `termek` | eredeti tételnév | `"Autómosó – prémium program"` |
| `meroallas_nyito`, `meroallas_zaro` | ha a számlán van (hiányzó hónap pótlásához) | `235009`, `241200` |
| `tovabbi_mennyisegek` | ugyanaz a tétel más egységben | `[{"mennyiseg":3625,"egyseg":"m3"}]` |
| `hoertek_mj_m3` | földgáz, ha csak m³ + hőérték van | `34.2` |
| `palack_kg` | PB-gáz palack töltete | `11.5` |
| `megujulo_igazolt` | származási garancia / zöldáram igazolás | `true` |
| `szkennelt`, `ocr_bizonyossag` | OCR-ral olvasott tétel | `true`, `0.82` |
| `eredeti_mennyiseg`, `kulonbozet` | helyesbítő számla | `42600`, `-8092` |
| `forras.oldal/lap/sor/szoveg` | pontos hely + forrássor szövege | `"szoveg":"Elszámolt fogyasztás 6 191 kWh"` |

Szabályok B-nek:
- **Nincs számolás**: nincs átváltás (MJ→kWh), időarányosítás, összegzés. Ami a dokumentumon áll, az megy át, eredeti egységben.
- Számla = 1 tétel a fő mennyiséggel (villamos: „Elszámolt fogyasztás”, gáz: „Elszámolt hőmennyiség”, víz: „Vízfogyasztás”). A díjsorok nem külön tételek.
- Üzemanyagkártya-kivonat: **tranzakciónként 1 tétel**, nem üzemanyag is (`alfajta:"nem_uzemanyag"`), hogy C anomáliát jelezhessen.
- Helyesbítő számla: `mennyiseg` = helyes mennyiség, `helyesbitett_szamlaszam` = eredeti sorszám. Az eredeti számla is bekerül (C dönti el, melyik számít).
- PB-gáz palack: `egyseg:"db"`, `alfajta:"palack"`, `palack_kg:11.5`.
- `osszeg_ft`: nettó, ha van.

## 2. Tablazat – nyers xlsx (B → C)

```json
{"kategoria":"hr_munkavallalok|hr_ledolgozott_orak|munkabaleset|hulladek|flotta|napelem|egyeb",
 "fajl":"hr/berszamfejtesi_letszam_osszesito_2025.xlsx","lap":"Munkavállalók","cim":"…",
 "fejlec":["Törzsszám","Nem",…],
 "sorok":[{"sor":4,"ertekek":{"Törzsszám":"E02001","Nem":"férfi",…}}]}
```
- `sor` = Excel-sorszám (forráshivatkozáshoz). Cellaértékek nyersen (szám/szöveg/dátum-szöveg).
- Kategória a mappa/fájl/lap nevéből (`extract/xlsx.py: KATEGORIAK`).

## 3. Beolvasas (extract.beolvas eredménye)

`{ceg_mappa, cegadatok (00_cegadatok.json), tetelek[], tablazatok[], fajlok[{fajl, formatum, szkennelt, feldolgozva, hiba}], figyelmeztetesek[]}`

`tulajdonosi_valaszok.md`-t **nem** olvassuk be (verseny-szabály) – a válaszok a felhasználótól jönnek.

## 4. Valaszok – cégvezetői válaszok (UI / `--valaszok` JSON → C)

`kornyezetvedelmi_szabalyzat`(P01) `iso14001`(P02) `munkavedelmi_szabalyzat`(P03) `etikai_kodex`(P04) `visszaeles_bejelentes`(P05) `beszallitoi_kodex`(P06) `korrupcios_eliteles_db`(C01) `korrupcios_birsag_ft`(C02) `vedett_terulet_1km`(T03) `osszterulet_m2`(T01, felülírja a cégadatot) `beepitett_terulet_m2`(T02) `egyeb{}` (anomáliákra adott válaszok). `null` = még nem válaszolt → `Kimenet.kerdesek`.
Mintacégek válaszai: `peldak/valaszok/0X.json`.

## 5. Kimenet (calc.szamol eredménye)

```json
{"formatum":"MKIK-ESG-2026","ceg":"01",
 "ertekek":{"E01":78.512,…  mind az 54 mező},
 "anomaliak":["HELYESBITO_SZAMLA"],
 "forrasok":{"E01":"Σ halozat kWh / 1000 | szamlak/villamos_energia/…"},
 "reszletek":{"E01":{"ertek":78.512,"mertekegyseg":"MWh","keplet":"…","forrasok":[Forras…],"megjegyzes":null}},
 "kerdesek":[{"kulcs":"iso14001","kerdes":"…","tipus":"igen_nem"}]}
```
- Beadandó fájlba (`Kimenet.beadando()` / `esg/kimenet.py`) csak `formatum, ceg, ertekek, anomaliak, forrasok` kerül; a típusokat a mezőkatalógus szerint igazítja (egesz→int, szam→float, logikai→bool). Kerekítés nincs.
- Mezőt C a `Gyujto.beallit(mezo, ertek, keplet, forrasok)`-sal ír – így minden számnak van képlete és forrása.
- Anomáliakód csak `mezok.json` → `anomalia_kodok` közül.
- Cégazonosító: `00_cegadatok.json` `azonosito` (ha van) → cégnév egyeztetés `mezok.json` `cegek` alapján → mappanév `NN_` előtag → `04`.

## 6. Konfiguráció

`backend/esg/adatok/`: `mezok.json`, `emisszios_tenyezok_verseny_konvencio.json`, `esg_kerdoiv_verseny_valtozat.json` (a csomagból másolva; cserélhető).
