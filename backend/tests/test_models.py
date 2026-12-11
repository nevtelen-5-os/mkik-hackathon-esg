from esg.models import Tetel


def test_tetel_alap_szerzodes():
    t = Tetel.model_validate({
        "tipus": "villamos_energia", "mennyiseg": 6191, "egyseg": "kWh",
        "idoszak_tol": "2025-04-01", "idoszak_ig": "2025-04-30", "osszeg_ft": 452377,
        "szamlaszam": "DTM-2025-0101004", "helyesbitett_szamlaszam": None,
        "forras": {"fajl": "szamlak/villamos_energia/2025-04_villamos_energia_szamla.pdf", "oldal": 1},
        "megjegyzes": "",
    })
    assert t.alfajta is None and t.szkennelt is False
