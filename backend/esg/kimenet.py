"""Beadandó fájl írása a FORMATUM.md szerint (JSON / CSV)."""
from __future__ import annotations

import json
from pathlib import Path

from .katalogus import mezok
from .models import Kimenet


def tipusra_igazit(ertekek: dict) -> dict:
    """Mezőtípus szerinti típus (egesz -> int, szam -> float, logikai -> bool), katalógus-sorrendben.
    Számot NEM kerekít (a formátum kerekítetlen értéket is elfogad)."""
    out = {}
    for k, f in mezok().items():
        v = ertekek.get(k)
        if f["tipus"] == "logikai":
            out[k] = bool(v)
        elif f["tipus"] == "egesz":
            out[k] = int(round(float(v or 0)))
        else:
            out[k] = float(v or 0)
    return out


def beadando_dict(k: Kimenet) -> dict:
    d = k.beadando()
    d["ertekek"] = tipusra_igazit(d["ertekek"])
    return d


def json_iras(k: Kimenet, ut: str | Path) -> None:
    Path(ut).write_text(json.dumps(beadando_dict(k), ensure_ascii=False, indent=2), encoding="utf-8")


def csv_szoveg(k: Kimenet) -> str:
    d = beadando_dict(k)
    sorok = ["#formatum;" + d["formatum"], "#ceg;" + d["ceg"], "mezo;ertek"]
    for mid, v in d["ertekek"].items():
        if isinstance(v, bool):
            s = "igen" if v else "nem"
        else:
            s = repr(v).replace(".", ",") if isinstance(v, float) else str(v)
        sorok.append(f"{mid};{s}")
    sorok.append("#anomaliak;" + ",".join(d["anomaliak"]))
    return "\n".join(sorok) + "\n"


def csv_iras(k: Kimenet, ut: str | Path) -> None:
    Path(ut).write_text(csv_szoveg(k), encoding="utf-8")
