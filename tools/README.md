# tools

## feltolt.py – feltöltés a hackx.hu csapatfelületére

Feltölti a kimeneti fájl(oka)t (JSON/CSV, a cég a fájl `ceg` mezőjéből) és kiírja, amit az oldal visszaad. Csak Python stdlib.

Belépőkód: `HACKX_KOD` környezeti változó, vagy a repó gyökerében `.env` (`HACKX_KOD=XXXXX-XXXXX`, gitignore-olva). Soha ne commitold.

```
python3 tools/feltolt.py kimenet_01.json [kimenet_02.json kimenet_03.csv]   # feltölt, 6 mp szünet között
python3 tools/feltolt.py --lista               # eddigi feltöltések (id, pont, mezők)
python3 tools/feltolt.py --reszletek 7         # egy feltöltés mezőnkénti eredménye
python3 tools/feltolt.py --json kimenet_01.json  # gépi kimenet AI-ügynököknek
python3 tools/feltolt.py -v kimenet_01.json    # az egyező mezősorok is
python3 tools/feltolt.py --html dump/ ...      # nyers HTML mentése hibakereséshez
```

**04 (rejtett cég, 21:50–22:00, az UTOLSÓ feltöltés számít):** csak `--vegleges` kapcsolóval és pontosan egy fájllal tölt fel. Minden más, nem 01/02/03 `ceg` értékű fájlt is visszautasít `--vegleges` nélkül. `--vegleges` mellett előbb lefuttatja az `ellenorzo.py`-t, kiírja a fájl adatait (idő, sha256, mezőszám, anomáliák), és csak a begépelt `04 VEGLEGES` után tölt fel; interaktív terminál nélkül nem tölt fel. Lépések: `docs/LEADAS.md`.

Kilépési kód: `0` elfogadva · `1` elutasítva (formátumhiba) · `2` használat/belépés/hálózat · `3` 04-es (vagy ismeretlen) cég `--vegleges` nélkül, helyi formátumhiba vagy hiányzó megerősítés.

Mit ad vissza az oldal (és a `--json`):
- `pont`/`max_pont` (30 a max; E és G mezők ×3 súly), `mezo_egyezik`/`mezo_osszes` (54),
  `anomalia_talalt`/`anomalia_osszes`, `anomalia_hianyzik`, `anomalia_nem_vart` (kódlisták).
- `elteresek`: csak az eltérő mezők – `mezo`, `nev`, `pontossag`, `helyes`, `bekuldott` (hiányzónál `hiányzik`), `suly`. A `mezok` lista mind az 54 sort tartalmazza. A számok magyar formátumúak (`78,512`, `1 850`).
- `figyelmeztetesek`: pl. `1 mező hiányzik (0 pontot érnek): J06` – a feltöltés ettől még elfogadott.
- Formátumhibánál (`elfogadva: false`, `hibak`): pl. `E01: szám kell, kapott: "78.512"`, `T03: logikai érték kell (true/false), kapott: "igen"`, `Ismeretlen mező: X99`, `Ismeretlen anomáliakód: …`. Ilyenkor a feltöltés nem kerül a listába.

A referenciamegoldás (01) eredménye: 30/30 pont, 54/54 mező, 2/2 anomália.

## pdf.sh

`tools/pdf.sh be.html ki.pdf`: HTML → PDF headless Chrome/Chromiummal (`CHROME=` felülírja). A `make ceg` ezzel készíti a `jelentes_04.pdf`-et.
