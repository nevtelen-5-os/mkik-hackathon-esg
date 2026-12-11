# C számítómotor: parancssor, offline fájl, pult

A számítómotor (`backend/esg/calc`) egy sima Python-függvény (`calc.szamol`): bemenet a tétellista, a cégadatok, a
táblák és a cégvezető válaszai, kimenet mind az 54 mező képlettel és forrással, az anomáliák és a kérdések.
Nem kell hozzá szerver, böngésző vagy internet; webalkalmazásként futtatni nem szükséges.

## Használat (a repó gyökeréből, ha a backend függőségei telepítve vannak: `pip install -r backend/requirements.txt`)

| Mire | Parancs |
|---|---|
| Saját cégmappa, beadandó-formátumú kimenet (B + C, a teljes folyamat) | `cd backend` majd `python -m esg futtat <cégmappa> -o ki.json` |
| A C a 01–03 mintacégen: pont, anomáliák, kérdések | `python c-ui/szamol.py` |
| Egy mintacég az eltérő mezőkkel | `python c-ui/szamol.py 02` |
| Egyfájlos, offline eredménylap (telefonra is átküldhető) | `python c-ui/statikus.py` → `c-ui/dist/esg-pult.html` |
| Böngészős pult (nem kötelező) | `python c-ui/szerver.py` → http://127.0.0.1:8862 |

## Amit érdemes tudni

- Csak helyben fut, külső szolgáltatást és nyelvi modellt nem hív: egy számolás 30–50 ms, nulla API-hívás.
- Az offline fájl megnyitáskor sem hív hálózatot, és nem kell hozzá telepítés.
- A mintacégeknél a bemenet a tesztadat (`backend/tests/fixtures/tetelek_0X.json`), amíg a PDF-kinyerő (B) el nem készül.
- Hibánál érthető üzenetet ad, nem programhibát.
