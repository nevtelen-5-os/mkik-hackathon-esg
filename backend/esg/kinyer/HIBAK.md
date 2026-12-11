# HIBAK – kinyer modulok folyamatos mérése

Utolsó futás: **21:39:22** (862 s, 1821 dokumentum). Újrafuttatás: `cd backend && $PY -m esg.kinyer.meres [--modul X] [--e2e]`

Jelmagyarázat: **ok** = egyezik az igazsággal · **hibás** = CSENDBEN rossz (ez a legrosszabb!) · **jelzett** = rossz/üres, de hangosan jelezve (Dokumentum.hiba / tétel.megjegyzes / ocr_bizonyossag<0,7) · **elszállt** = kivétel · **nincs_igazság** = szken, amihez nincs eredeti. Összevetés: (tipus, alfajta, egység) összegek, energia kWh-ra váltva, 0,5% tűrés. A kinyerőt a MAPPA szerinti típussal hívjuk (az osztályozó hibája nem rontja). Tesztcég szöveges PDF igazsága = régi `esg.extract` → MJ/m³ gáznál, T33 villanynál és ismeretlen elrendezésnél az eltérés lehet a RÉGI hibája (jelölve).

## Összesítő

| Modul | ok | hibás | jelzett | elszállt | nincs igazság | tesztcég ok/össz | layout ok/össz | stress ok/össz |
|---|---|---|---|---|---|---|---|---|
| bemenet | 1821 | 0 | 0 | 0 | 0 | 1673/1673 | 78/78 | 70/70 |
| ocr | 69 | 5 | 53 | 0 | 0 | 4/18 | 22/39 | 43/70 |
| osztalyoz | 1812 | 9 | 0 | 0 | 0 | 1666/1673 | 76/78 | 70/70 |
| szamla_villany | 511 | 14 | 2 | 0 | 0 | 476/489 | 19/22 | 16/16 |
| szamla_gaz | 390 | 36 | 2 | 0 | 0 | 364/400 | 10/12 | 16/16 |
| szamla_tavho_viz | 339 | 4 | 1 | 0 | 0 | 322/326 | 12/12 | 5/6 |
| szamla_pb | 49 | 0 | 1 | 0 | 0 | 38/38 | 6/6 | 5/6 |
| kivonat | 359 | 3 | 108 | 0 | 0 | 347/420 | 11/24 | 1/26 |
| helyesbito | 19 | 0 | 0 | 0 | 0 | 9/9 | 4/4 | 6/6 |

## E2E (21:35-ös futás, 40 tesztcég, kinyer.beolvas -> calc -> osszevet)

Átlag: **28.59 / 30** (40 cég, 0 elszállt)

| Cég | Pont | Mezők | Hibás mezők / hiba | Idő |
|---|---|---|---|---|
| T39_Kaosz_Es_Tarsa_Kft | 17.1 | 40/54 | E02, E05, E06, E07, E08, E09, E10, E11, G01, G03, G04, V01, S01, S04 | 95 s |
| T06_Kelet_Kamion_Trans_Kft | 22.5 | 47/54 | E05, E06, E08, E10, G01, G03, G04 | 517 s |
| T40_PapirSzalon_Nyomda_Kft | 22.5 | 47/54 | E05, E06, E08, E10, G01, G03, G04 | 56 s |
| T19_Villamfutar_Kft | 23.6 | 48/54 | E06, E08, E10, G01, G03, G04 | 25 s |
| T20_Balatoni_Busz_Kft | 23.6 | 48/54 | E05, E08, E10, G01, G03, G04 | 290 s |
| T05_Vertesi_Femszerkezet_Kft | 25.7 | 50/54 | E02, E08, E09, E11 | 10 s |
| T02_Fenyirda_Digitalis_Nyomda_ | 26.8 | 51/54 | E09, E10, E11 | 28 s |
| T08_Bitfelho_Informatika_Kft | 26.8 | 51/54 | E09, E10, E11 | 4 s |
| T25_Formaplaszt_Froccsonto_Kft | 26.8 | 51/54 | E09, E10, E11 | 8 s |
| T31_Kofalvi_Betonelem_Kft | 29.3 | 52/54 | S01, S04 | 8 s |
| T35_Szivarvany_Festekgyarto_Kf | 29.3 | 52/54 | S01, S04 | 8 s |
| T26_Hajdu_Tejtermek_Kft | 29.6 | 53/54 | V01 | 9 s |
| T01_Betuveto_Nyomda_Kft | 30.0 | 54/54 |  | 7 s |
| T03_Alfold_Csomagolas_Nyomda_K | 30.0 | 54/54 |  | 6 s |
| T04_Aranykalasz_Pekseg_Kft | 30.0 | 54/54 |  | 6 s |
| T07_Citytaxi_Szolnok_Kft | 30.0 | 54/54 |  | 26 s |
| T09_Tisza_Wellness_Hotel_Kft | 30.0 | 54/54 |  | 7 s |
| T10_Kiskakas_Bisztro_Kft | 30.0 | 54/54 |  | 7 s |
| T11_Gumiszerviz_Plusz_Kft | 30.0 | 54/54 |  | 6 s |
| T12_Tolgyfa_Asztalosuzem_Kft | 30.0 | 54/54 |  | 5 s |
| T13_Napfeny_Uveghaz_Kerteszet_ | 30.0 | 54/54 |  | 20 s |
| T14_Hidegpont_Hutohaz_Kft | 30.0 | 54/54 |  | 4 s |
| T15_Mosolygo_Fogaszati_Klinika | 30.0 | 54/54 |  | 5 s |
| T16_Alapko_Epitoipari_Kft | 30.0 | 54/54 |  | 10 s |
| T17_Habfeher_Ipari_Mosoda_Kft | 30.0 | 54/54 |  | 6 s |
| T18_Galvanotech_Feluletkezelo_ | 30.0 | 54/54 |  | 6 s |
| T21_Csomagvilag_Logisztika_Kft | 30.0 | 54/54 |  | 4 s |
| T22_Komlo_Kraft_Sorfozde_Kft | 30.0 | 54/54 |  | 6 s |
| T23_Tokaji_Aszuhaz_Boraszat_Kf | 30.0 | 54/54 |  | 5 s |
| T24_Precizio_Konyveloiroda_Bt | 30.0 | 54/54 |  | 6 s |
| T27_Tuvarazs_Varroda_Kft | 30.0 | 54/54 |  | 4 s |
| T28_Erokut_Fitnesz_Kft | 30.0 | 54/54 |  | 5 s |
| T29_Tudasfa_Maganiskola_Nonpro | 30.0 | 54/54 |  | 5 s |
| T30_Autopont_Kereskedohaz_Kft | 30.0 | 54/54 |  | 8 s |
| T32_Kamilla_Gyogyszertar_Bt | 30.0 | 54/54 |  | 4 s |
| T33_Ujraelet_Hulladekfeldolgoz | 30.0 | 54/54 |  | 39 s |
| T34_Szatmari_Palinkafozde_Bt | 30.0 | 54/54 |  | 4 s |
| T36_Zoldkez_Kertepito_Kft | 30.0 | 54/54 |  | 10 s |
| T37_Feszultseg_Villanyszerelo_ | 30.0 | 54/54 |  | 18 s |
| T38_Pannonia_Vendeghaz_Es_Ette | 30.0 | 54/54 |  | 9 s |


> Megjegyzés (21:40): ebben a futásban a tesztcég szöveges PDF-eknél, ahol a RÉGI extract üres volt (T03 MJ-gáz, T33 villany/víz, T07 kivonat), az eltérés még 'hibás'/'jelzett'-ként számít – ezek valójában a régi hibái; a következő futástól 'nincs igazság'. Az osztalyoz 'hibás' tételei 2024-12/2026-01 (tárgyéven kívüli) kivonatok -> 'egyeb'.

## Modulonként

### bemenet
ok 1821 · hibás 0 · jelzett 0 · elszállt 0

### ocr
ok 69 · hibás 5 · jelzett 53 · elszállt 0
- **Csendben hibás** (első 3):
  - `T39/szamlak/villamos_energia/2025-06_villamos_energia_szamla_SZKENNELT.jpg` — várt villamos_energia/halozat 28789 kWh | kapott ∅
  - `scan112/E02_negyedeves_havi_bontas` — várt villamos_energia/halozat 25640 kWh | kapott ∅
  - `scan112/E10_telephelyek_oldaltoressel` — várt villamos_energia/halozat 48213 kWh | kapott ∅
- **Jelzett** (első 3):
  - `T06/szamlak/uzemanyag/2025-05_uzemanyagkartya_kivonat_SZKENNELT_1.oldal.jpg` — kapott ∅
  - `T06/szamlak/uzemanyag/2025-05_uzemanyagkartya_kivonat_SZKENNELT_2.oldal.jpg` — kapott ∅
  - `T06/szamlak/uzemanyag/2025-05_uzemanyagkartya_kivonat_SZKENNELT_3.oldal.jpg` — kapott ∅

### osztalyoz
ok 1812 · hibás 9 · jelzett 0 · elszállt 0
- **Csendben hibás** (első 3):
  - `T06/szamlak/uzemanyag/2024-12_uzemanyagkartya_kivonat.pdf` — várt uzemanyag_kivonat, kapott egyeb
  - `T06/szamlak/uzemanyag/2026-01_uzemanyagkartya_kivonat.pdf` — várt uzemanyag_kivonat, kapott egyeb
  - `T35/szamlak/uzemanyag/2024-12_uzemanyagkartya_kivonat.pdf` — várt uzemanyag_kivonat, kapott egyeb

### szamla_villany
ok 511 · hibás 14 · jelzett 2 · elszállt 0
- **Csendben hibás** (első 3):
  - `T33/szamlak/villamos_energia/2025-01_villamos_energia_szamla.pdf` — várt ∅ | kapott villamos_energia/halozat 69523 kWh (igazság=régi extract, lehet a régi hibás)
  - `T33/szamlak/villamos_energia/2025-02_villamos_energia_szamla.pdf` — várt ∅ | kapott villamos_energia/halozat 65047 kWh (igazság=régi extract, lehet a régi hibás)
  - `T33/szamlak/villamos_energia/2025-04_villamos_energia_szamla (1).pdf` — várt ∅ | kapott villamos_energia/halozat 65360 kWh (igazság=régi extract, lehet a régi hibás)
- **Jelzett** (első 3):
  - `T39/szamlak/villamos_energia/2025-09_foldgaz_szamla.pdf` — várt foldgaz 4010 kWh | kapott villamos_energia/halozat 4010 kWh (igazság=régi extract, lehet a régi hibás)
  - `scan112/E11_pont_ezres_tol_ig` — várt villamos_energia/halozat 4210 kWh | kapott villamos_energia/halozat 1175.1 kWh

### szamla_gaz
ok 390 · hibás 36 · jelzett 2 · elszállt 0
- **Csendben hibás** (első 3):
  - `T03/szamlak/foldgaz/2025-01_foldgaz_szamla.pdf` — várt ∅ | kapott foldgaz 51112.5 kWh (igazság=régi extract, lehet a régi hibás)
  - `T03/szamlak/foldgaz/2025-02_foldgaz_szamla.pdf` — várt ∅ | kapott foldgaz 46543.3 kWh (igazság=régi extract, lehet a régi hibás)
  - `T03/szamlak/foldgaz/2025-03_foldgaz_szamla.pdf` — várt ∅ | kapott foldgaz 36517.8 kWh (igazság=régi extract, lehet a régi hibás)
- **Jelzett** (első 3):
  - `scan112/G04_gj_felhasznalt_foldgaz` — várt foldgaz 114611 kWh | kapott foldgaz 1.14611e+06 kWh
  - `scan112/G06_eves_elszamolo_reszszamlakkal` — várt foldgaz 412300 kWh | kapott foldgaz 32300 kWh

### szamla_tavho_viz
ok 339 · hibás 4 · jelzett 1 · elszállt 0
- **Csendben hibás** (első 3):
  - `T33/szamlak/viz/2025-Q1_viz_csatorna_szamla.pdf` — várt ∅ | kapott viz 481 m3 (igazság=régi extract, lehet a régi hibás)
  - `T33/szamlak/viz/2025-Q2_viz_csatorna_szamla.pdf` — várt ∅ | kapott viz 432 m3 (igazság=régi extract, lehet a régi hibás)
  - `T33/szamlak/viz/2025-Q3_viz_csatorna_szamla.pdf` — várt ∅ | kapott viz 484 m3 (igazság=régi extract, lehet a régi hibás)
- **Jelzett** (első 3):
  - `rot90/c02_viz_q1` — várt viz 340 m3 | kapott viz 1340 m3

### szamla_pb
ok 49 · hibás 0 · jelzett 1 · elszállt 0
- **Jelzett** (első 3):
  - `rot90/c02_pb_palack_q1` — várt pb_gaz/palack 23 db | kapott pb_gaz/palack 123 db

### kivonat
ok 359 · hibás 3 · jelzett 108 · elszállt 0
- **Csendben hibás** (első 3):
  - `szoveg/U11_forgatott_tablaoldal` — várt uzemanyag/benzin 92.58 l, uzemanyag/gazolaj 803.17 l | kapott ∅
  - `scan112/U11_forgatott_tablaoldal` — várt uzemanyag/benzin 92.58 l, uzemanyag/gazolaj 803.17 l | kapott ∅
  - `scan112/U12_termek_osszesito_gyujtoszamla` — várt uzemanyag/benzin 321 l, uzemanyag/gazolaj 1234.56 l | kapott ∅
- **Jelzett** (első 3):
  - `T06/szamlak/uzemanyag/2025-05_uzemanyagkartya_kivonat_SZKENNELT_1.oldal.jpg` — kapott ∅
  - `T06/szamlak/uzemanyag/2025-05_uzemanyagkartya_kivonat_SZKENNELT_2.oldal.jpg` — kapott ∅
  - `T06/szamlak/uzemanyag/2025-05_uzemanyagkartya_kivonat_SZKENNELT_3.oldal.jpg` — kapott ∅

### helyesbito
ok 19 · hibás 0 · jelzett 0 · elszállt 0

### szamok / cimkek / elofeld / kivonat_sor
Közvetetten mérve: szamok/cimkek a szamla_* kinyerőkön, elofeld az `ocr` soron (szkennelt doksik), kivonat_sor a `kivonat` soron keresztül.

