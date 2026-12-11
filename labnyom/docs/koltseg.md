# Költségmodell: mennyibe kerül egy dokumentum, egy cég, 1000 cég feldolgozása?

Frissítve: 2026-12-11 · gépi változat: `data/koltseg.json` · árfolyam (MNB, 2026-12-11): **1 USD = 339,83 Ft, 1 EUR = 368,31 Ft**

## Röviden

| | Ft / dokumentum | Ft / cég / év | Ft / 1000 cég / év |
|---|---:|---:|---:|
| **Lábnyom (helyi)** | **≈ 0,0001** | **≈ 0,007** | **≈ 7** |
| Legolcsóbb felhős EU-s OCR (Azure Read / Google Doc OCR / Textract Detect) | 0,57 | 26 | 26 100 |
| Legolcsóbb LLM (Claude Haiku 5.5, nem EU-s) | 0,16 | 7,4 | 7 400 |
| Legdrágább (AWS Textract Tables + Forms) | 24,7 | 1 132 | 1 132 100 |

A felhős összegek kicsik. A különbség lényege nem a forint: **a helyi feldolgozásnál a számla egyáltalán nem hagyja el a gépet**, nincs szerződés, adatfeldolgozói megállapodás, API-kulcs vagy szerver, amit üzemeltetni kell.

## Mérés: a dokumentummix (3 mintacég + a 04_like teszt)

| | 01 | 02 | 03 | 04_like | átlag |
|---|---:|---:|---:|---:|---:|
| Szöveges PDF | 40 | 44 | 39 | 56 | |
| PDF-oldalak | 40 | 44 | 61 | 56 | |
| xlsx / json | 4 / 1 | 5 / 1 | 4 / 1 | 5 / 1 | |
| Szkennelt kép (oldal) | 0 | 0 | 3 | 1 | **1,0** |
| Beolvasott dokumentum (pdf+xlsx+json+jpg) | 45 | 50 | 47 | 63 | **51,25** |
| OCR-/képoldal (PDF-oldal + szken) | 40 | 44 | 64 | 57 | **51,25** |

A `tulajdonosi_valaszok.md` nincs beszámítva, mert az eszköz nem olvassa be.

- **Oldal / dokumentum** (PDF- és képdokumentumokra): 205 / 183 = **1,12**. Szinte minden számla 1 oldalas, csak a 03-as cég üzemanyag-kivonatai 3 oldalasak.
- **Token / oldal:** a `pdftotext` kimenete szóközök összevonása után 1588 karakter/oldal. Magyar szövegnél a ~4 karakter/token túl optimista (ékezetek, hosszú szavak, számok), ezért **~3 karakter/tokennel** számolunk: ≈ **530 token/oldal** szövegként. Ez tokenizálót utánzó becslés, nem mért tokenszám. A táblázatok (xlsx CSV-ként) és a json cégenként ≈ 10 500 karakter, azaz ≈ 3500 token.
- **Ennyi időt mértünk:**
  - Szkennelt oldal OCR (Tesseract WASM, headless Chromium): 3,2 / 4,3 / 2,7 s, illetve 2,4 s, azaz **≈ 3,4 s/oldal**.
  - Egy teljes cég szöveges PDF-jei és Excelei Node-ban: **0,3–0,4 s**. Böngészőben oldalanként konzervatívan 0,1 s-mal számolunk.

## Feltevések

- **Helyi költség = áram:** 30 W laptop × mért idő × **80 Ft/kWh**. Ez egy feltételezett magyar üzleti ár hálózati díjjal; nem mért adat. Cégenként ≈ 50 szöveges oldal × 0,1 s + 1 szken × 3,4 s + 2 s indulás ≈ 10 s, ami ≈ 0,007 Ft. A már meglévő gép amortizációja nincs benne.
- **Felhős OCR:** listaár × az összes oldal (51,25/cég), a 0–1M oldalas sávban, az ingyenes keretek nélkül. Ha valaki csak a szkennelt oldalt küldené fel, ez ~1 oldal/cég ≈ 0,5 Ft lenne. Az OCR kimenetéből viszont még ugyanúgy kell elemző és számoló logika, vagyis a felhő a munkának csak egy részét váltja ki.
- **LLM (oldalképből kinyerés):**
  - Bemenet oldalanként: kép-token (Claude: ⌈w/28⌉·⌈h/28⌉ ≈ 1800 egy 1000×1400 px-es oldalra; OpenAI gpt-5.4-mini ≈ 1690; Mistral ≈ 1800, becslés) + 300 token utasítás.
  - Kimenet oldalanként: **400 token** JSON. Ez feltevés: egy közműszámlánál kevesebb, egy 40 soros üzemanyag-kivonatnál több.
  - Cégenként ehhez jön a táblázatok ≈ 3500 bemeneti + 1000 kimeneti tokenje.
  - Egyszeri futással számolunk. A valóságban az LLM-kimenetet ellenőrizni kell, mert számot is hallucinálhat, ezért ez alsó becslés.

## Táblázat (Ft, listaár)

| Opció | Típus | Régió | EU-ban marad? | /oldal | /dokumentum | /cég/év | /1000 cég/év |
|---|---|---|---|---:|---:|---:|---:|
| **Lábnyom (helyi)** | helyi | a saját gép | **igen, ki sem megy** | 0,002 | 0,0001 | 0,007 | 7 |
| Azure DI Read | felhő OCR | West Europe | igen; 24 h tárolás, nem tanít | 0,51 | 0,57 | 26 | 26 100 |
| Azure DI Layout | felhő OCR | West Europe | igen; 24 h, nem tanít | 3,40 | 3,81 | 174 | 174 200 |
| Google Doc AI Enterprise OCR | felhő OCR | eu | igen; nem tanít | 0,51 | 0,57 | 26 | 26 100 |
| Google Doc AI Layout Parser | felhő OCR | eu (csak v1.0) | igen; nem tanít | 3,40 | 3,81 | 174 | 174 200 |
| AWS Textract Detect | felhő OCR | Frankfurt | igen, **de alapból tanításra felhasználható** (opt-out kell) | 0,51 | 0,57 | 26 | 26 100 |
| AWS Textract Tables+Forms | felhő OCR | Frankfurt | igen, **alapból tanítás**, opt-out kell | 22,09 | 24,74 | 1 132 | 1 132 100 |
| Mistral OCR 3 | felhő OCR | EU | igen; nem tanít* | 0,68 | 0,76 | 35 | 34 800 |
| Mistral OCR 4.1 | felhő OCR | EU | igen; nem tanít* | 1,36 | 1,52 | 70 | 69 700 |
| Claude Sonnet 5.5 | LLM | global/US | **nem** (EU csak Bedrock/Vertex, +10%) | 2,79 | 3,12 | 149 | 148 800 |
| Claude Haiku 5.5 | LLM | global/US | **nem** (EU csak Bedrock/Vertex, +10%) | 0,14 | 0,16 | 7,4 | 7 400 |
| OpenAI gpt-5.4-mini | LLM | global | alapból **nem**; EU-régió külön jóváhagyással, +10% | 1,12 | 1,25 | 60 | 59 800 |
| Mistral Small 4 | LLM | EU | igen* (képbemenet nem igazolt) | 0,19 | 0,21 | 10 | 10 100 |
| Mistral Large 4 (a kivezetett Medium helyett) | LLM | EU | igen* | 0,79 | 0,88 | 42 | 41 800 |

\* A Mistral adatkezelési és EU-hosting állításait csak keresési kivonatból ellenőriztük, a help.mistral.ai oldalt nem olvastuk el. A Mistral Medium 3.5 kivezetés alatt áll, és az ára már nincs listázva.

## Javaslat

1. **Alapeset: helyi feldolgozás, ≈ 0 Ft.**
   - Szöveges PDF-ből, Excelből és json-ból nincs mit „felismerni”, a szöveg kiolvasása determinisztikus és ingyenes.
   - Cégenként átlagosan egyetlen szkennelt oldal van, ezt a helyi Tesseract ~3 s alatt elolvassa.
   - Az OCR után soronkénti és végösszeg-ellenőrzés jön. A 03-as cégnél a 119 sorból 119-nél egyezett az ellenőrzőösszeg, 45 sort automatikusan javított, 4 sor maradt kézi ellenőrzésre.
2. **Ha egyszer mégis kellene szerver**, például egy olyan rossz szkennél, amelyet a helyi OCR és az ellenőrzőösszeg együtt sem tud kibogozni:
   - **Mit használnánk:** Google Document AI Enterprise OCR az `eu` régióban. Ára 0,51 Ft/oldal ($1,50/1000), nem tanít az adaton, és havonta 1000 oldal ingyenes. Azonos árú EU-s alternatíva az Azure Read (West Europe).
   - **Mire:** csak a kudarcot valló oldalra, a felhasználó kifejezett hozzájárulásával. Az eredményt ugyanaz a helyi ellenőrzőösszeg ellenőrzi.
   - **Mennyi oldal:** mért legrosszabb esetben 2 oldal/cég (03-as cég: a 4 ellenőrizendő sor 2 oldalon van), átlagosan 0,5. Ez **≈ 1 Ft/cég** listaáron.
   - **1000 cég:** ≈ 2000 oldal/év, havi ~170 oldal, ami a gyakorlatban belefér az ingyenes keretbe.
   - **Miért nem LLM:** a Mistral Small 4 oldalanként olcsóbb lenne (0,19 Ft), de a képbemenete nem igazolt, és egy nyelvi modell kitalálhat számot. Egy ESG-számnak bizonyíthatóan a számlából kell jönnie.

**Őszintén:** felhővel is olcsó lenne a feldolgozás, cégenként 7–150 Ft, a Textract Tables+Forms kivételével. A helyi megoldás előnye tehát elsősorban az, hogy az adat nem kerül ki a gépről, nincs mit üzemeltetni és nincs mihez hozzájárulást kérni. A pénzbeli megtakarítás ehhez képest másodlagos.

## Források (mind 2026-12-11-én olvasva)

- Azure Document Intelligence: https://prices.azure.com/api/retail/prices (hivatalos árlista-API, West Europe; az azure.microsoft.com árlap csak helyőrzőt mutatott). Adatkezelés: https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/document-intelligence/data-privacy-security
- Google Document AI: https://cloud.google.com/document-ai/pricing · Vision: https://cloud.google.com/vision/pricing · régiók: https://docs.cloud.google.com/document-ai/docs/regions
- AWS Textract (eu-central-1): https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonTextract/current/eu-central-1/index.json · adatfelhasználás: https://aws.amazon.com/textract/faqs/
- Mistral (OCR, Small 4, Large 4): https://docs.mistral.ai/inference/pricing
- Anthropic: https://platform.claude.com/docs/en/about-claude/pricing · kép-tokenek: https://platform.claude.com/docs/en/build-with-claude/vision · adatrezidencia: https://platform.claude.com/docs/en/manage-claude/data-residency
- OpenAI: https://developers.openai.com/api/docs/pricing · https://developers.openai.com/api/docs/guides/images-vision · https://developers.openai.com/api/docs/guides/data-residency.md
- Árfolyam: https://www.mnb.hu/arfolyamok (MNB, 2026-12-11)
- Saját mérés: `pdfinfo` és `pdftotext` a mintacégeken; OCR-idők és sorállapotok: `test/ocr/03_aug_rows.json`, `test/ocr/raw_ocr_04.json`
