# Telepítés bérelt szerverre

A program egyetlen Docker-konténer: a felület, az API, a számolás és a magyar OCR egyben. Adatbázis, külön
szolgáltatás és internetes API nem kell hozzá. Ez a leírás egy üres szerverből indul, és odáig megy, hogy a cég
munkatársai böngészőből használják.

## Mi kell hozzá

| | |
|---|---|
| Szerver | bármelyik szolgáltató legkisebb Linux VPS-e; EU-s adatközpontot válasszon, mert a számlák ott tárolódnak |
| Rendszer | Ubuntu 22.04 vagy 24.04 (más Linux is jó, amin fut a Docker) |
| Memória | 2 GB (a futó program kb. 60–200 MB-ot használ, a többi az első buildhez kell) |
| Lemez | 5 GB szabad hely (az image 537 MB, a többi a feltöltött dokumentumoké) |
| Hozzáférés | SSH-belépés `sudo` joggal |

## 1. Telepítés

Lépjen be a szerverre (`ssh felhasznalo@szerver-cime`), és futtassa sorban:

```
curl -fsSL https://get.docker.com | sudo sh
git clone https://github.com/nevtelen-5-os/mkik-hackathon-esg.git
cd mkik-hackathon-esg
sudo docker compose up -d --build
```

1. Az első sor a Docker hivatalos telepítője; a `docker compose` parancsot is felteszi.
2. A második letölti a programot. Git nélkül is megy: a GitHubról letöltött ZIP-et másolja fel (`scp`), és csomagolja ki.
3. Az utolsó sor megépíti és elindítja a konténert. Az első alkalom 1–3 perc, utána másodpercek.

Ellenőrzés a szerveren:

```
curl http://127.0.0.1:8000/api/allapot
```

A válaszban `"ok": true` és `"ocr": true` kell legyen (az OCR a szkennelt számlák olvasásához kell, a konténer tartalmazza).

A konténer a szerver újraindítása után magától elindul.

## 2. Elérés böngészőből

A program telepítés után csak magáról a szerverről érhető el (`127.0.0.1`). Ez szándékos: a programban nincs
belépés, ezért a hozzáférést a szerveren kell szabályozni. Három út van.

### A) Egy ember, SSH-alagúton (nincs mit beállítani)

A saját gépén:

```
ssh -L 8000:127.0.0.1:8000 felhasznalo@szerver-cime
```

Amíg ez a kapcsolat él, a program a saját gépén a http://127.0.0.1:8000 címen nyílik meg. A forgalom titkosított,
más nem éri el.

### B) Az egész iroda, saját domainnel, jelszóval és HTTPS-sel (ajánlott)

Kell hozzá egy domainnév (pl. `esg.cegnev.hu`), amely a szerver IP-címére mutat. A Caddy webszerver a tanúsítványt
magától intézi.

```
sudo apt install -y caddy
caddy hash-password          # beírja a jelszót, kap egy $2a$… kezdetű sort
sudo nano /etc/caddy/Caddyfile
```

A fájl teljes tartalma (a domaint és a kapott sort cserélje ki):

```
esg.cegnev.hu {
    basicauth {
        iroda $2a$14$IDE-A-KAPOTT-SOR
    }
    reverse_proxy 127.0.0.1:8000
}
```

```
sudo systemctl reload caddy
```

Ezután a https://esg.cegnev.hu címen az `iroda` névvel és a megadott jelszóval lehet belépni.

### C) Közvetlenül az IP-címen (csak védett hálózaton)

```
sudo BIND=0.0.0.0 docker compose up -d
```

A program a `http://szerver-ip-cime:8000` címen érhető el, jelszó és titkosítás nélkül. Csak akkor használja, ha a
szolgáltató tűzfalában a 8000-es portot az iroda IP-címére szűkítette. A szerveren futó `ufw` a Docker által
megnyitott portot nem szűri, ezért a szolgáltató felületén kell beállítani.

Más port: `sudo PORT=8010 docker compose up -d`.

## 3. Használat

1. Nyissa meg a címet böngészőben.
2. Húzza be a cég éves dokumentumait (számlák PDF-ben vagy szkennelve, a HR-, flotta- és hulladéktáblázatok, a cégadatok).
3. Válaszoljon a kérdésekre, és nézze át az eltéréseket.
4. Töltse le a jelentést (PDF), a kérdőívet és a gépi kimenetet (JSON, CSV).

Parancssorból, felület nélkül is fut (pl. sok cég egymás után); a parancsok a [README](../README.md) „Parancssor” részében vannak.

## 4. Üzemeltetés

| Mit | Parancs (a `mkik-hackathon-esg` mappában) |
|---|---|
| Fut-e | `sudo docker compose ps` (az állapot `healthy`) |
| Napló | `sudo docker compose logs -f` |
| Leállítás | `sudo docker compose down` |
| Indítás | `sudo docker compose up -d` |
| Frissítés új verzióra | `git pull && sudo docker compose up -d --build` |
| Minden feltöltött dokumentum törlése | `sudo docker compose down -v`, majd `sudo docker compose up -d` |

## 5. Adatok

- A feltöltött dokumentumok a szerveren, a `feltoltesek` Docker-kötetben vannak; máshová nem kerülnek.
- A beolvasás, az OCR, a számolás és a PDF-készítés a konténerben fut, külső szolgáltatást nem hív.
- Nyelvi modell alapból nincs bekapcsolva. Ha kell, a `.env` fájlban adható meg helyi vagy EU-s végpont
  (`cp .env.example .env`); nem EU-s végpontot a program nem hív meg. Részletek a README „LLM” részében.
- Egy feldolgozás dokumentumai a `DELETE /api/futtatas/{id}` hívással törölhetők.
- Mentés: a kötet tartalma egy fájlba menthető:
  `sudo docker run --rm -v mkik-hackathon-esg_feltoltesek:/d -v "$PWD":/ki alpine tar czf /ki/feltoltesek.tgz -C /d .`

## Docker nélkül

Ha a szerveren nem lehet Dockert futtatni, a README „Docker nélkül” része szerint Python 3.10+, Node.js 18+ és
Tesseract (magyar nyelvvel) kell; a `make install && make run` ugyanazt a programot indítja a 8000-es porton.
