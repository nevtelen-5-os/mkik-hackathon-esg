# Új kinyerő – modulok és tulajdonosok (minden agent CSAK a saját fájljait írja)

| Fájl | Tartalom | API |
|---|---|---|
| alap.py | közös dataclassok (KÉSZ, ne módosítsd) | Szo, Sor, Oldal, Dokumentum |
| szamok.py | HU szám/egység/dátum parse + OCR-alternatívák | `szam(s)->float|None`, `szamok_sorban(s)->list[(float,str_eredeti,start,end)]`, `egyseg(s)->str|None` (kWh/MWh/m3/l/MJ/GJ/kg/t/db), `datum(s)->str|None` ISO, `idoszak(s)->(tol,ig)|None`, `jeloltek(s, tizedes=None)->list[(float,koltseg)]` |
| cimkek.py | címke–érték keresés elrendezés alapján | `ertek(oldalak, cimkek:list[str], egysegek:list[str]|None)->list[Talalat]`, Talalat(ertek, egyseg, cimke, oldal, sor_szoveg, bizonyossag) — fuzzy, ékezet-független; érték ugyanabban a sorban jobbra, vagy alatta, vagy táblázat-oszlopban |
| bemenet.py | fájl -> Dokumentum (oldalak szavakkal) | `dokumentum(path, rel)->Dokumentum`; PDF szövegréteg pdfplumber words, szemét-szövegréteg felismerés -> OCR; kép (jpg/png/tiff/webp/heic, EXIF), kép-PDF, vegyes PDF |
| ocr.py | kép -> szavak dobozokkal | `oldal_ocr(kep, rel, oldal)->Oldal` (előfeldolgozás + tesseract a vendored tessdata-val: esg/adatok/tessdata), `cella(kep, box, szam=True)->list[(str,conf)]` |
| elofeld.py | képelőfeldolgozás | `normalizal(kep)->(kep, forgatas, ferdeseg)`, orientáció 0/90/180/270, ferdeség, felskálázás, binarizálás |
| osztalyoz.py | dokumentumtípus | `tipus(dok)->str`, `helyesbito(dok)->bool` — tartalom alapján (NEM a cégnév: "Újraélet Hulladékfeldolgozó" villanyszámla = villany) |
| szamla_villany.py | villanyszámla -> Tetel-ek | `tetelek(dok)->list[models.Tetel]` |
| szamla_gaz.py | földgáz (kWh / MJ / m³+hőérték / GJ) | `tetelek(dok)` |
| szamla_tavho_viz.py | távhő (GJ/MWh/kWh), víz (m³; csatorna-only számla NEM víz) | `tetelek(dok)` |
| szamla_pb.py | PB-gáz (palack db + kg/palack, kg, liter tartály) | `tetelek(dok)` |
| kivonat.py | üzemanyagkártya-kivonat: táblaszerkezet szavakból + sorok | `tetelek(dok)` |
| kivonat_sor.py | sor-döntés (q×p=összeg, OCR-alternatívák), termékosztály, végösszeg-egyeztetés | `dont(...)`, `termek(nev)->alfajta`, `egyeztet(...)` |
| helyesbito.py | helyesbítő számlák, duplikátumok, tárgyéven kívüli dokumentumok jelölése | `rendez(tetelek)->tetelek` |
| beolvas.py | orkesztráció: fájlok, párhuzamosság, xlsx (régi esg.extract.xlsx), cegadatok, Beolvasas, hangos hibák | `beolvas(ceg_mappa)->models.Beolvasas` |

Kimenet: `esg.models.Tetel` (lásd backend/esg/models.py) — UGYANAZ, amit a régi extract ad, mert a calc (C) erre számol.
Nézd meg a régi `esg/extract/pdf.py` `szamla_tetel()`-t: milyen Tetel-mezőket tölt egy-egy típusnál (alfajta, meroallas, tovabbi_mennyisegek, hoertek, palack_kg, megujulo_igazolt, helyesbitett_szamlaszam, idoszak) — a calc ezekre épít.
