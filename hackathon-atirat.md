# MKIK AI Hackathon – megnyitó (átirat)

Gépi átirat (Whisper), kézzel javítva ahol egyértelmű volt. Bizonytalan helyek: [?].

## Lényeg

- **Téma:** ESG-jelentés generálása KKV-knak a bejövő számláikból és egyéb forrásadataikból.
- **Elvárás:** egyszerű, laptopon futó eszköz komoly IT-háttér nélküli vállalkozóknak. Nem kell „43 AI-modelles űrhajó”.
- **Adatvédelem:** európai adatfeldolgozás előnyben. Plusz pont, ha a program észreveszi és jelzi, megakadályozza, és jobb megoldást ajánl helyette, ha az adat EU-n kívülre menne.
- **Felület:** hackx.hu, belépés a csapatkóddal (elveszett kódhoz újat generálnak, a régit nem mutatják meg). Két rész: versenyzői csomag és csapatfeltöltő.
- **Adat:** 3 mintacég. Excel, szkennelt és szándékosan rosszul szkennelt dokumentumok, a nem egyértelmű esetekhez „ügyvezetői válaszok”.
- **Kimenet:** 54 mező, rögzített mértékegységgel és pontossággal, JSON vagy CSV. Egzakt egyezést néznek, nincs „így is súlyozhatjuk”.
- **Feltöltés:** bármennyiszer, azonnali automatikus pontozással (pont, egyező mezők, anomáliák, formátumhibák). A 3 mintacég nem számít bele a végeredménybe. 5 mp a feltöltések között, mindig az utolsó számít.
- **4. rejtett cég:** zárás előtt 10 perccel nyitják meg, 10 perc van feltölteni. Ez számít, 30/100 pontot ér.
- **Pontozás:** 30 pont a feltöltött eredmény, 15 a forrás visszakövethetősége/átláthatósága (szúrópróbával visszakeresnek a forrásig), 20 a KKV-s használhatóság (olyan laptopon demózzák, amin még nem volt fent a szoftver). Ha szerveres (Apache/PHP + MySQL + ChatGPT/Claude), akkor pontos telepítési leírás kell.
- **ESG-szakértő:** Dr. Remeta [?] Sándor, később érkezik.
- **Logisztika:** étel és ital a szervezői asztal mögött. Dohányzás hátul, ezen az emeleten. A lépcsőházakban csak vészhelyzetben menjetek felfelé, felújítás miatt balesetveszélyes.

---

## Teljes átirat

Mindenki megjelent, a csapatok megalakultak, mindenki jelen van. A mai este egy picit másképp fog zajlani, mint a legutóbbi. Ezzel kapcsolatban szeretnénk megosztani pár fontos infót.

Először is szeretnénk körünkben üdvözölni a Magyar Kereskedelmi és Iparkamara operatív főigazgatóját és főtitkár-helyettesét, Viktóriát [?], illetve Hamar [?] Lászlót, aki pedig a Magyar Kereskedelmi és Iparkamara kabinetvezetője.

Az ESG-ről röviden, mert a mai este az ESG témakörével fog foglalkozni. Az ESG egy betűszó: környezet, társadalom és irányítás. Gyakorlatilag ez egy olyan európai uniós szabályozás, ami kötelezi a vállalatokat arra, hogy a környezetvédelmet minél komolyabban vegyék.

Alapvetően minden bejövő adat, amire szüksége van egy cégnek, megvan a számláikban. Minden adat már most is rendelkezésükre áll, amelyekből az ESG-jelentéseket generálniuk kell. Viszont mivel ezek alapvetően a nagyvállalatok részére kötelezőek, a beszállítói láncban jelentkeznek a problémák: a KKV-k nem tudnak ilyen adatokat adni a nagyvállalatok számára, és emiatt nagyon sok kisvállalkozás esik ki a nagyvállalatok beszállítói láncából. Ehhez nekik egy elég összetett és komoly számítási kupacot kell elvégezniük, és gyakorlatilag ebben fogunk ma este közösen segíteni a KKV-szektornak.

Épp emiatt azt várjuk ettől a szoftvertől, hogy ez most kivételesen ne egy hatalmas, holdraszállásra is képes űrhajó legyen 43 különböző AI-modellel és mindenféle beépített agenttel, hanem az a lényeg, hogy egyszerű, IT-osztállyal, komoly IT-háttérrel nem rendelkező vállalkozók is tudják használni, akár egy laptopon. Az egyszerű használat pontozásra kerül. Látni fogjátok, hogy egy nagyon egzakt pontozási rendszert alakítottunk ki a ma estére, és ebben határozottan benne van az egyszerű vállalkozók számára is használható kezelés.

Nagyon fontos az adatvédelem, mivel bejövő számlák, illetve sokszor üzleti titkok is szerepelnek az ESG-jelentés forrásadataiban. Emiatt nagyon-nagyon fontos, hogy mindig inkább az európai adatfeldolgozásra koncentráljatok. Amennyiben ez nem valósulhat meg, abban az esetben plusz pontot adunk arra, hogyha ezt a program képes felismerni, jelzi, netán megakadályozza, és ajánl helyette egy jó metodikát.

Amit korábban már pár versenyzőnek említettem: egy új verseny-formátummal készültünk. Készítettünk egy weboldalt hackx.hu néven. Az a kód, amit kaptatok, ide lesz érvényes. A regisztrációt alapvetően mindannyian megcsináltátok.

Kettő felület van. Az egyik a versenyzői felület. Itt minden szükséges információ elérhető számotokra, és a teljes versenyzői package-et itt fogjuk kiadni egyszerre, tehát senki nem kapja meg hamarabb az adatokat. A másik az úgynevezett csapatfeltöltési felület. Amikor megkaptátok a package-et, abban benne lesz egy elvárt formátum, hogy milyen módon kérjük a generált adatokat átadni.

Három cég adatát fogjátok megkapni ma este, és ennek a három cégnek a legenerált jelentését fel tudjátok tölteni. Ez egy ellenőrző felület, ami nemcsak a fájl formátumát ellenőrzi: ha formátumhiba vagy bármilyen számítási hiba van benne, jelezni fog a szoftver, hogy eltértetek a referenciaértéktől, és megmondja, hány pontot adna rá a zsűri automatikus része. Bármennyiszer feltölthetitek, mindig le is pontozhatjátok ennek a három cégnek az értékelését, és az, hogy hányszor töltitek föl, nem számít bele a végleges értékelésbe.

Tíz perccel a zárás előtt kinyitunk egy külön package-et, amiben van egy negyedik, rejtett cég. Ennek a rejtett cégnek az eredményeit tíz percetek van feltölteni ugyanezen az oldalon, és ez viszont már beleszámít. A negyedik cég eredményei a 100 elérhető pontból 30-at érnek. Ezzel a nagyon rövid határidővel biztosítjuk, hogy garantáltan manipulációmentes legyen az utolsó adatsor.

Itt látjátok a versenyzői csomagot. Az oldalon a letöltés gomb hamarosan meg fog jelenni, amikor elindítjuk a versenyt. Innen le tudjátok tölteni a három mintacéget. Ebben szándékosan vannak Excel-táblák, szkennelt és szándékosan rosszul szkennelt bemeneti adatok is. Azokra az esetekre, amik nem állapíthatók meg egyértelműen, adtunk ügyvezetői válaszokat, hogy mit mondana erre egy cégvezető.

A pontos kimeneti formátumot megadtuk, erről van egy részletes leírás. Alapvetően 54 mezőnk van, mindegyik rögzített mértékegységgel és pontossággal. JSON vagy CSV formátumot várunk el, és nagyon fontos, hogy a végeredményben egy-az-egyes, egzakt összevetés van, tehát nincs olyan, hogy ezt még így súlyozzuk, meg úgy súlyozzuk.

A csapatkóddal, amit kaptatok, a csapatoldalon így tudtok belépni. Minden csapatnak egyedi kódja van. Ha valaki elfelejti vagy elveszíti, szóljatok, tudunk újat generálni, az eddig kiadottat viszont nem tudjuk újra megmutatni.

A feltöltés itt látszik: ha most feltöltöttünk volna egy céget, látszik, hogy 22,9 pontot kaptunk, hány egyező mező van, és hány anomáliánk van. Ha a fájl hibás, itt megmondjuk, mi a probléma: rossz a logikai érték, ismeretlen a mező, ismeretlen az anomália. Tehát valóban próbálunk segíteni, hogy olyan végeredményt tudjatok produkálni, ami valóban kiadható.

Ami igazán számít, az a negyedik cég: tíz perccel a zárás előtt fogjuk elfogadni tőletek a feltöltését. Nagyon fontos, ha nagyon sietnétek: öt másodperc van a feltöltések között, tehát ha egyszer feltöltötted, öt másodperc múlva töltheted fel még egyszer. Ezt az utolsó, de igen fontos feltöltést bármennyiszer megcsinálhatod, a legutolsó fog számítani.

A pontozást itt láthatjátok: ebből 30 pont a feltöltött eredmény, 15 a forrás-visszakövethetőség, átláthatóság. Mindenkinél lesz egy szúrópróbaszerűen ellenőrzött érték, amit a forrásig visszakövetünk. 20 pont, ami majdnem megegyezik a pontossági értékkel: mennyire használható egy KKV számára. Ezt leginkább úgy szeretnénk demózni, hogy egy olyan laptopra tennénk fel a szoftvert, vagy olyan laptopról futtatnánk, amin ez a szoftver még nem volt fönn. Természetesen, ha valaki olyan formában készíti el a szoftverét, hogy az mondjuk egy sima Apache PHP-tárhelyre felrakható, mondjuk egy MySQL-lel, és onnan connectál át egy ChatGPT-re vagy egy Claude-ra, akkor nyilván ez nem elvárás, viszont ebben az esetben kérünk szépen egy nagyon egzakt leírást, hogy ezt hogyan kell feltelepíteni.

Mivel az ESG-vel vélhetően minden itt jelenlévő talán ma találkozik először, vagy nagyon-nagyon nem ismerős számára, hívtunk egy segítséget Dr. Remeta [?] Sándor személyében. Még sajnos nem ért ide, amint ideér, be fogom mutatni, és ő fog ESG-kérdésekben a segítségetekre lenni. Illetve, ha bármilyen kérdésetek van, itt a szervezői asztalnál állunk rendelkezésetekre, minden információt igyekszünk megadni.

Úgyhogy én ennyit szerettem volna, jó kódolást kívánok! Ételeket és italokat [?], itt mögöttem tudtok fogyasztani, ahogy mindig is. Dohányozni hátra, ezen az emeleten ki tudtok menni. Külön kérés, hogy a lépcsőházakban csak vészhelyzet esetén induljatok felfelé, mert mind a két lépcsőházat felújítjuk, úgyhogy ott jelenleg balesetveszélyes, és nem lesz rá szükségetek az este.

Illetve Németh Dávidot szeretnénk még itt köszönteni körünkben, ha csak digitálisan is. Egy másodperc, mindjárt bekapcsolom egy értekezletbe, és akkor ő is tud köszönteni.

*(online bekapcsolás)*

– Szia, hallunk?
– Igen!
– Na, szuper!
– Kérlek szépen, mondd el te is a köszöntődet. Én a legfontosabb tudnivalókat elmondtam, a versenyzők már kint ülnek, és hamarosan kiadjuk a versenyzői csomagokat.

**Németh Dávid:** Szuper, szuper! Akkor én is nagy szeretettel üdvözlök mindenkit itt az MKIK AI Hackathonon. Nem látlak benneteket, de biztosan nagyon sokan vannak, akik újak, és még nem voltak ilyen eseményen. Biztos vannak olyanok is, akik már az előzőn is ott voltak, vagy valamelyik másik eseményünkön. Az előző nagyon sikeres volt, remélem, ezt is annyira fogjátok élvezni, mint amilyen visszajelzéseket az előzőről kaptunk.

Amit mindenképpen szeretnék elmondani az elején: akik most eljöttetek, nagyon jó időszakban vagytok. Ahogy mindenki gondolta, az AI fejlődése nem lassult az előző eseményünk óta, hanem pont, hogy gyorsult. Szerintem nagyon fontos, hogy mindenki fejlődjön, nézze ezeket a trendeket, és tanuljon erről. Páran írtátok, hogy még nem nagyon használtátok ezeket az eszközöket, de akkor is érdemes csatlakozni, és azt gondolom, mindenki jó helyen van. Az előzőn nagyon sokan segítőkészek voltak, nagyon sokan új dolgokat tanultak, úgyhogy mindenki bátran építsen erre [?]. Hajrá mindenkinek!

– Nagyon szépen köszönjük a köszöntő szavaidat. Most pedig nem maradt más hátra: leülök a gépem elé, és kiadom nektek az első versenyzői package-et. Jó kódolást!
