"""elofeld.normalizal: orientáció, ferdeség, no-op tiszta oldalon, megvilágítás, bemeneti módok."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from esg.kinyer import elofeld

SOROK = [
    "Földgázszámla – Kárpát Minta Gázszolgáltató Zrt.",
    "Számla sorszáma: KMG-2025-131002   Számla kelte: 2025.03.07.",
    "Elszámolási időszak: 2025.02.01. – 2025.02.28.",
    "Nyitó mérőállás 142 978 m³   Záró mérőállás 184 526 m³",
    "Elfogyasztott gázmennyiség: 41 548 m³ (hőérték 33,98 MJ/m³)",
    "Földgáz energiadíj 8 450 863 Ft, rendszerhasználati díj 1 541 431 Ft",
    "Nettó összesen 9 992 294 Ft   ÁFA 27% 2 697 919 Ft",
    "Fizetendő bruttó 12 690 213 Ft – fizetési határidő 2025.03.22.",
    "Felhasználási hely: 6600 Szentes, Kertész sor 90.",
    "Kérjük, a befizetéskor a számla sorszámát tüntesse fel. Köszönjük!",
]


def _font(meret: int):
    try:
        return ImageFont.load_default(size=meret)
    except TypeError:  # régi Pillow
        return ImageFont.load_default()


@pytest.fixture(scope="module")
def oldal() -> Image.Image:
    """Szintetikus, 150 dpi-s A4 álló oldal magyar szöveggel és egy táblázatvonallal."""
    im = Image.new("L", (1240, 1754), 255)
    d = ImageDraw.Draw(im)
    f = _font(26)
    y = 120
    for _ in range(3):
        for s in SOROK:
            d.text((90, y), s, fill=0, font=f)
            y += 44
        d.line((90, y + 6, 1150, y + 6), fill=0, width=2)
        y += 40
    return im


def test_tiszta_allo_oldal_noop(oldal):
    ki, forg, ferd = elofeld.normalizal(oldal)
    assert forg == 0 and ferd == 0.0
    assert ki.mode == "L" and ki.size == oldal.size
    assert np.array_equal(np.asarray(ki), np.asarray(oldal))


@pytest.mark.parametrize("szog", [90, 180, 270])
def test_orientacio(oldal, szog):
    be = oldal.rotate(szog, expand=True)
    ki, forg, ferd = elofeld.normalizal(be)
    assert forg == szog
    assert abs(ferd) < 0.3
    assert ki.size == oldal.size


@pytest.mark.parametrize("szog", [-7.0, -3.0, 2.0, 4.5, 9.0])
def test_ferdeseg(oldal, szog):
    be = oldal.rotate(szog, resample=Image.BICUBIC, expand=True, fillcolor=255)
    ki, forg, ferd = elofeld.normalizal(be)
    assert forg == 0
    assert abs(ferd - szog) <= 0.3


def test_forgatas_es_ferdeseg_egyutt(oldal):
    be = oldal.rotate(3.0, resample=Image.BICUBIC, expand=True, fillcolor=255).rotate(180, expand=True)
    _, forg, ferd = elofeld.normalizal(be)
    assert forg == 180
    assert abs(ferd - 3.0) <= 0.3


def test_megvilagitas_kiegyenlites(oldal):
    a = np.asarray(oldal, dtype=np.float32)
    gradiens = np.linspace(0.55, 1.0, a.shape[1], dtype=np.float32)[None, :]
    be = Image.fromarray((a * gradiens).astype(np.uint8), "L")
    ki, forg, ferd = elofeld.normalizal(be)
    assert forg == 0 and abs(ferd) < 0.3
    k = np.asarray(ki)
    hatter_bal = np.median(k[40:100, 20:80])     # üres sarok a sötét oldalon
    assert hatter_bal > 225                        # kiegyenlítés előtt ~140


@pytest.mark.parametrize("mod", ["RGB", "RGBA", "1", "P"])
def test_bemeneti_modok(oldal, mod):
    be = oldal.convert(mod)
    ki, forg, ferd = elofeld.normalizal(be)
    assert ki.mode == "L" and forg == 0 and ferd == 0.0


def test_numpy_bemenet(oldal):
    ki, forg, _ = elofeld.normalizal(np.asarray(oldal.rotate(90, expand=True)))
    assert isinstance(ki, Image.Image) and forg == 90


def test_ures_es_apro_kep():
    for im in (Image.new("L", (10, 10), 255), Image.new("L", (800, 1100), 255), Image.new("L", (800, 1100), 0)):
        ki, forg, ferd = elofeld.normalizal(im)
        assert forg == 0 and ferd == 0.0 and ki.size == im.size


def test_exif_orientacio(oldal, tmp_path):
    p = tmp_path / "x.jpg"
    ex = Image.Exif()
    ex[0x0112] = 6                       # 90° CW-vel kell megjeleníteni
    oldal.rotate(90, expand=True).save(p, exif=ex.tobytes(), quality=95)
    ki, forg, _ = elofeld.normalizal(Image.open(p))
    assert forg == 0 and ki.size == oldal.size


STRESS = Path(os.environ.get("ESG_STRESS", "/private/tmp/claude-501/-Users-patrik/7045e67b-fc92-44cb-8a4c-e0e8a0982892/scratchpad/stress"))


@pytest.mark.skipif(not STRESS.is_dir(), reason="stresszkorpusz nincs meg")
@pytest.mark.parametrize("variant,forg,ferd", [("clean_200dpi", 0, 0.0), ("rot90", 90, 0.0), ("rot180", 180, 0.0),
                                                ("rot270", 270, 0.0), ("skew_p3", 0, 3.0), ("skew_m5", 0, -5.0)])
def test_stressz_minta(variant, forg, ferd):
    f = STRESS / variant / "o_T13_gaz_02.jpg"
    if not f.is_file():
        pytest.skip("nincs mintafájl")
    _, fo, fe = elofeld.normalizal(Image.open(f))
    assert fo == forg
    assert abs(fe - ferd) <= 1.0          # a szimulált szkennek saját ±0,8° ferdesége is benne van
