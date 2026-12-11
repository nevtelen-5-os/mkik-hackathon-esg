"""Beadandó fájl írása a FORMATUM.md szerint (JSON / CSV)."""
from __future__ import annotations

import json
import math
from pathlib import Path

from .katalogus import anomalia_kodok, mezok
from .models import Kimenet


def tipusra_igazit(ertekek: dict) -> dict:
    """Mezőtípus szerinti típus (egesz -> int, szam -> float, logikai -> bool), katalógus-sorrendben.
    Számot NEM kerekít (a formátum kerekítetlen értéket is elfogad)."""
    out = {}
    for k, f in mezok().items():
        v = ertekek.get(k)
        if f["tipus"] == "logikai":
            out[k] = v.strip().lower() in {"igen", "true", "1", "i"} if isinstance(v, str) else bool(v)
        elif f["tipus"] == "egesz":
            out[k] = int(round(_szam(v)))
        else:
            out[k] = _szam(v)
    return out


def _szam(v) -> float:
    """Bármi -> véges float (None/NaN/inf/értelmezhetetlen szöveg -> 0.0), hogy a kimenet mindig érvényes JSON."""
    try:
        x = float(str(v).replace(" ", "").replace(",", ".")) if isinstance(v, str) else float(v or 0)
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def beadando_dict(k: Kimenet) -> dict:
    d = k.beadando()
    d["ertekek"] = tipusra_igazit(d["ertekek"])
    kodok = anomalia_kodok()
    d["anomaliak"] = list(dict.fromkeys(a for a in d.get("anomaliak") or [] if a in kodok))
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
