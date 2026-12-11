#!/usr/bin/env python3
"""Mozgó aura-háttér diánként: render/aura-N.mp4 (1920x1080, 30 fps, 12 mp, hézag nélkül ismétlődik).

    python aura.py            # minden dia
    python aura.py 3 8        # csak ezek

A fényfoltok helye, mérete és színe a dia.html-ből jön (az .aura elemek), ugyanazzal a closest-side
radiális színátmenettel, mint a CSS. A 0. képkocka pontosan a statikus dia, így a PPT állóképe és a
videó első kockája egyezik. A foltok zárt pályán sodródnak és lélegeznek; a szemcse és a felskálázás
az ffmpeg dolga.
"""
import os, re, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1920, 1080
SK = 3                      # számolás W/SK x H/SK felbontáson; a foltok lágyak, az ffmpeg skáláz fel
FPS, MP = 30, 12
N_KOCKA = FPS * MP

# a dia.html .a1/.a2/.a3 színátmenetei: (szín, [(pozíció, alfa), ...])
SZIN = {
    "a1": ((27, 127, 84), [(0, .85), (.30, .55), (.60, .22), (.82, .06), (1, 0)]),
    "a2": ((93, 180, 124), [(0, .45), (.35, .26), (.70, .08), (1, 0)]),
    "a3": ((15, 90, 58), [(0, .95), (.30, .60), (.60, .24), (.82, .06), (1, 0)]),
}
AURA_RE = re.compile(r'class="aura (a\d)" style="width:(-?\d+)px;height:(-?\d+)px;left:(-?\d+)px;top:(-?\d+)px"')


def diak():
    html = open(os.path.join(HERE, "dia.html"), encoding="utf-8").read()
    szakaszok = re.findall(r'<section class="dia.*?</section>', html, re.S)
    out = []
    for sz in szakaszok:
        foltok = [(k, *map(int, m)) for k, *m in AURA_RE.findall(sz)]
        if not foltok:
            sys.exit("egy diáról hiányzik az aura – a dia.html .aura elemei nem a várt formájúak")
        out.append(foltok)
    return out


def kocka(foltok, t, yy, xx):
    """Egy képkocka lineáris RGB-je (0–255, float), feketén, a CSS sorrendjében egymásra téve."""
    kep = np.zeros(yy.shape + (3,), np.float32)
    f = 2 * np.pi * t / MP
    for i, (k, w, h, l, tp) in enumerate(foltok):
        szin, megallok = SZIN[k]
        fi = 1.7 * i + 0.6
        # zárt pálya: egész számú periódus a 12 mp alatt → hézagmentes ismétlés; t=0-ban minden eltolás 0
        dx = 140 * np.sin(f + fi) - 140 * np.sin(fi)
        dy = 90 * np.sin(2 * f + fi * 1.3) - 90 * np.sin(fi * 1.3)
        sk = 1 + 0.10 * np.sin(f * (1 if i % 2 else 2) + fi) - 0.10 * np.sin(fi)
        cx, cy = l + w / 2 + dx, tp + h / 2 + dy
        rx, ry = w / 2 * sk, h / 2 * sk
        r = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
        a = np.interp(r, [p for p, _ in megallok], [v for _, v in megallok]).astype(np.float32)
        a *= 1 - 0.05 * (1 - np.cos(f * 3 + fi * 0))   # halk lélegzés; t=0-ban 1, vagyis a statikus alfa
        kep = kep * (1 - a[..., None]) + np.array(szin, np.float32) * a[..., None]
    return kep


def render(n, foltok):
    w, h = W // SK, H // SK
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    yy, xx = (ys + 0.5) * SK, (xs + 0.5) * SK
    out = os.path.join(HERE, "render", f"aura-{n}.mp4")
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{w}x{h}",
           "-r", str(FPS), "-i", "-",
           "-vf", f"scale={W}:{H}:flags=bicubic,format=gbrp16le,noise=alls=7:allf=t,format=yuv420p",
           "-c:v", "libx264", "-preset", "slow", "-crf", "22", "-tune", "grain", "-profile:v", "high",
           "-movflags", "+faststart", "-an", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(N_KOCKA):
        k = kocka(foltok, i / FPS, yy, xx)
        p.stdin.write((np.clip(k, 0, 255) * 257).astype("<u2").tobytes())
    p.stdin.close()
    if p.wait() != 0:
        sys.exit(f"ffmpeg hiba: dia {n}")
    print(f"aura-{n}.mp4  {os.path.getsize(out) / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "render"), exist_ok=True)
    mind = diak()
    kert = [int(a) for a in sys.argv[1:]] or range(1, len(mind) + 1)
    for n in kert:
        render(n, mind[n - 1])
