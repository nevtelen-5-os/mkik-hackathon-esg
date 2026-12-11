# C – Számítási motor: terv (Bendi)

Cél: `calc.szamol(tetelek, cegadatok, valaszok, tablazatok) -> Kimenet` a `modszertan.md` szerint, az 54 mező +
anomáliák + kérdések, minden mezőhöz képlet és forrás. **Mérce: a 01–03 referencia 30/30, minden mező egyezik.**
A rejtett 04-es cégen ugyanez a kód fut, kézi javítás nélkül, ezért minden szabály általános (nincs cégre szabott ág).

## Bemenet (A szerződése, `docs/ADATSZERZODES.md`) – nem változtatok rajta

- `tetelek`: számlák/kivonatok (B), eredeti egységben, számolás nélkül.
- `tablazatok`: nyers xlsx-sorok (HR, ledolgozott órák, baleset, hulladék, flotta, napelem).
- `cegadatok`: `00_cegadatok.json` (árbevétel, telephely-terület).
- `valaszok`: cégvezetői válaszok (P, C, T03; anomáliákra adott válaszok az `egyeb`-ben).

## Mezőnkénti szabályok

| Mezők | Szabály (modszertan.md) |
|---|---|
| E01 | Σ hálózati villamos kWh, tárgyévre napok arányában; helyesbítő felülírja az eredetit; hiányzó hónap = mérőállás-különbség (szomszédos számlák záró/nyitó állása); /1000 |
| E02 | napelem `Helyben felhasznált` (xlsx `napelem` vagy tétel `napelem_sajat`), a betáplált nem |
| E03 | földgáz kWh; MJ→/3,6; csak m³+hőérték → m³×MJ/m³/3,6 |
| E04 | távhő GJ×277,78 (vagy kWh) |
| E05/E06 | gázolaj/benzin liter × kWh/l (10,0 / 9,1); AdBlue, mosás, ablakmosó stb. kizárva |
| E07 | LPG/PB: palack db × 11,5 kg × 12,8 kWh/kg; liter × 6,9 |
| E08 | E01+…+E07 · E09 = E02 + igazoltan megújuló vásárolt áram · E10 = E08 − E09 · E11 = E09/E08×100 |
| G01 | (gáz kWh×0,202 + gázolaj l×2,66 + benzin l×2,31 + LPG kg×2,94 / l×1,61)/1000 |
| G02 | helyalapú: (hálózati kWh×0,23 + távhő kWh×0,18)/1000 (zöldáram NEM csökkenti) |
| G03, G04 | G01+G02; G03 / nettó árbevétel (millió Ft) |
| T01–T03 | cégadatok telephelyek / válasz |
| V01 | Σ víz m³ (tárgyévre arányosítva) |
| H01–H07 | kg→t; veszélyes = HAK-kód `*`; R2–R11 / R1 / D; H07 = H04/H01×100 |
| M01–M10 | év végi állomány; nyitó = 01.01-én munkaviszonyban; fluktuáció = kilépők/((nyitó+záró)/2)×100 |
| S01–S04 | baleset ≥1 nap kieséssel („csak elsősegély” nem); Σ ledolgozott óra; ráta /10⁶ óra |
| J01–J06 | minimálbér 290 800×heti óra/40; bérszakadék órabérből (havi/(heti óra×52/12)), év végi állomány; kollektív %; képzési átlag nemenként |
| C01–C02, P01–P06 | cégvezetői válasz |

Közbenső érték **soha nem kerekül** (a referenciafájlok is kerekítetlenek).

## Anomáliák (csak a katalógus 12 kódja)

HELYESBITO_SZAMLA (van `helyesbitett_szamlaszam`), HIANYZO_SZAMLA (havi/negyedéves sorban lyuk),
IDOSZAK_ATNYULIK (időszak a tárgyéven kívülre nyúlik), KIUGRO_ERTEK (havi érték a medián 2× felett vagy fele alatt),
SZKENNELT_DOKUMENTUM (`szkennelt`), NEM_UZEMANYAG_TETEL, FLOTTA_VALTOZAS (tankolt rendszám nincs a flottalistán),
MERTEKEGYSEG_MJ/GJ/TONNA/DARAB_KG (eredeti egység), MINIMALBER_ALATT (J01 hamis).
A 01–03 referencia anomálialistájával egyezést tesztelek (a zsűri a forráskövethetőségnél nézi).

## Kérdések a cégvezetőnek

A megválaszolatlan P/C/T03 mellett az anomáliákból: hiányzó számla, eladott/új jármű, átnyúló időszak –
`egyeb.<kulcs>` kulccsal. A szám ettől nem változik (a módszertan szabálya dönt), a válasz a jelentésbe kerül.

## Tesztelés

1. `tests/fixtures/tetelek_0X.json`: a 01–03 számláinak tétellistája a szerződés szerint (a B kimenetének
   célállapota is; a szkennelt 03/08-as kivonat kézzel átírva). Ezzel C független B-től.
2. `tests/test_calc.py`: fixtures + xlsx-táblák + `peldak/valaszok` → mind az 54 mező egyezik a referenciával
   (ellenorzo.py szabálya), és az anomálialista is.
3. Egységtesztek a kockázatos szabályokra: időarányosítás, helyesbítés, mérőállásos pótlás, PB-palack, kizárt tételek.
4. Amint B kész: `make ellenoriz` a valódi kinyeréssel, majd `tools/feltolt.py` → `PONT 01=.. 02=.. 03=..`.

## Ütem

19:00 terv · 19:30 munkaerő + hulladék + víz zöld · 20:00 energia + ÜHG zöld a fixture-ökön · 20:20 anomáliák +
kérdések · 20:30 B-vel összekötve, feltöltés · 21:15 freeze · 21:50 04-es futtatás A-val.
