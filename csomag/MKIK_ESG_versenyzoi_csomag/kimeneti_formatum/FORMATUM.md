# A beadandó kimenet formátuma (MKIK-ESG-2026)

A rendszer a feltöltött fájlt **mezőnként egzakt módon** hasonlítja össze a helyes értékekkel. Ezért a formátum szigorú:
minden mezőnek rögzített azonosítója, mértékegysége, típusa és pontossága van (lásd `mezok.json` vagy a résztvevői oldal táblázata).

## JSON (ajánlott)
```json
{
  "formatum": "MKIK-ESG-2026",
  "ceg": "04",
  "ertekek": { "E01": 244.032, "E02": 0, "T03": false, "M01": 33 },
  "anomaliak": ["MERTEKEGYSEG_MJ", "MERTEKEGYSEG_GJ"],
  "forrasok": { "E01": "szamlak/villamos_energia/2025-01_villamos_energia_szamla.pdf – Elszámolt fogyasztás" }
}
```
- `formatum`: mindig `"MKIK-ESG-2026"`.
- `ceg`: a cég azonosítója (`01`, `02`, `03` – mintacégek; `04` – az értékeléskor kiadott rejtett cég).
- `ertekek`: **mind az 54 mező** kötelező (a hiányzó mező 0 pontot ér). Ismeretlen mezőazonosító esetén a feltöltés elutasításra kerül.
- `anomaliak`: a felismert buktatók kódjai (lista, lehet üres). Nem a 30 automatikus pontba számít, hanem a zsűri a „Forráskövethetőség” szempontnál veszi figyelembe.
- `forrasok`: nem kötelező, szabad szöveg mezőnként – a zsűri szúrópróbájához.

## CSV (alternatíva)
Pontosvesszővel tagolt, UTF-8, fejléccel. A `#` kezdetű sorok kötelező metaadatok:
```
#formatum;MKIK-ESG-2026
#ceg;04
mezo;ertek
E01;244,032
T03;nem
M01;33
#anomaliak;MERTEKEGYSEG_MJ,MERTEKEGYSEG_GJ
```
Tizedesvessző és tizedespont is elfogadott; logikai érték: `igen`/`nem` (vagy `true`/`false`).

## Típusok és az összehasonlítás szabálya
| Típus | Elfogadott érték | Összehasonlítás |
|---|---|---|
| `szam` | szám | **helyes, ha legfeljebb fél egységgel tér el a pontos értéktől a mező `tizedes` pontosságán** – vagyis ha a helyesen kerekített érték (holtversenynél mindkét kerekítési irány elfogadott). Kerekítetlenül is beküldhető. |
| `egesz` | egész szám | pontos egyezés |
| `logikai` | `true` / `false` | pontos egyezés |

Szövegként küldött szám (`"244.032"`) a JSON-ban típushibának számít – a feltöltés elutasításra kerül, és a hibalista megmutatja, mit kell javítani.

## Pontszám
Automatikus pont = 30 × (az egyező mezők súlyainak összege / az összes súly). Az energia- és kibocsátási mezők (E, G) háromszoros súlyúak.

## Önellenőrzés feltöltés előtt
```
python3 ellenorzo.py sajat_kimenet.json                 # csak formátum-ellenőrzés
python3 ellenorzo.py sajat_kimenet.json ../fejlesztesi_referencia/01_referencia.json   # összevetés a mintacég helyes megoldásával
```
A webes felületre a mintacégek (01–03) kimenete a verseny alatt bármikor feltölthető: azonnal látszik a mezőnkénti eredmény.
A rejtett cég (04) kimenete csak az értékelési szakaszban tölthető fel, és az eredmény csak a zsűrizés lezárása után nyilvános.
