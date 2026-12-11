"""Adatszerződés (pydantic). Az egyetlen igazságforrás leírása: docs/ADATSZERZODES.md.

extract (B) -> Beolvasas  ->  calc (C) -> Kimenet  ->  api (A) / CLI
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

TetelTipus = Literal[
    "villamos_energia", "foldgaz", "uzemanyag", "viz", "tavho", "pb_gaz", "hulladek", "egyeb"
]
Egyseg = Literal["kWh", "m3", "l", "MJ", "GJ", "kg", "t", "db"]


class Forras(BaseModel):
    """Hol található az adat. `fajl` a cégmappához relatív út (pl. szamlak/viz/2025-Q1_....pdf)."""
    fajl: str
    oldal: Optional[int] = None      # PDF/JPG oldalszám (1-től)
    lap: Optional[str] = None        # xlsx munkalap neve
    sor: Optional[int] = None        # xlsx sor (1-től, ahogy Excelben látszik) vagy PDF tételsor
    szoveg: Optional[str] = None     # az eredeti szövegrészlet, amiből az érték jött (pl. "Elszámolt fogyasztás 6 191 kWh")


class Mennyiseg(BaseModel):
    mennyiseg: float
    egyseg: Egyseg


class Tetel(BaseModel):
    """Egy számlából/kivonatból kinyert mennyiségi tétel (B állítja elő, C fogyasztja).

    Kötelező mezők: tipus, mennyiseg, egyseg, forras. Minden más opcionális (visszafelé kompatibilis).
    """
    tipus: TetelTipus
    mennyiseg: float
    egyseg: Egyseg
    idoszak_tol: Optional[str] = None            # "2025-01-01" (ISO dátum)
    idoszak_ig: Optional[str] = None             # "2025-01-31"
    osszeg_ft: Optional[float] = None            # nettó, ha van; különben bruttó (megjegyzésben jelezve)
    szamlaszam: Optional[str] = None
    helyesbitett_szamlaszam: Optional[str] = None  # helyesbítő számlánál az eredeti számla sorszáma
    forras: Forras
    megjegyzes: Optional[str] = None
    # --- bővítések (mind opcionális) ---
    alfajta: Optional[str] = None
    """Pontosítás a tipuson belül:
    villamos_energia: halozat | napelem_sajat | napelem_betaplalt | napelem_termelt
    uzemanyag:        gazolaj | benzin | lpg | nem_uzemanyag (AdBlue, mosás, ablakmosó...)
    pb_gaz:           palack (egyseg=db, palack_kg kitöltve) | kg | l
    """
    datum: Optional[str] = None                  # tranzakció / átadás napja (üzemanyagkártya-sor)
    rendszam: Optional[str] = None               # jármű rendszám / azonosító
    termek: Optional[str] = None                 # eredeti termék-/tételnév a dokumentumon
    meroallas_nyito: Optional[float] = None      # mérőállás (ugyanabban az egységben, mint a mennyiség)
    meroallas_zaro: Optional[float] = None
    tovabbi_mennyisegek: list[Mennyiseg] = Field(default_factory=list)  # pl. földgáz m3 a kWh mellett
    hoertek_mj_m3: Optional[float] = None        # földgáz hőérték, ha csak m3 van
    palack_kg: Optional[float] = None            # PB-gáz palack töltettömege (pl. 11.5)
    megujulo_igazolt: bool = False               # származási garancia / zöldáram-igazolás a számlán
    szkennelt: bool = False                      # OCR-ral olvasva
    ocr_bizonyossag: Optional[float] = None      # 0..1, ha OCR
    eredeti_mennyiseg: Optional[float] = None    # helyesbítőn: "Eredetileg elszámolt"
    kulonbozet: Optional[float] = None           # helyesbítőn: "Különbözet"


class TablazatSor(BaseModel):
    sor: int                                     # Excel-sorszám
    ertekek: dict[str, Any]                      # fejléc -> cellaérték (nyers, ahogy az xlsx-ben van)


class Tablazat(BaseModel):
    """Nyers xlsx-tábla (HR, baleset, hulladék, flotta, napelem...). C számol belőle."""
    kategoria: Literal[
        "hr_munkavallalok", "hr_ledolgozott_orak", "munkabaleset", "hulladek", "flotta", "napelem", "egyeb"
    ]
    fajl: str
    lap: str
    cim: Optional[str] = None                    # az A1 cellában lévő cím, ha van
    fejlec: list[str]
    sorok: list[TablazatSor]


class FajlInfo(BaseModel):
    fajl: str
    formatum: str                                # pdf | jpg | png | xlsx | json | md | egyeb
    szkennelt: bool = False
    feldolgozva: bool = True
    hiba: Optional[str] = None


class Beolvasas(BaseModel):
    """extract.beolvas() eredménye."""
    ceg_mappa: str
    cegadatok: dict[str, Any]
    tetelek: list[Tetel] = Field(default_factory=list)
    tablazatok: list[Tablazat] = Field(default_factory=list)
    fajlok: list[FajlInfo] = Field(default_factory=list)
    figyelmeztetesek: list[str] = Field(default_factory=list)


class Valaszok(BaseModel):
    """A cégvezető válaszai a hiánypótló kérdésekre (UI-ból vagy --valaszok JSON-ból).
    None = nem válaszolt még."""
    kornyezetvedelmi_szabalyzat: Optional[bool] = None   # P01 / K01
    iso14001: Optional[bool] = None                      # P02 / K02
    munkavedelmi_szabalyzat: Optional[bool] = None       # P03 / K16
    etikai_kodex: Optional[bool] = None                  # P04 / K19
    visszaeles_bejelentes: Optional[bool] = None         # P05 / K21
    beszallitoi_kodex: Optional[bool] = None             # P06 / K22
    korrupcios_eliteles_db: Optional[int] = None         # C01
    korrupcios_birsag_ft: Optional[int] = None           # C02
    vedett_terulet_1km: Optional[bool] = None            # T03 / K11
    osszterulet_m2: Optional[int] = None                 # T01 (felülírja a cegadatok-at)
    beepitett_terulet_m2: Optional[int] = None           # T02
    egyeb: dict[str, Any] = Field(default_factory=dict)  # anomáliákhoz adott válaszok, szabad kulcsokkal


class MezoReszlet(BaseModel):
    """Egy kimeneti mező nyomon követhetősége."""
    ertek: Any
    mertekegyseg: Optional[str] = None
    keplet: str = ""                             # pl. "Σ villamos_energia.halozat kWh / 1000"
    forrasok: list[Forras] = Field(default_factory=list)
    megjegyzes: Optional[str] = None


class Kerdes(BaseModel):
    """Kérdés a cégvezetőnek (pl. hiányzó számla, eladott jármű)."""
    kulcs: str                                   # Valaszok mezőneve vagy egyeb.<kulcs>
    kerdes: str
    tipus: Literal["igen_nem", "szam", "szoveg"] = "igen_nem"


class Kimenet(BaseModel):
    formatum: str = "MKIK-ESG-2026"
    ceg: str
    ertekek: dict[str, Any]
    anomaliak: list[str] = Field(default_factory=list)
    forrasok: dict[str, str] = Field(default_factory=dict)       # mezőnként szabad szöveg (beadandóba)
    reszletek: dict[str, MezoReszlet] = Field(default_factory=dict)  # csak UI/riport, NEM kerül a beadandóba
    kerdesek: list[Kerdes] = Field(default_factory=list)

    def beadando(self) -> dict:
        """A FORMATUM.md szerinti, ellenorzo.py által elfogadott dict."""
        return {
            "formatum": self.formatum,
            "ceg": self.ceg,
            "ertekek": self.ertekek,
            "anomaliak": self.anomaliak,
            "forrasok": self.forrasok,
        }
