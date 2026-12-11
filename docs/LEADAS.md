# Leadás: rejtett 04-es cég, 21:50–22:00

Felelős: A (Csaba). Csak az utolsó 04-es feltöltés számít, két feltöltés között legalább 5 mp kell.
Előfeltétel 21:45-re: a fő klón a `main` legfrissebb állapotán (`git pull`), `.venv` kész (`make install`),
`.env`-ben `HACKX_KOD`, és a `make ellenoriz` hibátlanul lefut.

## 1. Letöltés (21:50)

hackx.hu → versenyzői felület → 04-es csomag letöltése, majd kicsomagolás a repó gyökerébe, a `rejtett/` mappába (gitignore-ban van):

```
cd /Volumes/Storage/HackX/repo/mkik-hackathon-esg
mkdir -p rejtett && unzip -q ~/Downloads/<04-es csomag>.zip -d rejtett/
CEG=$(dirname "$(find rejtett -name 00_cegadatok.json | head -1)"); echo "$CEG"
```

## 2. Futtatás (egy parancs)

```
make ceg CEG="$CEG"
```

Eredmény a `kimenet/` mappában: `kimenet_04.json`, `kimenet_04.csv`, `jelentes_04.pdf` (VSME B1–B11 + beszállítói kérdőív + anomáliák + források),
`jelentes_04.html`, `jelentes_04.json`, `reszletes_04.json` (minden mező képlete és forrássora). A végén lefut az `ellenorzo.py`: `Formátum: rendben.` kell.
A `NYITOTT KÉRDÉS [...]` sorok a megválaszolatlan cégvezetői kérdések.

## 3. Cégvezetői válaszok

A `tulajdonosi_valaszok.md`-t a program nem olvashatja be, ezért ember olvassa el, és kézzel írja át a válaszokat JSON-ba:

```
cp peldak/valaszok/sablon.json kimenet/valaszok_04.json   # kitöltés: true/false/szám, ismeretlen marad null
make ceg CEG="$CEG" VALASZOK=kimenet/valaszok_04.json
```

Kulcsok: P01 `kornyezetvedelmi_szabalyzat`, P02 `iso14001`, P03 `munkavedelmi_szabalyzat`, P04 `etikai_kodex`,
P05 `visszaeles_bejelentes`, P06 `beszallitoi_kodex`, C01 `korrupcios_eliteles_db`, C02 `korrupcios_birsag_ft`,
T03 `vedett_terulet_1km`; T01/T02 (`osszterulet_m2`, `beepitett_terulet_m2`) csak akkor kell, ha eltér a cégadatoktól.

## 4. Gyors ellenőrzés (legfeljebb 1 perc)

```
python3 -c "import json;d=json.load(open('kimenet/kimenet_04.json'));print(d['ceg'],len(d['ertekek']),d['anomaliak']);print({k:v for k,v in d['ertekek'].items() if k[0] in 'EGV'})"
```
`ceg` legyen `04`, 54 mező. Ha az E/G mezők mind 0-k, a számlák beolvasása nem működött: nézd meg a `FIGYELEM:` sorokat.

## 5. Feltöltés (legkésőbb 21:57-ig)

```
python3 tools/feltolt.py --vegleges kimenet/kimenet_04.json
```
Feltöltés előtt lefut az `ellenorzo.py`, kiírja a fájl adatait, majd meg kell adni ezt: `04 VEGLEGES`. Interaktív terminál kell hozzá.
`elfogadva` / `[ok]` sort kell látni. Ha a 04-es fájl javított változattal újra elkészül, ugyanezzel a paranccsal kell újra feltölteni, mert az utolsó számít.
Ellenőrzés: `python3 tools/feltolt.py --lista`.

## 6. E-mail (E, Peti küldi; A adja hozzá a fájlokat)

Címzett: katona.david@mkik.hu (hackx.hu → Résztvevők). Határidő: 22:00, enélkül kizárás. Tárgy: `MKIK ESG hackathon – <csapatnév> – leadás`.

- Git-tár: https://github.com/nevtelen-5-os/mkik-hackathon-esg (a tároló PRIVÁT: leadás előtt publikussá kell tenni, vagy a zsűrit hozzá kell adni olvasóként)
- Videó: <link, E>
- 04-es cég mellékletek: `kimenet/kimenet_04.json`, `kimenet/kimenet_04.csv`, `kimenet/jelentes_04.pdf`
  (ha nincs PDF: `jelentes_04.html`), és a forráskövetéshez `kimenet/reszletes_04.json`
- Futtatás: README „Futtatás” szakasza (`docker compose up --build` vagy `make install && make run`)
