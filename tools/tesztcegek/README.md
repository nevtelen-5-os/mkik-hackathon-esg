# 40 tesztcég – a végső teszt

40 fiktív KKV a versenyzői csomag formátumában (számla-PDF-ek, szkennelt JPG-k és kép-PDF-ek, HR/flotta/hulladék/napelem
Excelek, `00_cegadatok.json`, `tulajdonosi_valaszok.md`), mindegyikhez a `modszertan.md` szerint számolt helyes megoldással.
Mindegyik cég más buktatót tesztel; a teljes lista: `tesztcegek/ESETEK.md`.

```
make tesztcegek-general          # generálás (~15 s) -> tesztcegek/cegek, referencia, valaszok
make tesztcegek                  # mind a 40 lefut a backenden + pontozás -> kimenet/tesztcegek/EREDMENY.md
make tesztcegek CSAK=T07         # egy cég mind az 54 mezője: várt / kapott
make tesztcegek BACKEND=../c-wt/backend   # egy másik ág backendje ugyanazon a 40 cégen
```

- **Referencia:** a generátor a dokumentumokra nyomtatott értékekből számol, törtekkel, kerekítés nélkül – nem a mi
  backendünkből. Ellenőrizve: a szövegrétegű PDF-ekből (pdftotext) független számolással minden energia- és vízmező
  egyezik; a HR-, hulladék- és válaszmezők a jelenlegi backenddel is egyeznek.
- **Cégvezetői válaszok:** `tesztcegek/valaszok/Txx.json` a backend `Valaszok` modelljében; a futtató ezt adja át.
- **`ceg` = "04"** minden referenciában, így a kimenet az `ellenorzo.py`-n is átmegy.
- **Pontozás:** ugyanaz a szabály, mint a hackx.hu-n (fél egység a mező tizedesjegyén, E/G háromszoros súly).
- **Riport:** cégenkénti pont, a leggyakrabban elhibázott mezők, és buktatónként, hogy az azt tartalmazó cégeken mi csúszik el.

Buktatók (cégenként más kombináció): hiányzó számla mérőállásból pótolva, helyesbítő számla (villany és gáz),
évhatáron átnyúló és hó közepi elszámolás, kiugró hónap, szkennelt oldalak (közepes és rossz minőség, JPG és kép-PDF),
MJ-os, m³ + hőértékes és távleolvasott gáz, GJ-os távhő, más szolgáltatói formátum (kéttarifás villany, ponttal tagolt
ezresek, „Diesel” / „Prémium gázolaj” terméknevek), nem üzemanyag tételek (AdBlue, mosás, literes motorolaj),
eladott / új jármű, magánautó a kártyán, 2024-es és 2026-os kivonat a mappában, PB-gáz palackban és tartályban, LPG autógáz,
napelem (helyben felhasznált oszlop nélkül is), zöldáram származási garanciával, több telephely, rossz mappába került számla,
duplikált fájl, Excel-zárolófájl és Thumbs.db, kg/t vegyes hulladék, 2024/2026-os hulladéktétel, csillag kontra „Veszélyes”
oszlop, „Összesen” sor, minimálbér alatti (teljes és részmunkaidős) bér, arányosan rendben lévő részmunkaidős bér,
2024-ben kilépettek, 2026-os kilépés, keverten rendezett bérlista, csak elsősegély és 2024-es baleset, halálos baleset,
korrupciós bírság, védett terület.
