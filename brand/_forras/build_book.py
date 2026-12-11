"""Kamara ESG – márkakézikönyv (HTML + PDF + oldalképek).
Futtatás: .venv/bin/python build_book.py [--pdf] [--shots]
"""
import base64, colorsys, os, subprocess, sys, tempfile
import geo, kit
from kit import C, contrast, rgb, cmyk, M, WM_W, LOCK_W, GAP

ROOT = kit.ROOT
NAME = "KamaraESG_Markakezikonyv"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
VER = "Márkakézikönyv 1.0"


def b64(p):
    return base64.b64encode(open(p, "rb").read()).decode()


def num(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


# ------------------------------------------------------------------ logó-rövidítések
def MK(w, rows=C["tinta"], cell=C["zold"], extra=""):
    return kit.mark_svg(rows, cell, f'style="width:{w};height:auto;display:block;{extra}"')


def LK(w, ink=C["tinta"], cell=C["zold"], extra=""):
    return kit.lockup_svg(ink, cell, f'style="width:{w};height:auto;display:block;{extra}"')


def WMK(w, ink=C["tinta"], extra=""):
    return kit.wordmark_svg(ink, f'style="width:{w};height:auto;display:block;{extra}"')


def EN(w, ink=C["tinta"], cell=C["zold"], sub=None, extra=""):
    return kit.endorse_svg(ink, cell, sub, f'style="width:{w};height:auto;display:block;{extra}"')[0]


def ICON(w, **kw):
    return kit.icon_svg(1024, attrs=f'style="width:{w};height:auto;display:block"', **kw)


# ------------------------------------------------------------------ CSS
CSS = """
@font-face{font-family:"Geist";src:url(data:font/woff2;base64,__GEIST__) format("woff2");font-weight:100 900}
@font-face{font-family:"Geist Mono";src:url(data:font/woff2;base64,__MONO__) format("woff2");font-weight:100 900}
@page{size:297mm 210mm;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
:root{--tinta:#12181A;--grafit:#4A5358;--ko:#667074;--vonal:#E1E5E4;--papir:#F4F6F5;--zold:#1B7F54;--mely:#0F5A3A;
--vil:#5DB47C;--tint:#E6F2EB;--bor:#8F5400;--bort:#FBF0DA}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font-family:"Geist",sans-serif;color:var(--tinta);font-size:10.3pt;line-height:1.5;background:#fff;
font-feature-settings:"tnum" 0;-webkit-font-smoothing:antialiased}
.page{width:297mm;height:210mm;position:relative;overflow:hidden;page-break-after:always;break-after:page;background:#fff;
padding:13mm 18mm 0}
.page.ink{background:var(--tinta);color:#fff}
.mono{font-family:"Geist Mono",monospace}
.hd{display:flex;justify-content:space-between;font-family:"Geist Mono",monospace;font-size:6.6pt;letter-spacing:.09em;
text-transform:uppercase;color:var(--ko);height:6mm}
.hd b{font-weight:500;color:var(--zold);margin-right:2.2mm}
.ink .hd{color:#9AA5A3}.ink .hd b{color:var(--vil)}
.ft{position:absolute;left:18mm;right:18mm;bottom:9mm;display:flex;justify-content:space-between;align-items:center;
font-family:"Geist Mono",monospace;font-size:6.2pt;letter-spacing:.09em;text-transform:uppercase;color:var(--ko)}
.ft .l{display:flex;align-items:center;gap:2.4mm}
.ink .ft{color:#9AA5A3}
h1{font-size:25pt;line-height:1.08;font-weight:600;letter-spacing:-.028em;margin-top:5mm}
.en{color:var(--ko);font-size:10pt;letter-spacing:-.005em;margin-top:1.6mm}
.ink .en{color:#9AA5A3}
h2{font-size:12.5pt;font-weight:600;letter-spacing:-.01em;line-height:1.25}
h3{font-family:"Geist Mono",monospace;font-size:6.6pt;font-weight:500;letter-spacing:.09em;text-transform:uppercase;color:var(--ko)}
p{max-width:104mm}
.lead{font-size:13.5pt;line-height:1.4;letter-spacing:-.012em;max-width:112mm}
.g{color:var(--ko)}.s{font-size:8.8pt;line-height:1.48}
.row{display:flex;gap:9mm}
.col{flex:1;min-width:0}
.body{position:absolute;left:18mm;right:18mm;top:46mm;bottom:20mm}
.panel{background:var(--papir);border-radius:2.5mm;display:flex;align-items:center;justify-content:center;position:relative}
.panel.w{background:#fff;border:.25mm solid var(--vonal)}
.panel.k{background:var(--tinta)}.panel.z{background:var(--zold)}
.cap{font-size:8.3pt;line-height:1.42;color:var(--grafit);margin-top:2mm}
.cap b{color:var(--tinta);font-weight:600}
.cap.mono{white-space:nowrap}
table{border-collapse:collapse;width:100%}
td,th{text-align:left;vertical-align:top;padding:2.9mm 3mm 2.9mm 0;border-top:.25mm solid var(--vonal);font-weight:400}
th{font-family:"Geist Mono",monospace;font-size:6.4pt;letter-spacing:.09em;text-transform:uppercase;color:var(--ko);border-top:0;
padding-bottom:1.6mm}
tr:last-child td{border-bottom:.25mm solid var(--vonal)}
td.c,.code{font-family:"Geist Mono",monospace;font-size:8pt;color:var(--ko);white-space:nowrap}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.rule{border-top:.25mm solid var(--vonal)}
.sq{display:inline-block;width:1.9mm;height:1.9mm;background:var(--zold);vertical-align:baseline;margin-right:1.6mm}
.x{display:inline-block;font-family:"Geist Mono",monospace;color:var(--bor);margin-right:1.6mm;font-weight:600}
.big{font-size:38pt;font-weight:600;letter-spacing:-.035em;line-height:1;font-variant-numeric:tabular-nums}
.chip{display:inline-flex;align-items:center;gap:1.2mm;border-radius:10mm;padding:.7mm 2.4mm;font-size:7.2pt;font-weight:500;
background:var(--papir);color:var(--grafit);white-space:nowrap}
.chip.z{background:var(--tint);color:var(--mely)}.chip.b{background:var(--bort);color:var(--bor)}
.btn{display:inline-flex;align-items:center;justify-content:center;border-radius:2mm;padding:2.2mm 4.6mm;font-size:8.4pt;font-weight:600;
background:var(--zold);color:#fff;white-space:nowrap}
.btn.s2{background:#fff;color:var(--tinta);box-shadow:inset 0 0 0 .25mm #C9D0CE}
.btn.t{background:var(--tinta)}
.tile{border:.25mm solid var(--vonal);border-radius:2.2mm;padding:3mm 3.4mm;background:#fff}
.tile .k{font-size:7.2pt;color:var(--grafit);font-weight:500}
.tile .v{font-size:15pt;font-weight:600;letter-spacing:-.03em;margin-top:3.6mm;font-variant-numeric:tabular-nums;line-height:1}
.tile .v small{font-size:7.4pt;font-weight:500;color:var(--ko);letter-spacing:0;margin-left:.8mm}
ul.t{list-style:none}
ul.t li{padding:3.1mm 0;border-top:.25mm solid var(--vonal);display:flex;gap:4mm}
ul.t li:last-child{border-bottom:.25mm solid var(--vonal)}
ul.t li b{flex:0 0 40mm;font-weight:600}
.dim{font-family:"Geist Mono",monospace;font-size:7px;fill:#1B7F54;letter-spacing:.04em}
.dimk{font-family:"Geist Mono",monospace;font-size:7px;fill:#667074;letter-spacing:.04em}
"""

PAGES = []


def page(chap, sec, sec_en, title, title_en, body, cls="", lead=""):
    PAGES.append(dict(chap=chap, sec=sec, sec_en=sec_en, title=title, title_en=title_en, body=body, cls=cls, lead=lead))


CHAP = {"00": "Tartalom", "01": "A márka", "02": "A logó", "03": "Szín", "04": "Tipográfia", "05": "Elemek", "06": "Alkalmazások", "07": "Fájlok"}
CHAP_EN = {"01": "The brand", "02": "The logo", "03": "Colour", "04": "Typography", "05": "Elements", "06": "Applications", "07": "Files"}


def render(i, n, p):
    if p["cls"] == "cover":
        return f'<section class="page" id="p{i}">{p["body"]}</section>'
    dark = "ink" in p["cls"]
    fm = MK("3mm", "#fff" if dark else C["tinta"], C["zold_vil"] if dark else C["zold"])
    lead = f'<p class="g s" style="position:absolute;right:18mm;top:24.5mm;width:84mm;max-width:84mm">{p["lead"]}</p>' if p["lead"] else ""
    return f'''<section class="page {p["cls"]}" id="p{i}">
<div class="hd"><span><b>{p["chap"]}</b>{p["sec"]}</span><span>{p["sec_en"]}</span></div>
<h1>{p["title"]}</h1><div class="en">{p["title_en"]}</div>{lead}
<div class="body">{p["body"]}</div>
<div class="ft"><span class="l">{fm}<span>Kamara ESG&nbsp;&nbsp;·&nbsp;&nbsp;{VER}</span></span><span>{p["chap"]} {CHAP[p["chap"]]}&nbsp;&nbsp;·&nbsp;&nbsp;{i:02d} / {n:02d}</span></div>
</section>'''


# =================================================================== 00 BORÍTÓ
cover = f'''
<div class="mono" style="position:absolute;left:18mm;top:14mm;font-size:6.6pt;letter-spacing:.09em;text-transform:uppercase;color:var(--ko)">{VER}&nbsp;&nbsp;·&nbsp;&nbsp;2026. december</div>
<div class="mono" style="position:absolute;right:18mm;top:14mm;font-size:6.6pt;letter-spacing:.09em;text-transform:uppercase;color:var(--ko)">kamaraesg.hu</div>
<div style="position:absolute;left:18mm;top:78mm">{LK("176mm")}</div>
<div style="position:absolute;left:18mm;bottom:17mm">
  <div style="font-size:19pt;font-weight:600;letter-spacing:-.025em;line-height:1.15">Minden számnak forrása van.</div>
  <div class="en" style="font-size:11pt">Every number has a source.</div>
</div>
<div style="position:absolute;right:18mm;bottom:18mm;text-align:right" class="mono">
  <div style="font-size:6.6pt;letter-spacing:.09em;text-transform:uppercase;color:var(--ko);line-height:1.7">ESG-jelentés KKV-knak<br>MKIK ESG-hackathon, 2026</div>
</div>
'''
page("00", "", "", "", "", cover, cls="cover")

# =================================================================== TARTALOM
toc_rows = [("01", "A márka", "The brand", "Név, ígéret, hangnem", 3), ("02", "A logó", "The logo", "Ötlet, elvetett koncepciók, szerkesztés, szóvédjegy, lockupok, védőzóna, színváltozatok, tiltások", 6),
            ("03", "Szín", "Colour", "A kamara színei, a finomított paletta, kontraszt", 14), ("04", "Tipográfia", "Typography", "Geist és Geist Mono, fokozatok, számírás", 17),
            ("05", "Elemek", "Elements", "Ikonok, adatvizualizáció, felületi elemek", 19), ("06", "Alkalmazások", "Applications", "App, ikon, kamaraesg.hu, dia, névjegy, avatar", 22),
            ("07", "Fájlok", "Files", "Mappák, újraépítés, nyitott kérdések", 28)]
toc = '<div class="row" style="gap:14mm"><div style="flex:0 0 78mm"><p class="lead">Egy jel, egy zöld, két betűcsalád.</p><p class="g" style="margin-top:4mm">A jel, a szóvédjegy és a könyv minden ábrája kódból szerkesztett vektor. A forrás a <span class="mono" style="font-size:8pt">_forras/</span> mappában van, a könyv egy paranccsal újraépíthető.</p><p class="g s" style="margin-top:4mm">One mark, one green, two typefaces. Every drawing in this book is a vector built in code.</p></div><div class="col"><table>'
for c_, hu, en, d, pg in toc_rows:
    toc += f'<tr><td class="c" style="width:12mm;color:var(--zold)">{c_}</td><td style="width:44mm"><b style="font-weight:600;font-size:11pt;letter-spacing:-.01em">{hu}</b><br><span class="g s">{en}</span></td><td class="g" style="padding-top:2.6mm">{d}</td><td class="c n" style="width:10mm;padding-right:0;padding-top:2.8mm">{pg:02d}</td></tr>'
toc += "</table></div></div>"
page("00", "Tartalom", "Contents", "Tartalom", "Contents", toc)

# =================================================================== 01 A MÁRKA
nev = f'''<div class="row" style="gap:14mm">
<div style="flex:0 0 96mm">
<p class="lead">Két szó. Az első megmondja, ki áll mögötte, a második azt, hogy mit csinál.</p>
<p style="margin-top:4mm">A Kamara ESG egy kis- vagy középvállalkozás számláiból és nyilvántartásaiból kiszámolja a VSME alapmodul adatpontjait, és elkészíti az MKIK-ESG-2026 beadandót. A név nem ígér többet ennél.</p>
<p class="g s" style="margin-top:4mm">Two words. The first says who stands behind it, the second says what it does. The name promises nothing more.</p>
<div style="margin-top:9mm"><h3>Leíró sor · Descriptor</h3>
<div style="font-size:15pt;font-weight:600;letter-spacing:-.02em;margin-top:2mm">ESG-jelentés KKV-knak</div><div class="en">ESG reporting for SMEs</div></div>
<div style="margin-top:7mm"><h3>Ígéret · Promise</h3>
<div style="font-size:15pt;font-weight:600;letter-spacing:-.02em;margin-top:2mm">Minden számnak forrása van.</div><div class="en">Every number has a source.</div></div>
</div>
<div class="col"><h3 style="margin-bottom:2mm">Írásmód · Spelling</h3>
<table>
<tr><td style="width:44mm"><span class="sq"></span><b style="font-weight:600">Kamara ESG</b></td><td class="g">Két szó, nem törő szóközzel. Az ESG mindig verzál.</td></tr>
<tr><td><span class="sq"></span><b style="font-weight:600">a Kamara ESG-vel</b></td><td class="g">Toldalék kötőjellel: ESG-ben, ESG-ből, ESG-t.</td></tr>
<tr><td><span class="sq"></span><b style="font-weight:600">kamaraesg.hu</b></td><td class="g">Egybeírva és kisbetűvel csak a címben.</td></tr>
<tr><td><span class="sq"></span><b style="font-weight:600">Kamara ESG</b> <span class="g">(angolul)</span></td><td class="g">Nem fordítjuk. Kiejtés: KAH-mah-rah ee-es-JEE.</td></tr>
<tr><td><span class="x">×</span>KamaraESG, Kamara-ESG</td><td class="g">Folyó szövegben nincs egybeírás és nincs kötőjel.</td></tr>
<tr><td><span class="x">×</span>KAMARA ESG, kamara esg</td><td class="g">Nincs csupa nagybetű, nincs csupa kisbetű.</td></tr>
<tr><td><span class="x">×</span>Kamara Esg, K-ESG, KESG</td><td class="g">Nincs rövidítés. Ha szűk a hely, a jel áll egyedül.</td></tr>
<tr><td><span class="x">×</span>a Kamara</td><td class="g">Az a Magyar Kereskedelmi és Iparkamara. A termék mindig Kamara ESG.</td></tr>
</table></div></div>'''
page("01", "A név", "The name", "Kamara ESG.", "The name is fixed. The job is to write it the same way every time.", nev)

facts = [("54", "mező", "az MKIK-ESG-2026 beadandóban, mind kitöltve vagy hiányzóként megjelölve"),
         ("B1–B11", "", "a VSME alapmodul adatpontjai számlából, HR-, flotta- és hulladéknyilvántartásból"),
         ("0 Ft", "", "dokumentumonként: OCR és determinisztikus számítás a saját gépen"),
         ("170", "teszt", "fut zölden a kódbázison"),
         ("30/30", "", "pont mindhárom mintacégen"),
         ("0", "feltöltés", "felhőbe: az adat a gépen marad, az opcionális nyelvi modell helyi vagy EU-s")]
allit = '<div class="row" style="gap:14mm"><div style="flex:0 0 150mm"><div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:0 8mm">'
for v, u, d in facts:
    allit += f'<div style="border-top:.25mm solid var(--vonal);padding:4mm 0 6.5mm"><div class="big">{v}<span style="font-size:10pt;font-weight:500;letter-spacing:0;color:var(--ko);margin-left:1.4mm">{u}</span></div><div class="g s" style="margin-top:2.6mm">{d}</div></div>'
allit += f'''</div></div><div class="col">
<h3 style="margin-bottom:2mm">Amit nem állítunk · What we do not claim</h3>
<table>
<tr><td><span class="x">×</span>Nem tanúsítás és nem könyvvizsgálat.</td></tr>
<tr><td><span class="x">×</span>Nem pótolja a tulajdonos válaszait: amit a dokumentumokból nem lehet kiszámolni, azt megkérdezi.</td></tr>
<tr><td><span class="x">×</span>Nem becsül csendben. A hiányzó mező hiányzóként kerül a beadandóba.</td></tr>
<tr><td><span class="x">×</span>Nem a kamara hivatalos terméke. A hackathonra készült pályamű.</td></tr>
</table>
<p class="g s" style="margin-top:5mm">We state numbers we can show. It is not an audit, it does not guess silently, and it is a hackathon entry, not an official chamber product.</p>
</div></div>'''
page("01", "Ígéret", "Promise", "Hat szám, amit meg tudunk mutatni.", "Six numbers we can show.", allit)

hang_rows = [("Indítóképernyő", "Húzza ide a cégmappát vagy a zip-fájlt.", "Üdvözöljük az ESG-utazás első lépésénél!"),
             ("Eredmény", "43 mező számolt, 9 hiányzik.", "Szuper, majdnem kész a jelentés!"),
             ("Hiány", "A vízfogyasztáshoz nincs számla. Adja meg az éves mennyiséget m³-ben.", "Hoppá, valami hiányzik."),
             ("Adatkezelés", "A fájlok a gépén maradnak. Nincs feltöltés.", "Bankszintű biztonság, élvonalbeli MI-technológia."),
             ("Forrás", "E03 Földgáz: 402,44 MWh, 12 számlából.", "Okos algoritmusaink mindent kiszámoltak."),
             ("Hiba", "A 7. oldal nem olvasható. Töltse fel újra, legalább 200 dpi-ben.", "Váratlan hiba történt.")]
hang = '''<div class="row" style="gap:14mm"><div style="flex:0 0 80mm">
<ul class="t" style="margin-top:0">
<li><b>Számot mondunk.</b><span class="g">Jelző helyett mennyiség és mértékegység.</span></li>
<li><b>Megnevezzük a forrást.</b><span class="g">Melyik számla, melyik sor, melyik tábla.</span></li>
<li><b>Kimondjuk a hiányt.</b><span class="g">Ami nincs meg, arról megmondjuk, hogyan pótolható.</span></li>
<li><b>Magázunk.</b><span class="g">Ügyvezetőnek és könyvelőnek írunk, röviden.</span></li>
<li><b>Nincs felkiáltójel.</b><span class="g">Nincs „szuper”, „hoppá”, „forradalmi”.</span></li>
</ul>
<p class="g s" style="margin-top:5mm">We give numbers, name the source, state what is missing, address the reader formally, and never use an exclamation mark.</p>
</div><div class="col"><table><tr><th style="width:27mm">Hely</th><th><span class="sq"></span>Így</th><th><span class="x">×</span>Így ne</th></tr>'''
for a, b, c_ in hang_rows:
    hang += f'<tr><td class="c">{a}</td><td style="width:66mm">{b}</td><td class="g">{c_}</td></tr>'
hang += "</table></div></div>"
page("01", "Hangnem", "Voice", "Ahogy egy jó könyvelő beszél.", "The way a good accountant talks.", hang)

# =================================================================== 02 A LOGÓ
otlet = f'''<div class="row" style="gap:14mm;height:100%">
<div class="panel" style="flex:0 0 118mm;height:100%">{MK("70mm")}</div>
<div class="col">
<p class="lead">A számla utolsó sora a végösszeg. A bizonyítás utolsó sora a ∎ jel. A Kamara ESG jele ez a sor.</p>
<ul class="t" style="margin-top:6mm">
<li><b>A sorok: a forrás</b><span class="g">Számlák és nyilvántartások sorai. Három sor, ahogy három betű: E, S, G.</span></li>
<li><b>A rés: a számítás</b><span class="g">Egy egységnyi hézag a sor és az érték között. Itt történik a determinisztikus lépés, és itt követhető vissza.</span></li>
<li><b>A négyzet: az érték</b><span class="g">A táblázat jobb alsó cellája, ahol a kész szám áll. A jel egyetlen színes eleme.</span></li>
<li><b>A rács: 8 × 8</b><span class="g">Minden méret egész egység. 16 képponton minden él képpontra esik.</span></li>
</ul>
<p class="g s" style="margin-top:5mm">The last line of an invoice is the total. The last line of a proof is the ∎ sign. The mark is that line: rows are the source, the gap is the calculation, the square is the value.</p>
</div></div>'''.replace("∎", '<span style="display:inline-block;width:.62em;height:.62em;background:var(--tinta);vertical-align:-.02em"></span>')
page("02", "Az ötlet", "The idea", "Zárósor.", "The closing line.", otlet)


def mini(inner, vb="0 0 80 80"):
    return f'<svg viewBox="{vb}" style="width:12mm;height:12mm;display:block" fill="{C["tinta"]}">{inner}</svg>'


rej = [("K-01", MK("12mm"), "Zárósor", "Három sor, az utolsó végén az érték.", "Számlát és bizonyítást egyszerre jelent, a rácsa 16 képponton is pontos, és egy zöld négyzet elég hozzá.", "Választott"),
       ("K-02", mini('<path d="M12 68C12 34 34 12 68 12C68 46 46 68 12 68Z"/><path d="M12 68L46 34" stroke="#fff" stroke-width="5"/>'), "Levél", "A jelenlegi app-ikon.", "Az ESG-termékek közhelye. A számításról és a forrásról semmit nem mond.", "Elvetve"),
       ("K-03", mini('<path d="M16 6h48v68H16z" fill="none" stroke="#12181A" stroke-width="8"/><path d="M28 42l9 10 17-22" fill="none" stroke="#12181A" stroke-width="8"/>'), "Pipa a lapon", "Kész dokumentum.", "Általános „elkészült” ikon, teendő- és számlázóappok tucatjai használják. Nem védhető.", "Elvetve"),
       ("K-04", mini('<path d="M36 8h8v56h-8zM20 64h40v8H20zM8 16h64v8H8z"/><path d="M4 44h24a12 12 0 0 1-24 0zM52 44h24a12 12 0 0 1-24 0z"/>'), "Mérleg", "Egyensúly, elszámolás.", "Jogi és igazságügyi jelkép. 16 képponton a serpenyők összefolynak.", "Elvetve"),
       ("K-05", mini('<path d="M0 0h80v20H0zM0 30h80v20H0zM0 60h80v20H0z"/>'), "Három teljes sor", "A sorok önmagukban.", "Menüikonnak olvasható. Hiányzik belőle az, amiért a termék létezik: az eredmény.", "Elvetve"),
       ("K-06", mini('<path d="M40 4a36 36 0 0 1 31.2 54l-13.9-8A20 20 0 0 0 40 20z"/><path d="M68.9 62A36 36 0 0 1 11.1 62l13.9-8a20 20 0 0 0 30 0z" opacity=".55"/><path d="M8.8 58A36 36 0 0 1 36 4.2v16.1A20 20 0 0 0 22.7 50z" opacity=".3"/>'), "Háromszeletű gyűrű", "E, S és G körben.", "Kördiagram: arányt állít, amit senki nem mért. A három szelet egyenlősége hamis ígéret.", "Elvetve"),
       ("K-07", mini('<path d="M0 0h20v80H0zM30 30h20v20H30zM50 10h30v20H50zM50 50h30v20H50z"/>'), "K sorokból", "Monogram a rácson.", "A K a kamaráé, nem a terméké. Betűjelként összetéveszthető az anyaszervezettel.", "Elvetve")]
elv = '<table><tr><th style="width:15mm">Kód</th><th style="width:25mm">Rajz</th><th style="width:44mm">Irány</th><th>Döntés oka</th><th class="n" style="width:24mm;padding-right:0">Állapot</th></tr>'
for code, svg, name, idea, why, st in rej:
    chip = '<span class="chip z">Választott</span>' if st == "Választott" else '<span class="chip">Elvetve</span>'
    op = "" if st == "Választott" else "opacity:.78"
    elv += f'<tr><td class="c" style="padding:5.4mm 0 0">{code}</td><td style="{op};padding:2.4mm 0">{svg}</td><td style="padding:2.4mm 3mm 0 0"><b style="font-weight:600">{name}</b><br><span class="g s">{idea}</span></td><td class="g" style="padding:4.6mm 6mm 0 0">{why}</td><td class="n" style="padding:4.4mm 0 0">{chip}</td></tr>'
elv += "</table>"
page("02", "Elvetett koncepciók", "Rejected concepts", "Hét irány, egy döntés.", "Seven directions, one decision.", elv,
     lead="Szempontok: van-e mögötte a termékre igaz gondolat; egyedi-e az ESG- és számlázóappok között; olvasható-e 16 képponton; működik-e egy színben.")


# ---- szerkesztőrajz
def construction():
    u, ox, oy = 36, 54, 30
    s = f'<svg viewBox="0 0 400 372" style="width:132mm;height:auto;display:block">'
    for i in range(9):
        s += f'<path d="M{ox + i * u} {oy}v{8 * u}M{ox} {oy + i * u}h{8 * u}" stroke="#D5DBD9" stroke-width=".6" fill="none"/>'
    def r(x, y, w, h, f):
        return f'<rect x="{ox + x * u}" y="{oy + y * u}" width="{w * u}" height="{h * u}" fill="{f}"/>'
    s += r(0, 0, 8, 2, C["tinta"]) + r(0, 3, 8, 2, C["tinta"]) + r(0, 6, 5, 2, C["tinta"]) + r(6, 6, 2, 2, C["zold"])
    G = C["zold"]
    def hd(x0, x1, y, lab):   # vízszintes méret
        X0, X1, Y = ox + x0 * u, ox + x1 * u, oy + y * u
        return (f'<path d="M{X0} {Y}H{X1}M{X0} {Y - 4}v8M{X1} {Y - 4}v8" stroke="{G}" stroke-width=".8" fill="none"/>'
                f'<text x="{(X0 + X1) / 2}" y="{Y + 13}" text-anchor="middle" class="dim">{lab}</text>')
    def vd(y0, y1, x, lab, left=False):
        Y0, Y1, X = oy + y0 * u, oy + y1 * u, ox + x * u
        tx = X - 7 if left else X + 7
        return (f'<path d="M{X} {Y0}V{Y1}M{X - 4} {Y0}h8M{X - 4} {Y1}h8" stroke="{G}" stroke-width=".8" fill="none"/>'
                f'<text x="{tx}" y="{(Y0 + Y1) / 2 + 2.5}" text-anchor="{"end" if left else "start"}" class="dim">{lab}</text>')
    s += hd(0, 5, 8.35, "5u") + hd(5, 6, 8.35, "1u") + hd(6, 8, 8.35, "2u")
    s += vd(0, 2, 8.4, "2u") + vd(2, 3, 8.4, "1u") + vd(3, 5, 8.4, "2u") + vd(5, 6, 8.4, "1u") + vd(6, 8, 8.4, "2u")
    s += vd(0, 8, -0.45, "8u", True)
    X0, X1, Y = ox, ox + 8 * u, oy - 12
    s += f'<path d="M{X0} {Y}H{X1}M{X0} {Y - 4}v8M{X1} {Y - 4}v8" stroke="{G}" stroke-width=".8" fill="none"/><text x="{(X0 + X1) / 2}" y="{Y - 6}" text-anchor="middle" class="dim">8u</text>'
    return s + "</svg>"


spec = [("Befoglaló", "8 × 8 u"), ("Teljes sor (2 db)", "8 × 2 u"), ("Sorköz", "1 u"), ("Záró sáv", "5 × 2 u"), ("Rés", "1 u"),
        ("Négyzet", "2 × 2 u"), ("Sarkok", "0 rádiusz"), ("Tinta felület", "42 u²"), ("Zöld felület", "4 u² · 8,7 %"), ("Kitöltés", "46 / 64 · 71,9 %")]
szerk = f'<div class="row" style="gap:16mm"><div style="flex:0 0 136mm">{construction()}</div><div class="col"><table><tr><th>Elem</th><th class="n" style="padding-right:0">Méret</th></tr>'
for a, b in spec:
    szerk += f'<tr><td style="padding-top:2.2mm;padding-bottom:2.2mm">{a}</td><td class="n mono" style="font-size:8pt;padding:2.6mm 0 0">{b}</td></tr>'
szerk += '''</table><p class="g s" style="margin-top:5mm">A kontúrt a <span class="mono">geo.py</span> <span class="mono">mark_parts()</span> függvénye adja: három sor uniója és a négyzet. Kézzel húzott pont nincs benne.</p>
<p class="g s" style="margin-top:2mm">Every dimension is a whole unit; the green is 8.7 % of the inked area.</p></div></div>'''
page("02", "Szerkesztés", "Construction", "Nyolcszor nyolc egység.", "Eight by eight units.", szerk)


# ---- szóvédjegy
def wm_construct():
    W = WM_W
    pad_l, pad_r, top, bot = 60, 1150, 130, 110
    vbw, vbh = W + pad_l + pad_r, 700 + top + bot
    s = f'<svg viewBox="{-pad_l} {-top} {vbw:.0f} {vbh}" style="width:261mm;height:auto;display:block">'
    for y, lab in ((0, "verzál · 7u"), (200, "x-magasság · 5u"), (700, "alapvonal · 0")):
        s += f'<path d="M{-pad_l} {y}H{W + pad_r}" stroke="#C9D0CE" stroke-width="3"/><text x="{W + pad_r}" y="{y - 22}" text-anchor="end" style="font-family:Geist Mono;font-size:74px;fill:#667074;letter-spacing:3px">{lab}</text>'
    s += f'<path fill="{C["tinta"]}" d="{geo.to_svg_d(kit.WM, 0, 700)}"/>'
    g = C["vil"] if "vil" in C else C["zold_vil"]
    pos = {}
    for ch, x, adv in kit.WM_POS:
        pos.setdefault(ch, []).append(x)
    circ = []
    xa = pos["a"][0]
    circ += [(xa + 250, 250, 250), (xa + 250, 250, 150)]
    xs = pos["S"][0]
    circ += [(xs + 210, 510, 190), (xs + 210, 510, 90), (xs + 210, 210, 210), (xs + 210, 210, 110)]
    xg = pos["G"][0]
    circ += [(xg + 350, 350, 355), (xg + 350, 350, 255)]
    xm = pos["m"][0]
    circ += [(xm + 200, 300, 200), (xm + 200, 300, 100), (xm + 500, 300, 200), (xm + 500, 300, 100)]
    for cx, cy, r in circ:
        s += f'<circle cx="{cx}" cy="{700 - cy}" r="{r}" fill="none" stroke="{C["zold"]}" stroke-width="6" stroke-dasharray="22 16"/>'
    # szárvastagság jelölése a K-n
    s += f'<path d="M0 760H100M0 740v40M100 740v40" stroke="{C["zold"]}" stroke-width="6" fill="none"/><text x="130" y="785" style="font-family:Geist Mono;font-size:74px;fill:{C["zold"]};letter-spacing:3px">szár · 1u</text>'
    return s + "</svg>"


def wm_spacing():
    W = WM_W
    s = f'<svg viewBox="-60 -40 {W + 1210:.0f} 960" style="width:261mm;height:auto;display:block">'
    s += f'<path fill="#C9D0CE" d="{geo.to_svg_d(kit.WM, 0, 700)}"/>'
    prev = None
    for (ch, x, adv), (_, gap) in zip(kit.WM_POS, geo.SPACING):
        if prev is not None:
            s += f'<rect x="{prev:.1f}" y="-30" width="{gap}" height="760" fill="{C["zold"]}" opacity="{.9 if gap < 200 else .35}"/>'
            lab = ("3u" if gap >= 200 else ("0," + str(gap)))
            s += f'<text x="{prev + gap / 2:.1f}" y="850" text-anchor="middle" style="font-family:Geist Mono;font-size:70px;fill:{C["zold"]}">{lab}</text>'
        prev = x + adv
    s += f'<text x="{W + 1150}" y="850" text-anchor="end" style="font-family:Geist Mono;font-size:74px;fill:#667074;letter-spacing:3px">betűköz · u</text>'
    return s + "</svg>"


szo = f'''{wm_construct()}<div style="margin-top:7mm">{wm_spacing()}</div>
<div class="row" style="gap:9mm;margin-top:7mm">
<div class="col"><h2>Egy rács</h2><p class="g s" style="margin-top:1.5mm">Szár 1u, x-magasság 5u, verzál 7u. A lockupban a jel magassága a verzálé, így a jel egysége 0,875u.</p></div>
<div class="col"><h2>Körökből</h2><p class="g s" style="margin-top:1.5mm">Az a tála 2,5u sugarú kör. Az m két 2u sugarú ív. A G 3,55u sugarú gyűrű. Az S két érintő gyűrű: 1,9u és 2,1u.</p></div>
<div class="col"><h2>Vízszintes végződés</h2><p class="g s" style="margin-top:1.5mm">Az S, a G és az r ívét vízszintes vágás zárja, ahogy a jel sorait. Ferde vágás csak a K karjain van.</p></div>
<div class="col"><h2>Kézi betűköz</h2><p class="g s" style="margin-top:1.5mm">Nyolc köz, mind kézzel állítva: egyenes szár mellett 0,78u, ív mellett 0,58–0,62u, a K és az r nyitott oldalán 0,22–0,28u. A szóköz 3u.</p></div>
</div>'''
page("02", "Szóvédjegy", "Wordmark", "Rajzolt betűk, nem gépelt név.", "Drawn letters, not a typed name.", szo,
     lead="A kilenc betűt téglalapokból, körökből és sokszögekből szerkesztettük. A végső kontúr logikai műveletek eredménye; a zöld körök a szerkesztő alakzatok.")

# ---- lockupok
_, EH, ESIZE = kit.endorse_svg()
lock = f'''<div style="display:grid;grid-template-columns:1.62fr 1fr;gap:6mm 7mm">
<div><div class="panel w" style="height:50mm">{LK("118mm")}</div><div class="cap"><b>Vízszintes lockup</b> · alapváltozat. A jel magassága a verzálmagasság, a jel és a szó távolsága 3 jel-egység. Arány {num(LOCK_W / 700, 2)} : 1.</div></div>
<div><div class="panel w" style="height:50mm">{MK("24mm")}</div><div class="cap"><b>Jel önállóan</b> · app-ikon, favicon, avatar, és minden hely, ami keskenyebb 96 képpontnál.</div></div>
<div><div class="panel w" style="height:58mm">{EN("118mm", sub=C["grafit"])}</div><div class="cap"><b>Hackathon-lockup</b> · alatta az „MKIK ESG Hackathon 2026” sor, Geist Medium betűből kontúrrá alakítva, a K szárához igazítva. Verzálmagassága 1,5u, távolsága 3 jel-egység. A kamara emblémáját nem rajzoljuk újra, és támogatást nem állítunk.</div></div>
<div><div class="panel w" style="height:58mm">{WMK("62mm")}</div><div class="cap"><b>Szóvédjegy önállóan</b> · csak ott, ahol a jel ugyanabban a látómezőben már szerepel (például app-ikon mellett).</div></div>
</div>'''
page("02", "Lockupok", "Lockups", "Négy változat, egy arány.", "Four versions, one proportion.", lock)

# ---- védőzóna + minimum
def clearspace():
    cs = 2 * M
    W, H = LOCK_W + 2 * cs, 700 + 2 * cs
    s = f'<svg viewBox="-40 -40 {W + 80:.0f} {H + 80:.0f}" style="width:150mm;height:auto;display:block">'
    s += f'<rect x="0" y="0" width="{W:.0f}" height="{H:.0f}" fill="{C["zold_tint"]}"/><rect x="{cs}" y="{cs}" width="{LOCK_W:.0f}" height="700" fill="#fff"/>'
    s += kit.lockup_inner(C["tinta"], C["zold"], cs, cs)
    for (x, y) in ((0, 0), (W - cs, 0), (0, H - cs), (W - cs, H - cs)):
        s += f'<rect x="{x:.0f}" y="{y:.0f}" width="{cs}" height="{cs}" fill="none" stroke="{C["zold"]}" stroke-width="6"/>'
    s += f'<text x="{cs / 2}" y="{cs / 2 + 22}" text-anchor="middle" style="font-family:Geist Mono;font-size:66px;fill:{C["zold"]}">x</text>'
    return s + "</svg>"


e_min_mm = 1.76 * LOCK_W / (ESIZE * 0.71) * 0.71  # 5 pt-os betűméret (1,76 mm) a kamarai sorban
mins = [("Jel", "16 px", "4 mm", "1 egység = 2 px"), ("Vízszintes lockup", "96 px", "25 mm", "verzál ≥ 10 px"),
        ("Hackathon-lockup", "200 px", f"{e_min_mm:.0f} mm", "az alsó sor ≥ 5 pt"), ("Szóvédjegy", "80 px", "21 mm", "verzál ≥ 10 px")]
def clearspace_mark():
    s = '<svg viewBox="-20 -20 1240 1240" style="width:40mm;height:auto;display:block">'
    s += f'<rect width="1200" height="1200" fill="{C["zold_tint"]}"/><rect x="200" y="200" width="800" height="800" fill="#fff"/>'
    s += f'<path fill="{C["tinta"]}" d="{geo.to_svg_d(kit.ROWS, 200, 1000)}"/><path fill="{C["zold"]}" d="{geo.to_svg_d(kit.CELL, 200, 1000)}"/>'
    for (x, y) in ((0, 0), (1000, 0), (0, 1000), (1000, 1000)):
        s += f'<rect x="{x}" y="{y}" width="200" height="200" fill="none" stroke="{C["zold"]}" stroke-width="7"/>'
    s += f'<text x="100" y="126" text-anchor="middle" style="font-family:Geist Mono;font-size:76px;fill:{C["zold"]}">x</text>'
    return s + "</svg>"


ved = f'''{clearspace().replace("width:150mm", "width:261mm")}
<div class="cap" style="margin-top:3mm;font-size:9pt"><b>Védőzóna: x = a négyzet oldala</b> (2 jel-egység, a lockup magasságának negyede). Ezen belül nincs szöveg, kép, vonal és lapszél. &nbsp;<span class="g">Clear space equals the side of the square.</span></div>
<div class="row" style="gap:9mm;margin-top:10mm;align-items:flex-start">
<div style="flex:0 0 40mm">{clearspace_mark()}<div class="cap"><b>A jel önállóan</b> · ugyanaz az x</div></div>
<div style="flex:0 0 92mm"><h3>Legkisebb méretek, valós nagyságban · Actual size</h3>
<div style="display:flex;gap:9mm;margin-top:8mm;align-items:flex-end">
<div>{MK("16px")}<div class="cap mono" style="font-size:6.4pt">16 px</div></div>
<div>{MK("4mm")}<div class="cap mono" style="font-size:6.4pt">4 mm</div></div>
<div>{LK("96px")}<div class="cap mono" style="font-size:6.4pt">96 px</div></div>
<div>{LK("25mm")}<div class="cap mono" style="font-size:6.4pt">25 mm</div></div></div>
<div style="margin-top:8mm">{EN(f"{e_min_mm:.0f}mm", sub=C["grafit"])}<div class="cap mono" style="font-size:6.4pt">{e_min_mm:.0f} mm</div></div>
<p class="g s" style="margin-top:6mm">Ez alatt a lockup helyett a jel áll, a jel helyett semmi.</p></div>
<div class="col"><table><tr><th>Változat</th><th class="n">Képernyő</th><th class="n">Nyomtatás</th><th style="padding-left:4mm">Korlát</th></tr>'''
for a_, b_, c_, d in mins:
    ved += f'<tr><td style="white-space:nowrap">{a_}</td><td class="n mono" style="font-size:8pt">{b_}</td><td class="n mono" style="font-size:8pt">{c_}</td><td class="g s" style="padding-left:4mm;padding-top:3.2mm;white-space:nowrap">{d}</td></tr>'
ved += '''</table><p class="g s" style="margin-top:4mm">A legkisebb méret mindig szélesség. Minimum sizes are widths.</p></div></div>'''
page("02", "Védőzóna és legkisebb méret", "Clear space and minimum size", "Egy négyzetnyi levegő.", "One square of air.", ved)

# ---- színváltozatok
W_ = "#FFFFFF"
valt = [("w", LK("68mm"), "Pozitív", f"tinta és kamarazöld fehéren · {num(contrast(C['tinta'], W_))} : 1"),
        ("", LK("68mm"), "Papíron", f"ugyanaz a Papír alapon · {num(contrast(C['tinta'], C['papir']))} : 1"),
        ("k", LK("68mm", W_, C["zold_vil"]), "Negatív", f"fehér sorok, világos zöld négyzet tintán · {num(contrast(W_, C['tinta']))} : 1"),
        ("z", LK("68mm", W_, W_), "Zöldön", f"egy színben fehér; a négyzet nem kap külön színt · {num(contrast(W_, C['zold']))} : 1"),
        ("w", LK("68mm", C["tinta"], C["tinta"]), "Egyszínű tinta", "bélyegző, fax, egyszínű nyomat, gravír"),
        ("k", LK("68mm", W_, W_), "Egyszínű fehér", "sötét fotón vagy színes alapon, ha a zöld nem tartható")]
szv = '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:6mm 7mm">'
for cls, svg, n_, d in valt:
    szv += f'<div><div class="panel {cls}" style="height:52mm">{svg}</div><div class="cap"><b>{n_}</b> · {d}</div></div>'
szv += "</div>"
page("02", "Színváltozatok", "Colour versions", "A négyzet zöld, vagy semmi.", "The square is green, or nothing.", szv,
     lead="Hat engedélyezett változat. A négyzet színe csak kamarazöld, világos zöld vagy a sorok színe lehet.")

# ---- így igen / így ne
typed = '<div style="display:flex;align-items:center;gap:2mm">' + MK("6mm") + '<span style="font-family:Georgia,serif;font-size:14pt;font-weight:700">Kamara ESG</span></div>'
moved = (f'<svg viewBox="0 0 800 800" style="width:17mm;display:block"><path fill="{C["tinta"]}" d="M300 0h500v200H300zM0 300h800v200H0zM0 600h800v200H0z"/>'
         f'<path fill="{C["zold"]}" d="M0 0h200v200H0z"/></svg>')
dos = [("ok", "w", LK("50mm"), "Fehéren vagy Papíron, védőzónával."),
       ("ok", "k", LK("50mm", W_, C["zold_vil"]), "Tintán a negatív változat."),
       ("no", "w", LK("50mm", extra="transform:scaleX(.72)"), "Nem nyújtjuk és nem nyomjuk össze."),
       ("no", "w", LK("50mm", C["tinta"], "#C2410C"), "A négyzet nem kap más színt."),
       ("no", "w", moved, "A négyzet helye a jobb alsó sarok."),
       ("no", "w", LK("50mm", extra="transform:rotate(-8deg)"), "Nem forgatjuk el."),
       ("no", "w", LK("50mm", C["zold_vil"], C["zold_vil"]), f"Világos zöld fehéren: {num(contrast(C['zold_vil'], W_))} : 1, olvashatatlan."),
       ("no", "w", typed, "A nevet nem gépeljük be más betűből.")]
dd = '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:6mm 6mm">'
for kind, cls, svg, d in dos:
    mark_ = '<span class="sq"></span><b>Így</b>' if kind == "ok" else '<span class="x">×</span><b>Így ne</b>'
    dd += f'<div><div class="panel {cls}" style="height:51mm;overflow:hidden">{svg}</div><div class="cap">{mark_} · {d}</div></div>'
dd += "</div>"
page("02", "Így igen, így ne", "Do and don’t", "Két helyes, hat tiltott.", "Two right, six forbidden.", dd)

# =================================================================== 03 SZÍN
def hue(h):
    r, g, b = [v / 255 for v in rgb(h)]
    hh, s, v = colorsys.rgb_to_hsv(r, g, b)
    return round(hh * 360), round(s * 100), round(v * 100)


maps = [("#5DB47C", "zold_vil", "Megtartva, de csak sötét felületen. Fehéren szövegnek nem használható."),
        ("#367F5C", "zold", "Telítettebb és egy árnyalattal sötétebb: fehér szöveg alatt és fehér alapon is megfelel az AA szintnek."),
        ("#232C31", "tinta", "Ugyanaz a kékeszöld tónus, mélyebben. Ez a szöveg és a jel színe."),
        ("#566369", "grafit", "Másodlagos szöveg. A tónus marad, a kontraszt nő.")]
dns = '<table><tr><th style="width:62mm">A mkik.hu-n mért szín</th><th style="width:12mm"></th><th style="width:62mm">Finomított szín</th><th>Mi változott</th></tr>'
for src, key, why in maps:
    h1_, h2_ = hue(src), hue(C[key])
    dns += f'''<tr><td><div style="display:flex;gap:4mm;align-items:center"><div style="width:22mm;height:17mm;background:{src};border-radius:1.5mm"></div><div><b class="mono" style="font-size:8.6pt;font-weight:500">{src}</b><br><span class="g s">H {h1_[0]}° S {h1_[1]} B {h1_[2]}<br>fehéren {num(contrast(src, W_), 2)} : 1</span></div></div></td>
<td class="mono g" style="padding-top:8mm">→</td>
<td><div style="display:flex;gap:4mm;align-items:center"><div style="width:22mm;height:17mm;background:{C[key]};border-radius:1.5mm"></div><div><b style="font-weight:600">{kit.NAMES[key][0]}</b> <span class="mono" style="font-size:8.6pt">{C[key]}</span><br><span class="g s">H {h2_[0]}° S {h2_[1]} B {h2_[2]}<br>fehéren {num(contrast(C[key], W_), 2)} : 1</span></div></div></td>
<td class="g" style="padding-top:6mm">{why}</td></tr>'''
dns += '</table><p class="g s" style="margin-top:6mm;max-width:150mm">Forrás: a mkik.hu <span class="mono">app.css</span> fájlja, 2026. december 11. A kamara emblémájának színeit nem mértük és nem használjuk. A webes zöld fő árnyalata fehéren 2,5 : 1 kontrasztot ad, ezért lett a mi fő zöldünk a sötétebb változatból.<br>Source: the chamber’s live stylesheet. Its main green fails on white, so ours starts from the darker one.</p>'
page("03", "A kamara színei", "The chamber’s colours", "Ugyanaz a zöld, pontosabban.", "The same green, more precisely.", dns)

# ---- paletta
def sw(key, h="30mm", flex="1"):
    hexv = C[key]
    light = kit.lum(hexv) > 0.4
    fg = C["tinta"] if light else "#fff"
    bd = f"box-shadow:inset 0 0 0 .25mm {C['vonal']};" if hexv.upper() == "#FFFFFF" else ""
    r, g, b = rgb(hexv)
    c, m, y, k = cmyk(hexv)
    return f'''<div style="flex:{flex};min-width:0"><div style="height:{h};background:{hexv};border-radius:2mm;{bd}padding:3mm;color:{fg};display:flex;flex-direction:column;justify-content:flex-end">
<b style="font-weight:600;font-size:9.6pt;letter-spacing:-.01em">{kit.NAMES[key][0]}</b><span style="font-size:7.4pt;opacity:.75">{kit.NAMES[key][1]}</span></div>
<div class="mono" style="font-size:6.9pt;line-height:1.6;color:var(--grafit);margin-top:2mm">{hexv}<br>RGB {r} {g} {b}<br>CMYK {c} {m} {y} {k}</div></div>'''


pal = f'''<div class="row" style="gap:5mm">{sw("zold", "46mm", "2")}{sw("tinta", "46mm", "2")}{sw("feher", "46mm", "2")}{sw("papir", "46mm", "1")}{sw("vonal", "46mm", "1")}</div>
<div class="row" style="gap:5mm;margin-top:7mm">{sw("zold_mely", "22mm")}{sw("zold_vil", "22mm")}{sw("zold_tint", "22mm")}{sw("grafit", "22mm")}{sw("ko", "22mm")}{sw("borostyan", "22mm")}{sw("borostyan_tint", "22mm")}</div>
<div class="row" style="gap:12mm;margin-top:8mm;align-items:flex-start">
<div style="flex:0 0 120mm"><h3>Arány egy felületen · Proportion</h3>
<div style="display:flex;height:6mm;margin-top:2.5mm;border-radius:1mm;overflow:hidden;border:.25mm solid #C9D0CE"><div style="flex:80;background:#fff"></div><div style="flex:15;background:{C["tinta"]}"></div><div style="flex:5;background:{C["zold"]}"></div></div>
<div class="mono g" style="font-size:6.6pt;display:flex;margin-top:1.5mm"><span style="flex:80">80 % fehér és Papír</span><span style="flex:15">15 % tinta</span><span style="flex:5">5 %</span></div></div>
<p class="g s col" style="max-width:none">A zöld jelölés, nem felület: a négyzet, az elsődleges gomb és a „számolt” állapot színe. A borostyán egyetlen dolgot jelent: hiányzó adat. Más szín nincs. A CMYK-értékek számítottak, nyomdai próba nélkül.<br>Green marks things; it does not fill surfaces. Amber means one thing only: missing data.</p></div>'''
page("03", "Paletta", "Palette", "Egy zöld, egy tinta, sok fehér.", "One green, one ink, a lot of white.", pal)

# ---- kontraszt
fgs = ["tinta", "grafit", "ko", "zold", "zold_mely", "borostyan", "feher", "zold_vil"]
bgs = ["feher", "papir", "zold_tint", "borostyan_tint", "zold", "tinta"]
kt = '<table><tr><th style="width:44mm">Szöveg ↓ &nbsp; Alap →</th>' + "".join(f'<th class="n" style="padding-right:5mm">{kit.NAMES[b][0]}<br><span style="letter-spacing:0;text-transform:none">{C[b]}</span></th>' for b in bgs) + "</tr>"
for f in fgs:
    kt += f'<tr><td><span style="display:inline-block;width:3mm;height:3mm;background:{C[f]};border-radius:.6mm;vertical-align:-.4mm;margin-right:2mm;box-shadow:inset 0 0 0 .2mm {C["vonal"]}"></span><b style="font-weight:600">{kit.NAMES[f][0]}</b> <span class="mono g" style="font-size:7pt">{C[f]}</span></td>'
    for b in bgs:
        cr = contrast(C[f], C[b])
        if cr >= 7:
            lab, st = "AAA", f"color:{C['zold_mely']}"
        elif cr >= 4.5:
            lab, st = "AA", f"color:{C['zold']}"
        elif cr >= 3:
            lab, st = "AA nagy", f"color:{C['borostyan']}"
        else:
            lab, st = "—", f"color:#A9B1AF"
        val = f'<span style="{"color:#A9B1AF" if cr < 3 else ""}">{num(cr, 2)}</span>'
        kt += f'<td class="n mono" style="font-size:8pt;padding-right:5mm">{val}<br><span style="font-size:6.2pt;letter-spacing:.06em;{st}">{lab}</span></td>'
    kt += "</tr>"
kt += '</table><p class="g s" style="margin-top:5mm;max-width:170mm">WCAG 2.1 szerinti kontrasztarányok, a hexa értékekből számítva. AAA ≥ 7 · AA ≥ 4,5 (folyószöveg) · AA nagy ≥ 3 (18 pt felett, ikon, a jel négyzete). A „—” jelű párosítás szövegre tilos.<br>Contrast ratios computed from the hex values. Pairs marked “—” are not allowed for text.</p>'
page("03", "Kontraszt", "Contrast", "Számított arányok, nem szemmérték.", "Computed ratios, not eyeballed.", kt)

# =================================================================== 04 TIPOGRÁFIA
tipo = f'''<div class="row" style="gap:12mm">
<div class="col"><div style="border-top:.25mm solid var(--tinta);padding-top:3mm"><h3>Szöveg és cím · Text and display</h3>
<div style="font-size:66pt;font-weight:600;letter-spacing:-.045em;line-height:1;margin-top:5mm">Geist</div>
<div style="font-size:15pt;letter-spacing:-.015em;margin-top:5mm;line-height:1.3">Árvíztűrő tükörfúrógép<br><span style="font-weight:600">ÁRVÍZTŰRŐ TÜKÖRFÚRÓGÉP</span></div>
<div class="g" style="margin-top:4mm;font-size:10pt">Light 300 · <span style="font-weight:400">Regular 400</span> · <span style="font-weight:500">Medium 500</span> · <span style="font-weight:600">Semibold 600</span></div></div></div>
<div class="col"><div style="border-top:.25mm solid var(--tinta);padding-top:3mm"><h3>Kód, mezőazonosító, forrás · Codes and sources</h3>
<div class="mono" style="font-size:54pt;font-weight:500;letter-spacing:-.05em;line-height:1.22;margin-top:5mm">Geist Mono</div>
<div class="mono" style="font-size:12.5pt;margin-top:5mm;line-height:1.38">E03 · 402,44 MWh · 12 számla<br>B3 · MKIK-ESG-2026 · 0123456789</div>
<div class="mono g" style="margin-top:4mm;font-size:9.6pt">Regular 400 · <span style="font-weight:500">Medium 500</span></div></div></div>
</div>
<div class="row" style="gap:12mm;margin-top:10mm">
<div class="col"><h2>Miért ez</h2><p class="g s" style="margin-top:1.5mm">A Geist körei és egyenes szárai ugyanabból a szerkesztésből jönnek, mint a szóvédjegy. Táblázatos számjegyei egyforma szélesek, az ő és az ű hibátlan. A Mono ugyanarra a vázra épül, így a mezőkód és a mellette álló szöveg egy családnak látszik.</p></div>
<div class="col"><h2>Licenc és fájl</h2><p class="g s" style="margin-top:1.5mm">SIL Open Font License 1.1 (Vercel, 2024). Saját szerverről szolgáljuk ki, a latin és magyar részhalmaz változó betűként {os.path.getsize(os.path.join(kit.FONTS, "Geist-latin-hu.woff2")) // 1024} kB és {os.path.getsize(os.path.join(kit.FONTS, "GeistMono-latin-hu.woff2")) // 1024} kB. Külső betűszolgáltatás nincs, az app így hálózat nélkül is ugyanúgy néz ki.</p></div>
<div class="col"><h2>Amit nem választottunk</h2><p class="g s" style="margin-top:1.5mm">Inter: jó, de minden második felület ezt használja. SF Pro: csak Apple-eszközre licencelhető. Roboto Slab és Lato: a mkik.hu betűi, a terméknek saját hang kell. Tartalék: <span class="mono">system-ui, sans-serif</span>.</p></div>
</div>'''
page("04", "Betűk", "Typefaces", "Két család, egy váz.", "Two families, one skeleton.", tipo)

scale = [("Kijelző", "Display", "40 / 44", "600", "−2,8 %", "font-size:22pt;font-weight:600;letter-spacing:-.028em;line-height:1.1;white-space:nowrap", "Minden számnak forrása van."),
         ("Cím", "Title", "24 / 28", "600", "−2 %", "font-size:16pt;font-weight:600;letter-spacing:-.02em", "Energia és üvegházhatású gázok"),
         ("Alcím", "Heading", "17 / 24", "600", "−1 %", "font-size:11.5pt;font-weight:600;letter-spacing:-.01em", "13 kérdés megválaszolásra vár"),
         ("Törzs", "Body", "15 / 22", "400", "0", "font-size:10pt", "Hálózatból vételezett villamos energia"),
         ("Kicsi", "Small", "13 / 18", "400", "0", "font-size:8.6pt;color:var(--grafit)", "A fájlok a gépén maradnak. Nincs feltöltés."),
         ("Címke", "Label", "11 / 16", "Mono 500", "+9 %, verzál", "font-family:'Geist Mono';font-size:7.2pt;letter-spacing:.09em;text-transform:uppercase;color:var(--ko);font-weight:500", "Kód · Adat · Érték · Egység"),
         ("Adat", "Figure", "28 / 32", "600, táblázatos", "−3 %", "font-size:19pt;font-weight:600;letter-spacing:-.03em;font-variant-numeric:tabular-nums", "587,4 <span style='font-size:9pt;font-weight:500;color:var(--ko);letter-spacing:0'>MWh</span>")]
sk = '<div class="row" style="gap:10mm"><div style="flex:0 0 148mm"><table><tr><th style="width:22mm">Fokozat</th><th style="width:20mm">px / sor</th><th style="width:26mm">Súly</th><th>Minta</th></tr>'
for hu, en, px, wgt, tr, st, sample in scale:
    sk += f'<tr><td><b style="font-weight:600">{hu}</b><br><span class="g s">{en}</span></td><td class="c" style="padding-top:2.8mm">{px}</td><td class="c" style="padding-top:2.8mm;white-space:normal">{wgt}<br>{tr}</td><td style="vertical-align:middle"><span style="{st}">{sample}</span></td></tr>'
sk += '''</table></div><div class="col"><h3 style="margin-bottom:2mm">Számírás · Writing numbers</h3><table>
<tr><td style="width:41mm;white-space:nowrap"><span class="sq"></span>587,4 MWh</td><td class="g">Tizedesvessző. A mértékegység előtt nem törő szóköz.</td></tr>
<tr><td><span class="sq"></span>587 374 kWh</td><td class="g">Ezres tagolás keskeny, nem törő szóközzel, öt számjegytől.</td></tr>
<tr><td><span class="sq"></span>109,5 tCO₂e</td><td class="g">A 2-es alsó indexben. Szövegben: tonna CO₂-egyenérték.</td></tr>
<tr><td><span class="sq"></span>0 Ft · 18 fő · 733 m³</td><td class="g">A nulla is adat: kiírjuk, nem hagyjuk üresen.</td></tr>
<tr><td><span class="sq"></span>2025. 12. 31.</td><td class="g">Magyar dátumrend. Angolul: 31 December 2025.</td></tr>
<tr><td><span class="x">×</span>587.4MWh · 109,5 t CO2</td><td class="g">Nincs tizedespont, nincs összetapadt egység, nincs CO2.</td></tr>
</table><p class="g s" style="margin-top:4mm">Számoszlop mindig jobbra zárt, táblázatos számjegyekkel.</p></div></div>'''
page("04", "Fokozatok és számírás", "Scale and numbers", "Hét fokozat. A szám a főszereplő.", "Seven levels. The number is the lead.", sk)

# =================================================================== 05 ELEMEK
ICONS = [("Feltöltés", "Upload", '<path d="M3 15v6h18v-6M12 16V4M7 9l5-5 5 5"/>', None),
         ("Számla", "Invoice", '<path d="M5 2h14v20H5zM8 7h8M8 11h8M8 15h3"/>', (13, 13)),
         ("Táblázat", "Sheet", '<path d="M3 4h18v16H3zM3 9h18M9 9v11"/>', (14, 13)),
         ("Forrás", "Source", '<path d="M3 6h7M3 12h7M3 18h7M10 6h4v12h-4M14 12h3"/>', (17, 10)),
         ("Kérdés", "Question", '<path d="M3 4h18v13H10l-4 4v-4H3zM7 10.5h2M11 10.5h2M15 10.5h2"/>', None),
         ("Letöltés", "Download", '<path d="M3 15v6h18v-6M12 4v12M7 11l5 5 5-5"/>', None),
         ("Helyi gép", "Local machine", '<path d="M3 4h18v12H3zM12 16v5M7 21h10"/>', None),
         ("Zárt adat", "Data stays", '<path d="M5 11h14v10H5zM8 11V4h8v7"/>', (10, 14))]


def icon(path, cell, w="17mm", grid=False):
    g = ""
    if grid:
        g = "".join(f'<path d="M{i} 0v24M0 {i}h24" stroke="#DDE2E0" stroke-width=".06"/>' for i in range(0, 25, 1))
        g += '<path d="M0 0h24v24H0z" fill="none" stroke="#C9D0CE" stroke-width=".1"/>'
    c = f'<rect x="{cell[0]}" y="{cell[1]}" width="4" height="4" fill="{C["zold"]}" stroke="none"/>' if cell else ""
    return f'<svg viewBox="0 0 24 24" style="width:{w};height:{w};display:block" fill="none" stroke="{C["tinta"]}" stroke-width="2" stroke-linecap="butt" stroke-linejoin="miter">{g}{path}{c}</svg>'


ik = f'<div class="row" style="gap:14mm"><div style="flex:0 0 62mm"><div class="panel w" style="height:62mm">{icon(ICONS[1][2], ICONS[1][3], "46mm", True)}</div><div class="cap"><b>Számla</b> · 24 × 24 egység, 2 egység vonal. A négyzet 4 × 4.</div></div><div class="col"><div style="display:grid;grid-template-columns:repeat(4,1fr);gap:0 6mm">'
for hu, en, pth, cell in ICONS:
    ik += f'<div style="border-top:.25mm solid var(--vonal);padding:6mm 0 7mm">{icon(pth, cell)}<div style="margin-top:3mm;font-weight:600">{hu}</div><div class="g s">{en}</div></div>'
ik += '''</div><div class="row" style="gap:9mm;margin-top:3mm">
<p class="g s col">Egyenes vonal, derékszög, szögletes vég, 0 rádiusz: ugyanaz a szabály, mint a jelben. A legkisebb méret 16 képpont.</p>
<p class="g s col">Egy ikonban legfeljebb egy zöld négyzet lehet, és csak ott, ahol az eredmény vagy a védett adat van.</p>
<p class="g s col">Straight lines, right angles, square ends. At most one green square per icon, where the result is.</p></div></div></div>'''
page("05", "Ikonok", "Icons", "A jel szabályai, kicsiben.", "The mark’s rules, in small.", ik)

# ---- adatvizualizáció (a mintacég valós eredményei a repó képernyőképéről)
tiles = [("Energia", "587,4", "MWh"), ("Saját kibocsátás · Scope 1", "109,5", "tCO₂e"), ("Áram kibocsátása · Scope 2", "18,1", "tCO₂e"),
         ("Víz", "733", "m³"), ("Hulladék", "19,43", "t"), ("Létszám", "18", "fő")]
mix = [("E03", "Földgáz", 402.44, "12 számla"), ("E05", "Gázolaj", 96.069, "205 tétel"), ("E01", "Villamos energia", 78.512, "13 számla"), ("E06", "Benzin", 10.353, "32 tétel")]
tot = sum(m[2] for m in mix)
dv = '<div class="row" style="gap:12mm"><div style="flex:0 0 150mm"><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:3mm">'
for k, v, u in tiles:
    dv += f'<div class="tile"><div class="k">{k}</div><div class="v">{v}<small>{u}</small></div></div>'
dv += '</div><h3 style="margin-top:8mm">Energia forrás szerint · MWh</h3><table style="margin-top:1.5mm">'
for code, name, val, src in mix:
    wd = val / mix[0][2] * 100
    dv += f'<tr><td class="c" style="width:11mm">{code}</td><td style="width:32mm">{name}</td><td style="padding-top:3.3mm"><div style="height:2.6mm;width:{wd:.1f}%;background:{C["tinta"] if code != "E03" else C["zold"]};min-width:.5mm"></div></td><td class="n mono" style="width:20mm;font-size:8pt">{num(val, 2) if val > 100 else num(val, 3)}</td><td class="c n" style="width:20mm;padding-right:0">{src}</td></tr>'
dv += f'''</table>
<h3 style="margin-top:8mm">Kitöltöttség · 54 mező</h3>
<div style="display:flex;height:4mm;margin-top:2.5mm;gap:.6mm"><div style="flex:43;background:{C["zold"]}"></div><div style="flex:2;background:{C["tinta"]}"></div><div style="flex:9;background:repeating-linear-gradient(135deg,{C["borostyan"]} 0 .35mm,{C["borostyan_tint"]} .35mm 1.1mm)"></div></div>
<div class="mono" style="font-size:6.8pt;display:flex;gap:.6mm;margin-top:1.5mm;color:var(--grafit)"><span style="flex:43">43 számolt</span><span style="flex:2;white-space:nowrap">2 cégadat</span><span style="flex:9;text-align:right;color:var(--bor)">9 hiányzik</span></div>
</div><div class="col"><table>
<tr><td style="width:36mm"><b style="font-weight:600">Előbb a szám</b></td><td class="g">Egyetlen értéket csempe mutat, nem diagram. Diagram csak összehasonlításhoz kell.</td></tr>
<tr><td><b style="font-weight:600">Sávok, nem szeletek</b></td><td class="g">Vízszintes sáv közös alapvonalról, nagyság szerint rendezve. Nincs kör- és gyűrűdiagram.</td></tr>
<tr><td><b style="font-weight:600">Egy kiemelés</b></td><td class="g">A sávok tintaszínűek. Zöld csak az az egy, amiről a mondat szól.</td></tr>
<tr><td><b style="font-weight:600">Mindig ott a forrás</b></td><td class="g">Minden érték mellett áll a mezőkód és a dokumentumok száma.</td></tr>
<tr><td><b style="font-weight:600">A hiány látszik</b></td><td class="g">A hiányzó adat borostyán sraffozás, nem nulla és nem üres hely.</td></tr>
<tr><td><b style="font-weight:600">Nincs dísz</b></td><td class="g">Nincs árnyék, színátmenet, 3D, rácsvonal és jelmagyarázat-doboz. A felirat a sáv mellett áll.</td></tr>
</table><p class="g s" style="margin-top:4mm">Az ábrák a repó Kovászos Kenyér Kft. nevű, kitalált mintacégének eredményeit mutatják.<br>Figures are from the fictional sample company in the repository.</p></div></div>'''
page("05", "Adatvizualizáció", "Data visualisation", "Előbb a szám, aztán az ábra.", "The number first, the chart second.", dv)

# ---- UI
ui = f'''<div class="row" style="gap:12mm"><div class="col">
<h3>Gombok · Buttons</h3><div style="display:flex;gap:3mm;margin-top:3mm;align-items:center"><span class="btn">Minden letöltése (ZIP)</span><span class="btn s2">Beállítások</span><span style="font-weight:600;color:var(--zold);font-size:8.4pt;margin-left:2mm">Minden forrás kinyitása</span></div>
<p class="g s" style="margin-top:3mm">Képernyőnként egy zöld gomb. Sarok 8 px, magasság 40 px, felirat 14 / 600. A fehér gomb kerete 1 px, #C9D0CE.</p>
<h3 style="margin-top:8mm">Állapotok · States</h3><div style="display:flex;gap:2.5mm;margin-top:3mm;flex-wrap:wrap"><span class="chip z"><span class="sq" style="margin:0;width:1.5mm;height:1.5mm"></span>számolt</span><span class="chip">cégadat</span><span class="chip b">hiányzik</span><span class="chip">AI: ki</span><span class="chip">Helyi feldolgozás · 0 Ft</span><span class="chip z">Helyi gép</span></div>
<p class="g s" style="margin-top:3mm">Három adatállapot, három szín: zöld alap (számolt), Papír (a cégtől kapott adat), borostyán alap (hiányzik). Piros nincs: a hiány teendő, nem hiba.</p>
<h3 style="margin-top:8mm">Lépések · Steps</h3>
<div style="display:flex;align-items:center;gap:3mm;margin-top:3.5mm;font-weight:600;font-size:8.6pt">
<span style="display:inline-flex;align-items:center;gap:2mm;color:var(--grafit)"><span style="width:5.4mm;height:5.4mm;border-radius:50%;box-shadow:inset 0 0 0 .35mm {C["zold"]};display:inline-flex;align-items:center;justify-content:center"><svg viewBox="0 0 12 12" style="width:2.8mm"><path d="M2.5 6.2l2.4 2.5 4.6-5.2" fill="none" stroke="{C["zold"]}" stroke-width="1.6"/></svg></span>Feltöltés</span>
<span style="width:9mm;border-top:.3mm solid #C9D0CE"></span>
<span style="display:inline-flex;align-items:center;gap:2mm;color:var(--grafit)"><span style="width:5.4mm;height:5.4mm;border-radius:50%;box-shadow:inset 0 0 0 .3mm #C9D0CE;display:inline-flex;align-items:center;justify-content:center;font-size:7.4pt">2</span>Kérdések <span class="chip b" style="font-weight:600">13</span></span>
<span style="width:9mm;border-top:.3mm solid #C9D0CE"></span>
<span style="display:inline-flex;align-items:center;gap:2mm"><span style="width:5.4mm;height:5.4mm;border-radius:50%;background:{C["tinta"]};color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:7.4pt">3</span>Letöltés</span></div>
<p class="g s" style="margin-top:3mm">Feltöltés, Kérdések, Letöltés. Az aktuális lépés tinta, a kész lépés zöld pipa, a várakozó szám borostyán.</p>
</div><div class="col">
<h3>Mezősor és forrás · Field row with source</h3>
<div style="border:.25mm solid var(--vonal);border-radius:2.2mm;margin-top:3mm;overflow:hidden">
<div style="display:flex;align-items:center;gap:2.5mm;padding:2.6mm 3.4mm;background:var(--papir);font-weight:600"><span class="mono" style="font-size:7pt;background:{C["tinta"]};color:#fff;padding:.5mm 1.6mm;border-radius:.8mm;font-weight:500">B3</span>Energia és üvegházhatású gázok</div>
<table style="font-size:8.6pt">
<tr><td class="c" style="padding-left:3.4mm;width:15mm">E01</td><td>Hálózatból vételezett villamos energia</td><td class="n" style="font-weight:600">78,512</td><td class="g" style="width:11mm">MWh</td><td style="width:19mm"><span class="chip z">számolt</span></td></tr>
<tr style="background:{C["zold_tint"]}"><td class="c" style="padding-left:3.4mm">E03</td><td>Földgáz</td><td class="n" style="font-weight:600">402,44</td><td class="g">MWh</td><td><span class="chip z" style="background:#fff">számolt</span></td></tr>
<tr><td colspan="5" style="padding:2.6mm 3.4mm 3mm 18.4mm;border-top:0;background:{C["zold_tint"]}"><div class="mono" style="font-size:7pt;line-height:1.75;color:{C["zold_mely"]}">12 gázszámla · 2025. 01.–12.<br>Σ m³ × fűtőérték → MWh<br>forrástábla: E03, 12 sor</div></td></tr>
<tr><td class="c" style="padding-left:3.4mm">E04</td><td>Távhő</td><td class="n" style="font-weight:600">0</td><td class="g">MWh</td><td><span class="chip z">számolt</span></td></tr>
<tr><td class="c" style="padding-left:3.4mm;border-bottom:0">W02</td><td style="border-bottom:0">Újrahasznosított hulladék aránya</td><td class="n g" style="border-bottom:0">–</td><td class="g" style="border-bottom:0">%</td><td style="border-bottom:0"><span class="chip b">hiányzik</span></td></tr>
</table></div>
<p class="g s" style="margin-top:3mm">A sor kinyitva megmutatja, miből lett a szám: hány dokumentum, milyen képlet, a forrástábla melyik sorai. Kód Geist Mono, érték jobbra zárt, táblázatos számjegyekkel.</p>
<p class="g s" style="margin-top:2mm">Sarok: kártya 12 px, gomb 8 px, címke 999 px. Vonal: 1 px Vonal. Árnyék nincs.</p>
</div></div>'''
page("05", "Felületi elemek", "Interface components", "Kevés elem, egy zöld gomb.", "Few components, one green button.", ui)


# ---- kész alkalmazásfájlok beemelése (alkalmazasok/web|app|print/*.png); ha még nincs fájl, a könyv saját vektoros vázlata áll a helyén
APPDIR = os.path.join(ROOT, "alkalmazasok")


def found(sub, want=(), skip=()):
    d = os.path.join(APPDIR, sub)
    if not os.path.isdir(d):
        return []
    out = []
    for f in sorted(os.listdir(d)):
        low = f.lower()
        if not low.endswith(".png") or low.startswith("."):
            continue
        if want and not any(k in low for k in want):
            continue
        if any(k in low for k in skip):
            continue
        out.append(os.path.join(d, f))
    return out


def gallery(paths, note_hu, note_en, W=261.0, H=124.0, gap=6.0):
    from PIL import Image
    items = []
    for p in paths:
        try:
            w, h = Image.open(p).size
        except Exception:
            continue
        items.append((p, w / h))
    if not items:
        return None
    capH = 6.0
    best = None
    n = len(items)
    splits = [[items]] + [[items[:i], items[i:]] for i in range(1, n)]
    for rows in splits:
        hs = [(W - gap * (len(r) - 1)) / sum(a for _, a in r) for r in rows]
        avail = H - capH * len(rows)
        while sum(hs) > avail + 1e-6:          # a legmagasabb sort vágjuk vissza, a többi teljes szélességű marad
            i = hs.index(max(hs))
            rest = sum(hs) - hs[i]
            second = max([h for j, h in enumerate(hs) if j != i], default=0)
            hs[i] = max(avail - rest, second) if avail - rest < second else avail - rest
            if all(abs(h - hs[0]) < 1e-6 for h in hs) and sum(hs) > avail:
                hs = [avail / len(hs)] * len(hs)
        area = sum(h * h * sum(a for _, a in r) for h, r in zip(hs, rows))
        small = min(h * a for h, r in zip(hs, rows) for _, a in r)
        score = area + 40 * small
        if best is None or score > best[0]:
            best = (score, rows, hs)
    _, rows, hs = best
    html = ""
    for r, h in zip(rows, hs):
        html += f'<div style="display:flex;gap:{gap}mm;align-items:flex-start;margin-bottom:2.5mm">'
        for p, a in r:
            rel = os.path.relpath(p, ROOT)
            html += (f'<div style="width:{h * a:.2f}mm"><img src="{rel}" style="display:block;height:{h:.2f}mm;width:{h * a:.2f}mm;border-radius:1.6mm;box-shadow:0 0 0 .25mm {C["vonal"]}">'
                     f'<div class="mono" style="font-size:6.2pt;color:var(--ko);margin-top:1.4mm;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{os.path.basename(p)}</div></div>')
        html += "</div>"
    note = f'<p class="g s" style="max-width:none">{note_hu}</p><p class="g s" style="max-width:none;margin-top:2.5mm">{note_en}</p>'
    roww = sum(hs[0] * a for _, a in rows[0]) + gap * (len(rows[0]) - 1)
    if len(rows) == 1 and roww < W - 70:
        return f'<div class="row" style="gap:12mm;align-items:flex-start"><div style="flex:0 0 {roww:.1f}mm">{html}</div><div class="col" style="padding-top:1mm">{note}</div></div>'
    lastw = sum(hs[-1] * a for _, a in rows[-1]) + gap * (len(rows[-1]) - 1)
    if len(rows) > 1 and lastw < W - 70:
        k = html.rindex('<div style="display:flex;gap:')
        return html[:k] + f'<div class="row" style="gap:12mm;align-items:flex-start"><div style="flex:0 0 {lastw:.1f}mm">{html[k:]}</div><div class="col" style="padding-top:1mm">{note}</div></div>'
    return html + f'<div class="row" style="gap:9mm;margin-top:2mm"><p class="g s col" style="max-width:none">{note_hu}</p><p class="g s" style="flex:0 0 84mm">{note_en}</p></div>'


def use(paths, fallback, note_hu, note_en, H=124.0):
    return gallery(paths, note_hu, note_en, H=H) or fallback


# =================================================================== 06 ALKALMAZÁSOK
app = f'''<div style="border:.25mm solid var(--vonal);border-radius:3mm;overflow:hidden;height:118mm;background:var(--papir)">
<div style="height:13mm;background:#fff;border-bottom:.25mm solid var(--vonal);display:flex;align-items:center;justify-content:space-between;padding:0 7mm">
{LK("44mm")}<div style="display:flex;gap:2mm;align-items:center"><span class="chip">AI: ki</span><span class="chip">Helyi feldolgozás · 0 Ft</span><span class="chip z"><span class="sq" style="margin:0;width:1.5mm;height:1.5mm"></span>Helyi gép</span><span style="font-size:7.6pt;font-weight:500;color:var(--grafit);margin:0 2mm">Beállítások</span><span class="btn s2" style="padding:1.4mm 3mm;font-size:7.4pt">Adatok törlése</span></div></div>
<div style="height:13mm;background:#fff;border-bottom:.25mm solid var(--vonal);display:flex;align-items:center;justify-content:center;gap:4mm;font-weight:600;font-size:8.4pt">
<span style="color:var(--grafit)">Feltöltés</span><span style="width:10mm;border-top:.3mm solid #C9D0CE"></span><span style="color:var(--grafit)">Kérdések <span class="chip b" style="font-weight:600">13</span></span><span style="width:10mm;border-top:.3mm solid #C9D0CE"></span><span style="display:inline-flex;align-items:center;gap:2mm"><span style="width:5.2mm;height:5.2mm;border-radius:50%;background:{C["tinta"]};color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:7.2pt">3</span>Letöltés</span></div>
<div style="padding:7mm 30mm 0">
<div style="display:flex;justify-content:space-between;align-items:flex-end"><div style="font-size:17pt;font-weight:600;letter-spacing:-.025em">Kovászos Kenyér Kft.</div><div style="display:flex;gap:1.6mm"><span class="chip" style="background:#fff">2025</span><span class="chip z">számolt: 43</span><span class="chip" style="background:#fff">cégadat: 2</span><span class="chip b">hiányzik: 9</span></div></div>
<div style="display:grid;grid-template-columns:repeat(6,1fr);gap:2.6mm;margin-top:5mm">''' + "".join(f'<div class="tile" style="padding:2.6mm 3mm"><div class="k" style="font-size:6.6pt;white-space:nowrap;overflow:hidden">{k.split(" · ")[0]}</div><div class="v" style="font-size:13pt;margin-top:4.4mm">{v}<small style="font-size:6.6pt">{u}</small></div></div>' for k, v, u in tiles) + f'''</div>
<div style="display:flex;gap:2.6mm;margin-top:4mm"><span class="btn" style="flex:1.5;padding:3.2mm">Minden letöltése (ZIP)</span>''' + "".join(f'<span class="tile" style="flex:1;padding:1.8mm 3mm;font-weight:600;font-size:7.8pt">{a}<br><span class="mono" style="font-size:6.4pt;color:var(--zold);font-weight:500">{b}</span></span>' for a, b in (("VSME jelentés", "PDF"), ("Beadandó", "JSON · CSV"), ("Kérdőív", "PDF"), ("Forrástábla", "CSV"))) + f'''</div>
<div class="tile" style="margin-top:4mm;padding:0;overflow:hidden"><table style="font-size:8pt">
<tr><td class="c" style="padding-left:3.4mm;width:15mm;border-top:0">E01</td><td style="border-top:0">Hálózatból vételezett villamos energia</td><td class="n" style="font-weight:600;border-top:0">78,512</td><td class="g" style="width:12mm;border-top:0">MWh</td><td style="width:20mm;border-top:0"><span class="chip z">számolt</span></td><td class="c n" style="width:22mm;border-top:0">13 forrás</td></tr>
<tr><td class="c" style="padding-left:3.4mm;border-bottom:0">E03</td><td style="border-bottom:0">Földgáz</td><td class="n" style="font-weight:600;border-bottom:0">402,44</td><td class="g" style="border-bottom:0">MWh</td><td style="border-bottom:0"><span class="chip z">számolt</span></td><td class="c n" style="border-bottom:0">12 forrás</td></tr></table></div>
</div></div>
<div class="row" style="gap:9mm;margin-top:4mm"><p class="g s col" style="max-width:none"><b style="color:var(--tinta);font-weight:600">Fejléc</b> · 56 px magas, fehér, alul 1 px vonal. A lockup szélessége 168 px, bal margója 28 px. A levél-ikon és az „ESG-KKV” felirat megszűnik.</p><p class="g s col" style="max-width:none"><b style="color:var(--tinta);font-weight:600">Tartalom</b> · Papír háttér, fehér kártyák, árnyék nélkül. Egy zöld gomb: a letöltés. A figyelmeztető sáv helyett a borostyán címke számol.</p><p class="g s col" style="max-width:none">The header carries the lockup at 168 px. One green button per screen; missing data is counted in amber, not shouted in a banner.</p></div>'''
page("06", "Az alkalmazás", "The app", "A fejlécben a lockup, a lapon a számok.", "The lockup in the header, the numbers on the page.",
     use(found("app", want=("eredmeny", "feltoltes")), app, "<b style='color:var(--tinta);font-weight:600'>Fejléc</b> · fehér, alul 1 px vonal, benne a vízszintes lockup. A levél-ikon és az „ESG-KKV” felirat megszűnik. Képernyőnként egy zöld gomb; a hiányzó adatot borostyán címke számolja.", "The header carries the lockup. One green button per screen; missing data is counted in amber."))

# ---- ikon és favicon
def fav_grid():
    u = 9
    s = f'<svg viewBox="-1 -1 {16 * u + 2} {16 * u + 2}" style="width:46mm;display:block">'
    s += f'<path fill="{C["tinta"]}" d="M0 0h{16 * u}v{4 * u}H0zM0 {6 * u}h{16 * u}v{4 * u}H0zM0 {12 * u}h{10 * u}v{4 * u}H0z"/><path fill="{C["zold"]}" d="M{12 * u} {12 * u}h{4 * u}v{4 * u}h-{4 * u}z"/>'
    for i in range(17):
        s += f'<path d="M{i * u} 0v{16 * u}M0 {i * u}h{16 * u}" stroke="#AEB6B4" stroke-width=".35" fill="none"/>'
    return s + "</svg>"


def safe_icon():
    base = kit.icon_svg(1024, radius=0)
    return base.replace("</svg>", f'<circle cx="512" cy="512" r="409.6" fill="none" stroke="{C["zold_vil"]}" stroke-width="5" stroke-dasharray="18 14"/></svg>').replace("<svg ", '<svg style="width:36mm;display:block" ')


ikon = f'''<div class="row" style="gap:12mm">
<div style="flex:0 0 150mm"><div class="row" style="gap:8mm;align-items:flex-end">
<div>{ICON("52mm")}<div class="cap"><b>App-ikon</b> · tinta alap, fehér sorok, világos zöld négyzet</div></div>
<div>{ICON("36mm", bg="#FFFFFF", rows=C["tinta"], cell=C["zold"]).replace('<rect ', f'<rect stroke="{C["vonal"]}" stroke-width="6" ', 1)}<div class="cap"><b>Világos</b> · sötét felületre</div></div>
<div>{safe_icon()}<div class="cap"><b>Maszkolható</b> · biztonsági kör 80 %</div></div>
</div>
<div class="row" style="gap:9mm;align-items:flex-end;margin-top:10mm">''' + "".join(f'<div>{ICON(f"{px}px")}<div class="cap mono" style="font-size:6.4pt">{px}</div></div>' for px in (180, 96, 64, 48)) + "".join(f'<div>{MK(f"{px}px")}<div class="cap mono" style="font-size:6.4pt">{px}</div></div>' for px in (32, 16)) + f'''</div>
<p class="g s" style="margin-top:4mm;max-width:140mm">Az ikonban a jel a felület felét tölti ki: 8 egység a 16-ból, körben 4 egység margó. A sarok-rádiusz 22,37 %; a maszkolható változat négyzetes, a rendszer vágja. 48 képpont alatt nincs háttér, csak a jel.</p>
</div>
<div class="col"><div class="panel w" style="height:62mm">{fav_grid()}</div><div class="cap"><b>Favicon, 16 × 16 képpont</b> · 1 egység = 2 képpont. A sorok 4, a sorközök 2, a négyzet 4 × 4 képpont; él nem esik két képpont közé. Sötét módban a sorok fehérek, a négyzet világos zöld (<span class="mono">favicon.svg</span>, <span class="mono">prefers-color-scheme</span>).</div>
<p class="g s" style="margin-top:4mm">The mark fills half the icon. At 16 px one unit is two pixels, so every edge sits on the pixel grid.</p></div></div>'''
page("06", "Telefonon", "On the phone", "Ugyanaz a rend, egy hasábban.", "The same order, in one column.",
     use(found("app", want=("telefon", "pwa")), '<p class="g">[alkalmazasok/app/app_telefon.png, pwa_kezdokepernyo.png]</p>',
         "<b style='color:var(--tinta);font-weight:600'>Telepített app</b> · a PWA a kezdőképernyőről indul, hálózat nélkül is.<br><br><b style='color:var(--tinta);font-weight:600'>Kezdőképernyő</b> · tinta alapú ikon, fehér sorok, világos zöld négyzet. Az ikon alatti név: Kamara ESG.",
         "Installed as a PWA and usable offline. Home-screen icon: ink ground, white rows, light green square."))

page("06", "Ikon és favicon", "App icon and favicon", "Tizenhat képponton is ugyanaz.", "The same at sixteen pixels.", ikon)

# ---- weboldal
web = f'''<div style="border:.25mm solid var(--vonal);border-radius:3mm;overflow:hidden;height:124mm;background:#fff;position:relative">
<div style="height:14mm;display:flex;align-items:center;justify-content:space-between;padding:0 12mm;border-bottom:.25mm solid var(--vonal)">{LK("46mm")}
<div style="display:flex;gap:7mm;align-items:center;font-size:8pt;font-weight:500;color:var(--grafit)"><span>Hogyan működik</span><span>Adatkezelés</span><span>Forráskód</span><span class="btn t" style="padding:1.8mm 3.6mm;font-size:7.8pt">Letöltés</span></div></div>
<div style="padding:17mm 12mm 0;display:flex;gap:10mm">
<div style="flex:0 0 122mm">
<div class="mono" style="font-size:6.6pt;letter-spacing:.09em;text-transform:uppercase;color:var(--zold);font-weight:500">VSME alapmodul · MKIK-ESG-2026</div>
<div style="font-size:33pt;font-weight:600;letter-spacing:-.035em;line-height:1.04;margin-top:4mm">Számlákból kész<br>ESG-jelentés.</div>
<p style="font-size:10.6pt;line-height:1.45;color:var(--grafit);margin-top:5mm;max-width:104mm">Húzza be a cég számláit és nyilvántartásait. A Kamara ESG kiszámolja az adatpontokat, megkérdezi, ami hiányzik, és elkészíti a beadandót. A saját gépén, 0 Ft-ért.</p>
<div style="display:flex;gap:3mm;margin-top:7mm;align-items:center"><span class="btn" style="padding:3mm 6mm;font-size:9pt">Letöltés</span><span class="btn s2" style="padding:3mm 6mm;font-size:9pt">Kipróbálás mintacéggel</span></div>
<div class="mono g" style="font-size:6.8pt;margin-top:5mm;letter-spacing:.03em">macOS · Windows · Linux · Docker &nbsp;·&nbsp; MIT-licenc</div>
</div>
<div class="col" style="padding-top:1mm">
<table style="font-size:8.6pt">
<tr><td class="c" style="width:14mm">E03</td><td>Földgáz</td><td class="n" style="font-weight:600">402,44 <span class="g" style="font-weight:400">MWh</span></td><td class="c n" style="padding-right:0">12 számla</td></tr>
<tr><td class="c">E05</td><td>Gázolaj</td><td class="n" style="font-weight:600">96,069 <span class="g" style="font-weight:400">MWh</span></td><td class="c n" style="padding-right:0">205 tétel</td></tr>
<tr><td class="c">E01</td><td>Villamos energia</td><td class="n" style="font-weight:600">78,512 <span class="g" style="font-weight:400">MWh</span></td><td class="c n" style="padding-right:0">13 számla</td></tr>
<tr><td class="c">E06</td><td>Benzin</td><td class="n" style="font-weight:600">10,353 <span class="g" style="font-weight:400">MWh</span></td><td class="c n" style="padding-right:0">32 tétel</td></tr>
<tr><td class="c" style="border-top:.4mm solid var(--tinta);border-bottom:0">E08</td><td style="border-top:.4mm solid var(--tinta);border-bottom:0;font-weight:600">Teljes energiafelhasználás</td><td class="n" style="border-top:.4mm solid var(--tinta);border-bottom:0;font-weight:600">587,374 <span class="g" style="font-weight:400">MWh</span></td><td style="border-top:.4mm solid var(--tinta);border-bottom:0;padding-right:0;text-align:right"><span style="display:inline-block;width:3.4mm;height:3.4mm;background:var(--zold);vertical-align:-.5mm"></span></td></tr>
</table>
<div class="g s" style="margin-top:3mm">Minden számnak forrása van.</div>
</div></div>
<div style="position:absolute;left:12mm;right:12mm;bottom:0;height:13mm;border-top:.25mm solid var(--vonal);display:flex;align-items:center;gap:12mm;font-size:7.8pt;color:var(--grafit)">
<span><b style="color:var(--tinta);font-weight:600">54</b> mező</span><span><b style="color:var(--tinta);font-weight:600">B1–B11</b> adatpont</span><span><b style="color:var(--tinta);font-weight:600">0 Ft</b> dokumentumonként</span><span><b style="color:var(--tinta);font-weight:600">0</b> felhőfeltöltés</span><span><b style="color:var(--tinta);font-weight:600">170</b> teszt</span></div>
</div>
<div class="row" style="gap:9mm;margin-top:4mm"><p class="g s col" style="max-width:none"><b style="color:var(--tinta);font-weight:600">Nyitóképernyő</b> · fehér alap, 12 oszlop, bal oldalon az állítás, jobb oldalon egy valódi forrástábla. Kép, illusztráció és színátmenet nincs.</p><p class="g s col" style="max-width:none"><b style="color:var(--tinta);font-weight:600">A jel a lapon</b> · az összegsor végén a négyzet ugyanazt jelenti, mint a logóban: itt a kész érték.</p><p class="g s col" style="max-width:none">White page, the claim on the left, a real source table on the right. The square closes the total row, as in the mark.</p></div>'''
page("06", "kamaraesg.hu", "The website", "Egy állítás, alatta valódi adat.", "One claim, real data beneath.",
     use(found("web"), web, "<b style='color:var(--tinta);font-weight:600'>Nyitóképernyő</b> · fehér alap, középen az állítás, alatta a mintacég valódi eredménye. Illusztráció és színátmenet nincs. Egy zöld gomb.", "White page, the claim in the centre, the sample company’s real result beneath. No illustration, no gradient."))

# ---- dia
dia = f'''<div class="row" style="gap:8mm">
<div style="flex:1"><div style="aspect-ratio:16/9;background:{C["tinta"]};border-radius:2mm;position:relative;color:#fff;padding:9mm 10mm">
{LK("42mm", W_, C["zold_vil"])}
<div style="position:absolute;left:10mm;bottom:17mm;font-size:25pt;font-weight:600;letter-spacing:-.035em;line-height:1.05">Számlákból kész<br>ESG-jelentés.</div>
<div class="mono" style="position:absolute;left:10mm;bottom:9mm;font-size:6.4pt;letter-spacing:.09em;text-transform:uppercase;color:#9AA5A3">MKIK ESG-hackathon · 2026</div>
<div style="position:absolute;right:10mm;bottom:9mm;width:7mm;height:7mm;background:{C["zold_vil"]}"></div></div>
<div class="cap"><b>Nyitódia</b> · tinta alap, negatív lockup, egy mondat. A négyzet a jobb alsó sarokban zár.</div></div>
<div style="flex:1"><div style="aspect-ratio:16/9;background:#fff;border:.25mm solid var(--vonal);border-radius:2mm;position:relative;padding:9mm 10mm">
<div class="mono" style="font-size:6.4pt;letter-spacing:.09em;text-transform:uppercase;color:var(--ko)"><span style="color:var(--zold);margin-right:2mm">03</span>Eredmény</div>
<div style="display:flex;gap:9mm;margin-top:13mm">
<div><div style="font-size:38pt;font-weight:600;letter-spacing:-.045em;line-height:1">54</div><div class="g s" style="margin-top:2mm">mező a beadandóban</div></div>
<div><div style="font-size:38pt;font-weight:600;letter-spacing:-.045em;line-height:1">0 Ft</div><div class="g s" style="margin-top:2mm">dokumentumonként</div></div>
<div><div style="font-size:38pt;font-weight:600;letter-spacing:-.045em;line-height:1;color:var(--zold)">30/30</div><div class="g s" style="margin-top:2mm">mindhárom mintacégen</div></div></div>
<div style="position:absolute;left:10mm;right:10mm;bottom:8mm;display:flex;justify-content:space-between;align-items:center">{MK("4.5mm")}<span class="mono" style="font-size:6pt;letter-spacing:.09em;color:var(--ko)">KAMARAESG.HU &nbsp;·&nbsp; 03</span></div></div>
<div class="cap"><b>Számdia</b> · fehér alap, legfeljebb három szám, egy zöld. Lábléc: jel balra, cím és oldalszám jobbra.</div></div>
</div>
<div class="row" style="gap:9mm;margin-top:6mm"><p class="g s col" style="max-width:none">16 : 9, margó a szélesség 7,5 %-a. Cím: Geist Semibold, a diamagasság 11 %-a. Egy dián egy állítás.</p><p class="g s col" style="max-width:none">Képernyőkép csak valódi futásból. Ábra a könyv adatvizualizációs szabályai szerint.</p><p class="g s col" style="max-width:none">One claim per slide, at most three numbers, one of them green.</p></div>'''
page("06", "Pitch-dia", "Pitch slide", "Egy dia, egy állítás.", "One slide, one claim.",
     use(found("print", want=("dia", "slide", "pitch")), dia, "16 : 9. Egy dián egy állítás, legfeljebb három szám, egy zöld. Képernyőkép csak valódi futásból.", "One claim per slide, at most three numbers, one of them green."))

# ---- névjegy + avatar
nj = f'''<div class="row" style="gap:10mm;align-items:flex-start">
<div><div style="width:85mm;height:55mm;background:#fff;border:.25mm solid var(--vonal);position:relative;padding:6mm">
{LK("40mm")}
<div style="position:absolute;left:6mm;bottom:6mm"><div style="font-weight:600;font-size:9.4pt;letter-spacing:-.01em">Gábor Csaba</div><div class="g" style="font-size:7pt">fejlesztő</div>
<div class="mono" style="font-size:6.2pt;line-height:1.6;color:var(--grafit);margin-top:2.2mm">[e-mail-cím]<br>kamaraesg.hu</div></div>
<div style="position:absolute;right:6mm;bottom:6mm;width:4mm;height:4mm;background:var(--zold)"></div></div>
<div class="cap"><b>Névjegy, előlap</b> · 85 × 55 mm, margó 6 mm</div></div>
<div><div style="width:85mm;height:55mm;background:{C["tinta"]};display:flex;align-items:center;justify-content:center">{MK("16mm", W_, C["zold_vil"])}</div>
<div class="cap"><b>Hátlap</b> · tinta, a jel 16 mm, középen</div></div>
<div class="col"><div class="row" style="gap:6mm;align-items:flex-end">
<div><div style="width:34mm;height:34mm;border-radius:50%;background:{C["tinta"]};display:flex;align-items:center;justify-content:center">{MK("15mm", W_, C["zold_vil"])}</div><div class="cap"><b>Avatar</b> · kör</div></div>
<div><div style="width:34mm;height:34mm;background:#fff;border:.25mm solid var(--vonal);display:flex;align-items:center;justify-content:center">{MK("17mm")}</div><div class="cap"><b>Avatar</b> · négyzet</div></div></div></div>
</div>
<div class="row" style="gap:9mm;margin-top:9mm">
<p class="g s col" style="max-width:none"><b style="color:var(--tinta);font-weight:600">Névjegy</b> · 350 g ofszet, matt, fólia nélkül. Két szín: tinta és kamarazöld. Név 9,4 pt Semibold, adatok 6,2 pt Geist Mono. A szögletes zárójelben álló sor kitöltendő.</p>
<p class="g s col" style="max-width:none"><b style="color:var(--tinta);font-weight:600">Avatar</b> · körben a jel a kör átmérőjének 44 %-a, hogy a sarkai a körön belül maradjanak. Négyzetben 50 %. Szöveg nem kerül az avatarba.</p>
<p class="g s col" style="max-width:none">Business card 85 × 55 mm, two colours. In a circular avatar the mark is 44 % of the diameter so its corners stay inside.</p></div>'''
page("06", "Névjegy és avatar", "Business card and avatar", "A legkisebb felületek.", "The smallest surfaces.",
     use(found("print", skip=("dia", "slide", "pitch")), nj, "<b style='color:var(--tinta);font-weight:600'>Névjegy</b> · 85 × 55 mm, két szín: tinta és kamarazöld. <b style='color:var(--tinta);font-weight:600'>Avatar</b> · a negatív jel tintán, szöveg nélkül; körben a jel a kör átmérőjének 44 %-a.<br><br><b style='color:var(--tinta);font-weight:600'>Borítókép</b> · tinta alap, negatív lockup jobbra zárva, egy mondat.", "Business card 85 × 55 mm, two colours. The avatar carries the mark only.", H=140.0))

# =================================================================== 07 FÁJLOK
files = [("logo/kamaraesg_jel*.svg", "A jel: színes, fehér, egyszínű tinta, egyszínű fehér"),
         ("logo/kamaraesg_szovedjegy*.svg", "A szóvédjegy: tinta és fehér"),
         ("logo/kamaraesg_lockup*.svg", "Vízszintes lockup: színes, fehér, egyszínű"),
         ("logo/kamaraesg_lockup_mkik*.svg", "Hackathon-lockup: színes és fehér"),
         ("logo/kamaraesg_appikon*_1024.svg", "App-ikon: tinta, világos, maszkolható"),
         ("logo/favicon.svg", "16 képpontos rácsra rajzolt favicon, sötét móddal"),
         ("fonts/", "Geist és Geist Mono: eredeti változó TTF, woff2 részhalmaz, OFL.txt"),
         ("alkalmazasok/web · app · print", "Weboldal, alkalmazásfelület, dia, névjegy, avatar"),
         ("_forras/geo.py", "A jel és a betűk geometriája"),
         ("_forras/kit.py · build_assets.py · build_book.py", "Színek, kontraszt, fájlok, a könyv"),
         ("_ellenorzes/", "A könyv oldalképei és az áttekintő lap")]
fj = '<div class="row" style="gap:14mm"><div style="flex:0 0 142mm"><table><tr><th>Fájl</th><th>Tartalom</th></tr>'
for a, b in files:
    fj += f'<tr><td class="mono" style="font-size:7.2pt;white-space:nowrap;padding:2.3mm 4mm 1.9mm 0">{a}</td><td class="g s" style="padding:1.9mm 0">{b}</td></tr>'
fj += '''</table>
<div class="mono" style="font-size:6.9pt;line-height:1.7;background:var(--papir);border-radius:2mm;padding:3.4mm 4mm;margin-top:5mm;color:var(--grafit)">cd _forras &amp;&amp; python3 -m venv .venv<br>.venv/bin/pip install skia-pathops fonttools brotli pillow pymupdf<br>.venv/bin/python build_assets.py &amp;&amp; .venv/bin/python build_book.py --pdf --shots</div>
</div><div class="col"><h3 style="margin-bottom:2mm">Nyitott kérdések · Open questions</h3><table>
<tr><td class="c" style="width:9mm">01</td><td>Védjegykutatás nem készült. A jel hasonlóságát menüikonokhoz és táblázatkezelők jeleihez szemre ellenőriztük, nem adatbázisban.</td></tr>
<tr><td class="c">02</td><td>A CMYK-értékek számítottak. Nyomtatás előtt próbanyomat és Pantone-megfeleltetés kell.</td></tr>
<tr><td class="c">03</td><td>Az alkalmazás felülete még a régi zöldet (#0F5132) és a levél-ikont használja. Az átállás a <span class="mono" style="font-size:7.6pt">style.css</span> tíz változóját érinti.</td></tr>
<tr><td class="c">04</td><td>PNG- és ICO-export nincs a csomagban, csak SVG. Az app-ikon raszteres méreteit a build során kell előállítani.</td></tr>
</table><p class="g s" style="margin-top:4mm">What we do not know yet: trademark clearance, print proofs, and the app’s migration to the new tokens.</p></div></div>'''
page("07", "Fájlok és nyitott kérdések", "Files and open questions", "Ami kész, és ami még nem.", "What is done, and what is not yet.", fj)


# =================================================================== ÖSSZEÁLLÍTÁS
def build():
    css = CSS.replace("__GEIST__", b64(os.path.join(kit.FONTS, "Geist-latin-hu.woff2"))).replace("__MONO__", b64(os.path.join(kit.FONTS, "GeistMono-latin-hu.woff2")))
    n = len(PAGES)
    body = "\n".join(render(i + 1, n, p) for i, p in enumerate(PAGES))
    html = f'<!doctype html><html lang="hu"><head><meta charset="utf-8"><title>Kamara ESG – Márkakézikönyv 1.0</title><style>{css}</style></head><body>{body}</body></html>'
    out = os.path.join(ROOT, NAME + ".html")
    open(out, "w").write(html)
    print("oldalak:", n, "→", out)
    return out


def pdf(html):
    out = os.path.join(ROOT, NAME + ".pdf")
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={prof}",
                        f"--print-to-pdf={out}", "file://" + html], check=True, capture_output=True, timeout=180)
    return out


def shots(pdf_path):
    import fitz
    from PIL import Image
    d = os.path.join(ROOT, "_ellenorzes")
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        if f.startswith("oldal_"):
            os.remove(os.path.join(d, f))
    doc = fitz.open(pdf_path)
    ims = []
    for i, pg in enumerate(doc):
        p = os.path.join(d, f"oldal_{i + 1:02d}.png")
        pg.get_pixmap(dpi=144).save(p)
        ims.append(Image.open(p).convert("RGB"))
    cols, tw = 5, 640
    th = int(tw * ims[0].height / ims[0].width)
    rows = -(-len(ims) // cols)
    g = 16
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * g, rows * th + (rows + 1) * g), "#3A4042")
    for i, im in enumerate(ims):
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (g + (i % cols) * (tw + g), g + (i // cols) * (th + g)))
    sheet.save(os.path.join(d, "contact-sheet.png"))
    sheet.save(os.path.join(ROOT, "contact-sheet.png"))
    print("PDF-oldalak:", len(ims))


if __name__ == "__main__":
    h = build()
    if "--pdf" in sys.argv or "--shots" in sys.argv:
        p = pdf(h)
        if "--shots" in sys.argv:
            shots(p)
