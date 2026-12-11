# C számítómotor: ellenőrző pult

Egyoldalas pult a számítómotorhoz (`backend/esg/calc`): a 01–03 mintacégre kiszámolja mind az 54 mezőt, és megmutatja
a pontot a referenciához mérve, az anomáliákat, a cégvezetőnek szóló kérdéseket, valamint mezőnként a képletet és a forrást.
Ez nem a termék felülete (az a `frontend/`), hanem a számolás gyors, szemmel is ellenőrizhető bemutatója.

## Indítás

A repó gyökeréből, ha a backend függőségei már telepítve vannak (`make install`, vagy `pip install -r backend/requirements.txt`):

```
python c-ui/szerver.py
```

Utána nyisd meg: http://127.0.0.1:8862 . Más port: `ESG_C_UI_PORT=8870 python c-ui/szerver.py`.

## Amit érdemes tudni

- Csak helyben fut, külső szolgáltatást és nyelvi modellt nem hív, CDN-t sem tölt be: egy számolás költsége nulla API-hívás.
- Egy cég kiszámolása egyszer történik meg, utána a gyorsítótárból jön. Akkor számol újra, ha a tételfájl, a válaszok,
  a cég Excel-táblái vagy a `backend/esg/calc` kódja megváltozott.
- A bemenet a tesztadat (`backend/tests/fixtures/tetelek_0X.json`), amíg a PDF-kinyerő (B) el nem készül.
- Hibánál a pult érthető üzenetet ad, nem programhibát.
