"""Kamara ESG – logófájlok. Futtatás: .venv/bin/python build_assets.py"""
import os
from fontTools import subset
import kit
from kit import C

OUT = os.path.join(kit.ROOT, "logo")
os.makedirs(OUT, exist_ok=True)


def w(name, svg):
    open(os.path.join(OUT, name), "w").write(svg + "\n")


W = "#FFFFFF"
w("kamaraesg_jel.svg", kit.mark_svg())
w("kamaraesg_jel_feher.svg", kit.mark_svg(W, C["zold_vil"]))
w("kamaraesg_jel_egyszin.svg", kit.mark_svg(C["tinta"], C["tinta"]))
w("kamaraesg_jel_egyszin_feher.svg", kit.mark_svg(W, W))
w("kamaraesg_szovedjegy.svg", kit.wordmark_svg())
w("kamaraesg_szovedjegy_feher.svg", kit.wordmark_svg(W))
w("kamaraesg_lockup.svg", kit.lockup_svg())
w("kamaraesg_lockup_feher.svg", kit.lockup_svg(W, C["zold_vil"]))
w("kamaraesg_lockup_egyszin.svg", kit.lockup_svg(C["tinta"], C["tinta"]))
w("kamaraesg_lockup_mkik.svg", kit.endorse_svg(sub=C["grafit"])[0])
w("kamaraesg_lockup_mkik_feher.svg", kit.endorse_svg(W, C["zold_vil"], "#C9D1CF")[0])
w("kamaraesg_appikon_1024.svg", kit.icon_svg(1024))
w("kamaraesg_appikon_vilagos_1024.svg", kit.icon_svg(1024, W, C["tinta"], C["zold"]))
w("kamaraesg_appikon_maszkolhato_1024.svg", kit.icon_svg(1024, radius=0))
w("favicon.svg", kit.favicon_svg())

# betűk: részhalmaz woff2-ben (latin + magyar), a változó tengely megmarad
UNI = ("U+0020-007E,U+00A0-00FF,U+0150,U+0151,U+0170,U+0171,U+2013,U+2014,U+2018-201E,U+2022,U+2026,"
       "U+202F,U+2082,U+2190-2193,U+2212,U+2264,U+2265,U+00D7")
for src, dst in (("Geist[wght].ttf", "Geist-latin-hu.woff2"), ("GeistMono[wght].ttf", "GeistMono-latin-hu.woff2")):
    subset.main([os.path.join(kit.FONTS, src), "--unicodes=" + UNI, "--flavor=woff2", "--layout-features=*",
                 "--output-file=" + os.path.join(kit.FONTS, dst)])
print("kész:", sorted(os.listdir(OUT)))
