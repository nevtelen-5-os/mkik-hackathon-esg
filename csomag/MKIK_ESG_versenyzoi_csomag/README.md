# MKIK AI hackaton – KKV ESG-jelentés asszisztens: versenyzői csomag

> **Minden adat FIKTÍV.** A cégek, számlák, szolgáltatók és személyes adatok kitaláltak, kizárólag erre a versenyre készültek.

## Tartalom
| Mappa | Mit tartalmaz |
|---|---|
| `mintacegek/` | Három fiktív cég teljes 2025-ös dokumentációja (számlák PDF-ben, HR/flotta/hulladék Excelben, tulajdonosi válaszok) |
| `tamogato_anyagok/` | `modszertan.md` (a számítás szabályai – ezek szerint pontozunk), emissziós tényezők, VSME-adatpontok, kérdőív |
| `kimeneti_formatum/` | **A beadandó fájl formátuma:** `FORMATUM.md`, `mezok.json` (mezőkatalógus), `sablon.json`, `sablon.csv`, `ellenorzo.py` |
| `fejlesztesi_referencia/` | A három mintacég helyes megoldása a beadandó formátumban – önellenőrzéshez |

## A legfontosabb tudnivalók
- A rendszer **mezőnként egzakt egyezést** vizsgál a `mezok.json`-ban megadott pontossággal. Közbenső értéket ne kerekítsetek.
- A `tulajdonosi_valaszok.md` azt tartalmazza, amit a cégvezető felelne, ha az eszköz megkérdezi; az eszköz ne olvassa be közvetlenül.
- A mintacégek kimenetét a verseny alatt bármikor feltölthetitek a csapatfelületre – azonnal látjátok a mezőnkénti eredményt.
- Az értékeléskor egy új, rejtett cég dokumentumait kapjátok meg; erre kell a végső kimenetet feltölteni.

## Gyors önellenőrzés
```
cd kimeneti_formatum
python3 ellenorzo.py sajat_kimenet.json ../fejlesztesi_referencia/01_Kovaszos_Kenyer_Kft_referencia.json
```
