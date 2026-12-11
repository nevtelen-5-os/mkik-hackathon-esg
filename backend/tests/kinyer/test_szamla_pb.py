"""szamla_pb + egyeb: szintetikus Dokumentum-okkal (szavak sorokba rakva), a valós layoutok csapdáival."""
from esg.kinyer.alap import Dokumentum, Oldal, Szo
from esg.kinyer import egyeb, szamla_pb


def _dok(sorok: list[str], tipus="pb_gaz", forras="szoveg", conf=100.0) -> Dokumentum:
    szavak = []
    for i, s in enumerate(sorok):
        x = 10.0
        for w in s.split():
            szavak.append(Szo(w, x, 20.0 * i, x + 6 * len(w), 20.0 * i + 10, conf=conf))
            x += 6 * len(w) + 4
    return Dokumentum("szamlak/pb_gaz/x.pdf", [Oldal("szamlak/pb_gaz/x.pdf", 1, 600, 800, szavak, forras=forras)],
                      tipus=tipus, szkennelt=forras == "ocr")


PALACK = [
    "PB-Minta Palackforgalmazó Bt.", "2600 Vác, Palack u. 9.", "Számla – PB-gáz palackcsere",
    "Számla sorszáma PBM-2025-34001", "Teljesítési időszak 2025.01.01. – 2025.03.31.",
    "Tétel Mennyiség Egységár (nettó) Nettó összeg (Ft)",
    "Targoncagáz palack 11,5 kg (töltetcsere) 6 db 9 850,00 Ft/db 59 100",
    "Kiszállítási díj 1 alkalom 6 500,00 Ft/alkalom 6 500", "Nettó összesen 65 600", "Fizetendő bruttó 83 312",
]


def test_palack_db_es_meret():
    t = szamla_pb.tetelek(_dok(PALACK))
    assert len(t) == 1
    t = t[0]
    assert (t.mennyiseg, t.egyseg, t.alfajta, t.palack_kg) == (6, "db", "palack", 11.5)
    assert (t.idoszak_tol, t.idoszak_ig, t.szamlaszam, t.osszeg_ft) == ("2025-01-01", "2025-03-31", "PBM-2025-34001", 59100)
    assert t.megjegyzes is None


def test_db_csak_fejlecben_kg_os_palack_letet_kizarva():
    t = szamla_pb.tetelek(_dok([
        "Számla sorszáma GPB-2025-0331", "Teljesítési időszak 2025.01.01. – 2025.03.31.",
        "Megnevezés Menny. (db) Egységár (Ft) Nettó (Ft)",
        "Propán-bután töltet, 11,5 kg-os ipari palack (csere) 12 9 850,00 118 200",
        "Palackletét (új palack) 2 15 000,00 30 000", "Kiszállítás 1 6 500,00 6 500"]))
    assert [(x.mennyiseg, x.egyseg, x.palack_kg) for x in t] == [(12, "db", 11.5)]


def test_tartaly_kg_szallitolevel_szam_a_megnevezesben():
    t = szamla_pb.tetelek(_dok([
        "Számla sorszáma GPB-2025-T-0112", "Teljesítés 2025.02.14.",
        "Megnevezés Mennyiség Egységár Nettó (Ft)",
        "Propán (tartályos), szállítólevél 4471 1 840 kg 389,00 Ft/kg 715 760",
        "Tartálybérleti díj (2,7 m³-es tartály) 1 hó 9 900 Ft/hó 9 900"]))
    assert [(x.mennyiseg, x.egyseg, x.alfajta, x.idoszak_tol, x.idoszak_ig) for x in t] == \
        [(1840, "kg", "kg", "2025-02-14", "2025-02-14")]


def test_tartaly_meret_es_merlegjegy_nem_duplaz():
    t = szamla_pb.tetelek(_dok([
        "Tartály azonosító T-4866 (4 850 l)", "Lefejtett mennyiség (mérlegjegy 1 021 kg", "szerint)",
        "Tétel Mennyiség Egységár (nettó) Nettó összeg (Ft)",
        "Propán-bután gáz (tartályos) 1 021 kg 398,00 Ft/kg 406 358"]))
    assert [(x.mennyiseg, x.egyseg) for x in t] == [(1021, "kg")]


def test_liter_korrigalt_nyer_es_ocr_l_mint_1():
    sorok = ["Termék LPG (propán-bután keverék, 60/40)", "Megnevezés Mennyiség Egységár Nettó (Ft)",
             "Kiadott mennyiség (mért, átfolyásmérő) 2 350 l",
             "Számlázott mennyiség (15 °C-ra korrigált) 2 318 l 329,00 Ft/l 762 622",
             "Tartálybérlet 1 db 12 000 Ft/db 12 000"]
    assert [(x.mennyiseg, x.egyseg) for x in szamla_pb.tetelek(_dok(sorok))] == [(2318, "l")]
    ocr = ["Termék LPG (propán-bután keverék, 60/40)", "IMegnevezés ] Mennyiség [ Egységár Nettó (Ft)",
           "(Kiadott mennyiség (mért, átfolyásmérő) i j 2 350 1] j ]",
           "[Számlázott mennyiség (15 9C-ra korrigált) — I 2 318 1 329,00 Ft/1/ 762 622]"]
    t = szamla_pb.tetelek(_dok(ocr, forras="ocr", conf=80))
    assert [(x.mennyiseg, x.egyseg) for x in t] == [(2318, "l")]
    assert t[0].szkennelt and t[0].ocr_bizonyossag == 0.8


def test_ocr_elveszett_vesszok():
    t = szamla_pb.tetelek(_dok(["(Propárrtazán tóltat, 115 kg-os ipart palack (csere) 12! 985000 118 200"], forras="ocr"))
    assert [(x.mennyiseg, x.egyseg, x.palack_kg) for x in t] == [(12, "db", 11.5)]


def test_palackmeret_hianyzik_hangos():
    t = szamla_pb.tetelek(_dok(["Megnevezés Menny. (db) Egységár Nettó", "PB gázpalack csere 4 9 850,00 39 400"]))
    assert [(x.mennyiseg, x.egyseg, x.palack_kg) for x in t] == [(4, "db", None)]
    assert "palackméret" in t[0].megjegyzes


def test_pb_sor_mas_szamlaban_csak_eros_kulcsszoval():
    sorok = ["Villamosenergia-számla", "Tétel Mennyiség Egységár Nettó",
             "Villamos energia díj 1 200 kWh 48,60 Ft/kWh 58 320",
             "Gázpalack töltet 11,5 kg 3 db 9 850,00 Ft/db 29 550",
             "Kábel 10 db 1 000,00 Ft/db 10 000"]
    t = szamla_pb.tetelek(_dok(sorok, tipus="villamos_energia"))
    assert [(x.mennyiseg, x.egyseg, x.palack_kg) for x in t] == [(3, "db", 11.5)]
    assert szamla_pb.tetelek(_dok(["Kábel 10 db 1 000,00 Ft/db 10 000"], tipus="villamos_energia")) == []


def test_ures_dok():
    assert szamla_pb.tetelek(Dokumentum("x.pdf", [])) == []


# ---------------------------------------------------------------- egyeb

def test_hulladek_pdf():
    t = egyeb.hulladek_pdf(_dok([
        "Hulladékátvételi igazolás", "Átadás dátuma 2025.03.12.",
        "EWC-kód Megnevezés Mennyiség",
        "15 01 01 Papír és karton csomagolási hulladék 1 250 kg",
        "13 02 05* Ásványolaj alapú motorolaj 0,35 t", "Összesen 1 600 kg"], tipus="hulladek"))
    assert [(x.mennyiseg, x.egyseg, x.termek[:9]) for x in t] == [(1250, "kg", "15 01 01 "), (0.35, "t", "13 02 05*")]
    assert t[1].megjegyzes and "veszélyes" in t[1].megjegyzes
    assert egyeb.hulladek_pdf(_dok(PALACK)) == []


def test_zaj():
    assert not egyeb.zaj(_dok(PALACK))
    assert egyeb.zaj(_dok(["Árajánlat", "PB-gáz palack 11,5 kg 20 db 9 850 Ft/db"]))
    assert "szerződés" in egyeb.zaj_ok(_dok(["Villamosenergia-adásvételi szerződés", "Felek megállapodnak..."]))
    assert egyeb.zaj(_dok(["Tisztelt Ügyfelünk!", "Tájékoztatjuk, hogy az árak változnak.", "Üdvözlettel"]))
    assert egyeb.zaj(_dok(["Díjbekérő", "Számla sorszáma X-1"]))
    ki24 = _dok(["Üzemanyagkártya-kivonat", "Időszak: 2024.12.01. – 2024.12.31."])
    assert "előtti" in egyeb.zaj_ok(ki24)
    assert "utáni" in egyeb.zaj_ok(_dok(["Számla sorszáma A-1", "Elszámolási időszak 2026.01.01. – 2026.01.31."]))
    # évhatáron átnyúló: NEM zaj
    assert not egyeb.zaj(_dok(["Számla sorszáma A-2", "Elszámolási időszak 2025.12.01. – 2026.01.31."]))
    assert egyeb.zaj(_dok(["Számla sorszáma B-1", "Teljesítés dátuma 2024.12.20."]))
    assert not egyeb.zaj(Dokumentum("x.pdf", []))


def test_zaj_kozmu_teljesites_kovetkezo_evben_nem_zaj():
    d = _dok(["Villamosenergia-számla", "Számla sorszáma V-1", "Teljesítés dátuma 2026.01.10."], tipus="villamos_energia")
    assert not egyeb.zaj(d)
    d = _dok(["Számla – PB-gáz", "Számla sorszáma P-1", "Teljesítés dátuma 2026.01.10."])
    assert "tárgyéven kívüli" in egyeb.zaj_ok(d)


def test_autogaz_kivonatban_nem_pb():
    d = _dok(["2025.03.01. Szolnok ABC-123 Autógáz (propán-bután) 40,00 l 320,00 12 800"], tipus="uzemanyag_kivonat")
    assert szamla_pb.tetelek(d) == []


def test_kivonat_nem_szamla_mondat_nem_zaj():
    d = _dok(["Üzemanyagkártya havi tranzakciós kivonat – 2025. december",
              "2025.12.01. Szolnok ABC-123 Gázolaj 40,00 l 600,00 24 000",
              "2025.12.02. Szolnok ABC-123 Gázolaj 40,00 l 600,00 24 000",
              "2025.12.03. Szolnok ABC-123 Gázolaj 40,00 l 600,00 24 000",
              "A kivonat nem számla; a gyűjtőszámlát külön küldjük."], tipus="uzemanyag_kivonat")
    assert not egyeb.zaj(d)
    d24 = _dok(["Üzemanyagkártya havi tranzakciós kivonat – 2024. december",
                "2024.12.01. Szolnok ABC-123 Gázolaj 40,00 l 600,00 24 000",
                "2024.12.02. Szolnok ABC-123 Gázolaj 40,00 l 600,00 24 000",
                "2024.12.03. Szolnok ABC-123 Gázolaj 40,00 l 600,00 24 000"], tipus="uzemanyag_kivonat")
    assert "tárgyéven kívüli kivonat" in egyeb.zaj_ok(d24)
