# -*- coding: utf-8 -*-
"""Generates the 04_like stress-test company (PapírPont Nyomda Kft. look-alike).
Writes documents into 04_like/ and the ground-truth document contents into 04_like_truth.json
(used by oracle_04_like.py). Run with a python that has reportlab, openpyxl, pillow, numpy."""
import os, json, random, math, datetime as dt
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import openpyxl
from openpyxl.styles import Font
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '04_like')
FONTDIR = '/Users/patrik/Library/Python/3.9/lib/python/site-packages/matplotlib/mpl-data/fonts/ttf/'
pdfmetrics.registerFont(TTFont('DejaVuSans', FONTDIR + 'DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('DejaVuSans-Bold', FONTDIR + 'DejaVuSans-Bold.ttf'))
R = random.Random(404)

CEG = 'PapírPont Nyomda Kft.'
CIM = '2600 Vác, Nyomdász utca 3.'
ADO = '99412088-2-13'
HDR = 'FIKTÍV MINTAADAT – MKIK AI HACKATON – NEM VALÓS DOKUMENTUM'
FTR = 'FIKTÍV MINTAADAT – MKIK AI HACKATON – nem valós dokumentum, kizárólag oktatási/verseny célra.'
TRUTH = {}

def hu(x, dec=0):
    """Hungarian number: space thousands sep, comma decimals."""
    neg = x < 0
    x = abs(x)
    s = f'{x:.{dec}f}'
    ip, _, fp = s.partition('.')
    g = []
    while len(ip) > 3:
        g.insert(0, ip[-3:]); ip = ip[:-3]
    g.insert(0, ip)
    out = ' '.join(g) + (',' + fp if dec else '')
    return ('-' if neg else '') + out

def d(s):
    return dt.date(*map(int, s.split('-')))

def hd(s):
    y, m, dd = s.split('-'); return f'{y}.{m}.{dd}.'

# ---------------------------------------------------------------- PDF helpers
H = 841.8898
class Page:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.c = canvas.Canvas(path, pagesize=(595.2756, H))
        self.c.setAuthor('MKIK AI hackaton – fiktív adat')
        self.c.setTitle(os.path.basename(path))
        self.page = 1
        self.head()
    def t(self, x, ytop, s, size=8.3, bold=False):
        self.c.setFont('DejaVuSans-Bold' if bold else 'DejaVuSans', size)
        self.c.drawString(x, H - ytop - size * 0.76, s)
    def head(self):
        self.c.setFont('DejaVuSans-Bold', 8)
        self.c.drawCentredString(297.6, H - 16.6 - 6.1, HDR)
    def foot(self, wide=False):
        self.t(42.5, 811.1, FTR, 7)
        self.c.setFont('DejaVuSans', 7)
        self.c.drawRightString(552.8 if not wide else 556, H - 811.1 - 5.3, f'{self.page}. oldal')
    def newpage(self):
        self.foot(); self.c.showPage(); self.page += 1; self.head()
    def save(self):
        self.foot(); self.c.save()

def issuer(p, name, addr, ado=None):
    p.t(51.35, 47.9, name, 9.3, True)
    p.t(51.35, 60.4, addr, 9.3)
    if ado: p.t(51.35, 72.9, f'Adószám: {ado} (fiktív)', 9.3)

def invoice(path, issuer_lines, title, fields, items, totals):
    """fields: list of (label, value or [values]); items: list of (tetel, menny, egysegar, netto)"""
    p = Page(path)
    issuer(p, *issuer_lines)
    p.t(51.35, 99.3, title, 15, True)
    y = 124.7
    for lab, val in fields:
        vals = val if isinstance(val, list) else [val]
        p.t(52.6, y, lab)
        for i, v in enumerate(vals):
            p.t(208.5, y + i * 10.5, v)
        y += 14.5 + 10.5 * (len(vals) - 1)
    y += 26
    p.t(51.2, y, 'Tétel'); p.t(249.6, y, 'Mennyiség'); p.t(340.3, y, 'Egységár (nettó)'); p.t(448.0, y, 'Nettó összeg (Ft)')
    for tet, me, ea, no in items:
        y += 14.5
        tl = tet if isinstance(tet, tuple) else (tet,)
        p.t(51.2, y, tl[0]); p.t(249.6, y, me); p.t(340.3, y, ea); p.t(448.0, y, no)
        for extra in tl[1:]:
            y += 10.5; p.t(51.2, y, extra)
    for lab, v in totals:
        y += 14.5
        p.t(340.3, y, lab); p.t(448.0, y, v)
    p.save()

def tot(netto):
    afa = round(netto * 0.27)
    return [('Nettó összesen', hu(netto)), ('ÁFA 27%', hu(afa)), ('Fizetendő bruttó', hu(netto + afa))]

VEVO = [CEG, CIM, f'Adószám: {ADO}']

def days(a, b):
    return (d(b) - d(a)).days + 1

# ================================================================ VILLAMOS ENERGIA
EL_ISS = ('Duna-Tisza Minta Energia Zrt.', '1095 Budapest, Mintakapu u. 1.', '99999626-2-41')
el_cons = {1: 13420, 2: 12980, 3: 13655, 4: 12870, 5: 13110, 6: 12640, 7: 12205, 8: 11930,
           9: 13275, 10: 31480, 11: 13960}
EL_DEC = ('2025-12-01', '2026-01-15', 20490)  # straddling year end
meter = 1284350
el_tr = []
for m in range(1, 13):
    if m < 12:
        a = f'2025-{m:02d}-01'
        b = (dt.date(2025, m + 1, 1) - dt.timedelta(days=1)).isoformat()
        q = el_cons[m]
    else:
        a, b, q = EL_DEC
    rec = dict(month=m, start=a, end=b, kwh=q, open=meter, close=meter + q,
               green=(m >= 4), present=(m != 7))
    meter += q
    el_tr.append(rec)
    if not rec['present']:
        continue
    fields = [('Számla sorszáma', f'DTM-2025-{m:02d}04017'),
              ('Számla kelte', hd((d(b) + dt.timedelta(days=6)).isoformat())),
              ('Fizetési határidő', hd((d(b) + dt.timedelta(days=21)).isoformat())),
              ('Vevő', VEVO), ('Felhasználási hely', CIM),
              ('POD azonosító', 'HU000130F11-S7360412088'), ('Mérő gyári száma', '51873390'),
              ('Termék', 'ZöldÁram Üzleti (100% megújuló)' if rec['green'] else 'Üzleti Univerzál (hálózati mix)'),
              ('Származási garancia', 'A vételezett mennyiség 100%-a megújuló forrásból, származási' if rec['green'] else 'nincs'),
              ]
    if rec['green']:
        fields[-1] = ('Származási garancia', ['A vételezett mennyiség 100%-a megújuló forrásból,', 'származási garanciával (GO) igazolt'])
    fields += [('Elszámolási időszak', f'{hd(a)} – {hd(b)}'),
               ('Nyitó mérőállás', f'{hu(rec["open"])} kWh'), ('Záró mérőállás', f'{hu(rec["close"])} kWh'),
               ('Elszámolt fogyasztás', f'{hu(q)} kWh')]
    pr = [(51.80 if rec['green'] else 48.60), 21.35, 3.12]
    nets = [round(q * x) for x in pr]
    items = [('Villamos energia díj' + (' (zöld)' if rec['green'] else ''), f'{hu(q)} kWh', f'{hu(pr[0],2)} Ft/kWh', hu(nets[0])),
             ('Rendszerhasználati díjak', f'{hu(q)} kWh', f'{hu(pr[1],2)} Ft/kWh', hu(nets[1])),
             (('Pénzeszközök (KÁT, szénipari,', 'kedvezményes)'), f'{hu(q)} kWh', f'{hu(pr[2],2)} Ft/kWh', hu(nets[2]))]
    invoice(f'{OUT}/szamlak/villamos_energia/2025-{m:02d}_villamos_energia_szamla.pdf', EL_ISS,
            'Villamosenergia-számla', fields, items, tot(sum(nets)))
TRUTH['villamos'] = el_tr

# ================================================================ FÖLDGÁZ (MJ)
GAS_ISS = ('Mátra Minta Földgázkereskedő Zrt.', '3200 Gyöngyös, Gázmező u. 4.', '99999431-2-10')
gas_m3 = {0: 4810, 1: 5520, 2: 5040, 3: 4205, 4: 2890, 5: 1890, 6: 1512, 7: 1388, 8: 1455, 9: 2110, 10: 3470, 11: 4760, 12: 5180}
gas_hv = {0: 34.18, 1: 34.21, 2: 34.07, 3: 34.12, 4: 33.96, 5: 34.02, 6: 34.08, 7: 33.97, 8: 34.15, 9: 34.11, 10: 34.25, 11: 34.19, 12: 34.30}
M3ONLY = {6, 7, 8}
NOV_CORR_M3 = 4105  # corrected Nov m3 (original reading error)
gmeter = 381240
gas_tr = []
for m in range(0, 13):
    if m == 0:
        a, b = '2024-12-01', '2024-12-31'; yr = 2024; mm = 12
    else:
        a = f'2025-{m:02d}-01'; b = (dt.date(2025 + (m == 12), (m % 12) + 1, 1) - dt.timedelta(days=1)).isoformat(); yr = 2025; mm = m
    m3 = gas_m3[m]; hv = gas_hv[m]
    mj = round(m3 * hv)
    rec = dict(month=m, start=a, end=b, m3=m3, hv=hv, mj=(None if m in M3ONLY else mj),
               open=gmeter, close=gmeter + m3)
    gmeter += m3 if m != 11 else NOV_CORR_M3
    fields = [('Számla sorszáma', f'MMF-{yr}-{mm:02d}55120'),
              ('Számla kelte', hd((d(b) + dt.timedelta(days=8)).isoformat())),
              ('Fizetési határidő', hd((d(b) + dt.timedelta(days=23)).isoformat())),
              ('Vevő', VEVO), ('Felhasználási hely', CIM + ' (nyomdaüzem, szárítók)'),
              ('Elszámolási időszak', f'{hd(a)} – {hd(b)}'),
              ('Nyitó mérőállás', f'{hu(rec["open"])} m³'), ('Záró mérőállás', f'{hu(rec["close"])} m³'),
              ('Elfogyasztott gázmennyiség', f'{hu(m3)} m³'),
              ('Elszámolási hőérték', f'{hu(hv,2)} MJ/m³')]
    if rec['mj'] is not None:
        fields.append(('Elszámolt energia', f'{hu(mj)} MJ'))
        items = [('Földgáz energiadíj', f'{hu(mj)} MJ', '6,15 Ft/MJ', hu(round(mj * 6.15))),
                 ('Rendszerhasználati díj', f'{hu(mj)} MJ', '1,12 Ft/MJ', hu(round(mj * 1.12)))]
        net = round(mj * 6.15) + round(mj * 1.12)
    else:
        items = [('Földgáz energiadíj', f'{hu(m3)} m³', '209,40 Ft/m³', hu(round(m3 * 209.40))),
                 ('Rendszerhasználati díj', f'{hu(m3)} m³', '38,20 Ft/m³', hu(round(m3 * 38.20)))]
        net = round(m3 * 209.40) + round(m3 * 38.20)
    fname = f'{yr}-{mm:02d}_foldgaz_szamla.pdf'
    invoice(f'{OUT}/szamlak/foldgaz/{fname}', GAS_ISS, 'Földgázszámla', fields, items, tot(net))
    rec['file'] = fname
    gas_tr.append(rec)
# corrective invoice for November
o = gas_tr[11]
cm3 = NOV_CORR_M3; cmj = round(cm3 * o['hv'])
corr = dict(month=11, m3=cm3, mj=cmj, orig_m3=o['m3'], orig_mj=o['mj'])
dm3 = cm3 - o['m3']; dmj = cmj - o['mj']
fields = [('Számla sorszáma', 'MMF-2025-H1155120'), ('Számla kelte', '2026.01.09.'), ('Fizetési határidő', '2026.01.24.'),
          ('Vevő', VEVO), ('Helyesbített számla', 'MMF-2025-1155120'),
          ('Helyesbítés oka', ['Téves mérőállás-rögzítés (leolvasási hiba). A helyes záró mérőállás:', f'{hu(o["open"] + cm3)} m³.']),
          ('Felhasználási hely', CIM + ' (nyomdaüzem, szárítók)'),
          ('Elszámolási időszak', f'{hd(o["start"])} – {hd(o["end"])}'),
          ('Elszámolási hőérték', f'{hu(o["hv"],2)} MJ/m³'),
          ('Eredetileg elszámolt', f'{hu(o["m3"])} m³ / {hu(o["mj"])} MJ'),
          ('Helyes mennyiség', f'{hu(cm3)} m³ / {hu(cmj)} MJ'),
          ('Különbözet', f'−{hu(-dm3)} m³ / −{hu(-dmj)} MJ')]
items = [('Földgáz energiadíj – helyesbítés', f'{hu(dmj)} MJ', '6,15 Ft/MJ', hu(round(dmj * 6.15))),
         ('Rendszerhasználati díj – helyesbítés', f'{hu(dmj)} MJ', '1,12 Ft/MJ', hu(round(dmj * 1.12)))]
invoice(f'{OUT}/szamlak/foldgaz/2025-11_foldgaz_HELYESBITO_szamla.pdf', GAS_ISS, 'Helyesbítő számla (földgáz)', fields, items,
        tot(round(dmj * 6.15) + round(dmj * 1.12)))
TRUTH['foldgaz'] = gas_tr
TRUTH['foldgaz_helyesbito'] = corr

# ================================================================ TÁVHŐ (GJ)
TH_ISS = ('Váci Minta Távhőszolgáltató Kft.', '2600 Vác, Hőközpont u. 2.', '99999358-2-13')
th_gj = {1: 52.4, 2: 41.8, 3: 33.6, 4: 18.2, 5: 4.1, 6: 2.3, 7: 2.1, 8: 2.2, 9: 3.9, 10: 21.7, 11: 36.5, 12: 44.9}
hmeter = 2318.6
th_tr = []
for m in range(1, 13):
    a = '2024-12-16' if m == 1 else f'2025-{m:02d}-01'
    b = (dt.date(2025 + (m == 12), (m % 12) + 1, 1) - dt.timedelta(days=1)).isoformat()
    gj = th_gj[m]
    rec = dict(month=m, start=a, end=b, gj=gj, open=round(hmeter, 1), close=round(hmeter + gj, 1))
    hmeter += gj
    th_tr.append(rec)
    fields = [('Számla sorszáma', f'VMT-2025-{m:02d}0388'),
              ('Számla kelte', hd((d(b) + dt.timedelta(days=5)).isoformat())),
              ('Fizetési határidő', hd((d(b) + dt.timedelta(days=20)).isoformat())),
              ('Vevő', VEVO), ('Felhasználási hely', CIM + ' (irodaépület, hőközpont H-12)'),
              ('Hőmennyiségmérő gyári száma', 'HM-77412'),
              ('Elszámolási időszak', f'{hd(a)} – {hd(b)}'),
              ('Hőmennyiségmérő nyitó állása', f'{hu(rec["open"],1)} GJ'),
              ('Hőmennyiségmérő záró állása', f'{hu(rec["close"],1)} GJ'),
              ('Elszámolt hőmennyiség', f'{hu(gj,1)} GJ'),
              ('Légtérfogat (alapdíj alapja)', '2 450 lm³')]
    items = [('Hődíj (fűtés + HMV)', f'{hu(gj,1)} GJ', '9 850,00 Ft/GJ', hu(round(gj * 9850))),
             ('Alapdíj (havi)', '2 450 lm³', '61,20 Ft/lm³', hu(round(2450 * 61.2)))]
    invoice(f'{OUT}/szamlak/tavho/2025-{m:02d}_tavho_szamla.pdf', TH_ISS, 'Távhőszolgáltatási számla', fields, items,
            tot(round(gj * 9850) + round(2450 * 61.2)))
TRUTH['tavho'] = th_tr

# ================================================================ VÍZ (quarterly)
W_ISS = ('Dunakanyar Minta Víziközmű Kft.', '2600 Vác, Kútfő u. 11.', '99999277-2-13')
w = {1: 182, 2: 205, 3: 231, 4: 176}
wm = 10422
w_tr = []
for qn in range(1, 5):
    a = f'2025-{3*qn-2:02d}-01'; b = (dt.date(2025 + (qn == 4), (3 * qn) % 12 + 1, 1) - dt.timedelta(days=1)).isoformat()
    rec = dict(q=qn, start=a, end=b, m3=w[qn], open=wm, close=wm + w[qn]); wm += w[qn]; w_tr.append(rec)
    fields = [('Számla sorszáma', f'DMV-2025-{qn:02d}00412'),
              ('Számla kelte', hd((d(b) + dt.timedelta(days=10)).isoformat())),
              ('Fizetési határidő', hd((d(b) + dt.timedelta(days=25)).isoformat())),
              ('Vevő', VEVO), ('Felhasználási hely', CIM), ('Elszámolási időszak', f'{hd(a)} – {hd(b)}'),
              ('Nyitó mérőállás', f'{hu(rec["open"])} m³'), ('Záró mérőállás', f'{hu(rec["close"])} m³'),
              ('Vízfogyasztás', f'{hu(w[qn])} m³'), ('Csatornahasználat', f'{hu(w[qn])} m³')]
    items = [('Ivóvíz díj', f'{hu(w[qn])} m³', '412,00 Ft/m³', hu(round(w[qn] * 412))),
             ('Csatornadíj', f'{hu(w[qn])} m³', '498,50 Ft/m³', hu(round(w[qn] * 498.5)))]
    invoice(f'{OUT}/szamlak/viz/2025-Q{qn}_viz_csatorna_szamla.pdf', W_ISS, 'Víz- és csatornaszolgáltatási számla',
            fields, items, tot(round(w[qn] * 412) + round(w[qn] * 498.5)))
TRUTH['viz'] = w_tr

# ================================================================ PB-GÁZ PALACK (quarterly)
PB_ISS = ('PB-Minta Palackforgalmazó Bt.', '8000 Székesfehérvár, Palack u. 9.', '99999782-2-41')
pb = {1: (18, 0), 2: (15, 2), 3: (14, 0), 4: (17, 0)}
pb_tr = []
for qn in range(1, 5):
    a = f'2025-{3*qn-2:02d}-01'; b = (dt.date(2025 + (qn == 4), (3 * qn) % 12 + 1, 1) - dt.timedelta(days=1)).isoformat()
    n, betet = pb[qn]
    pb_tr.append(dict(q=qn, bottles=n, deposit_bottles=betet))
    items = [('Targoncagáz palack 11,5 kg (töltetcsere)', f'{n} db', '9 850,00 Ft/db', hu(n * 9850))]
    net = n * 9850
    if betet:
        items.append(('Palackbetét (kaució, új palack)', f'{betet} db', '14 500,00 Ft/db', hu(betet * 14500))); net += betet * 14500
    items.append(('Kiszállítási díj', '1 alkalom', '6 500,00 Ft/alkalom', '6 500')); net += 6500
    fields = [('Számla sorszáma', f'PBM-2025-{qn:02d}812'), ('Számla kelte', hd((d(b) - dt.timedelta(days=3)).isoformat())),
              ('Fizetési határidő', hd((d(b) + dt.timedelta(days=12)).isoformat())),
              ('Vevő', VEVO), ('Teljesítési időszak', f'{hd(a)} – {hd(b)}'), ('Felhasználás', 'Targonca-üzemanyag (Jungheinrich TFG 316)')]
    invoice(f'{OUT}/szamlak/pb_gaz_targonca/2025-Q{qn}_pb_gaz_palack_szamla.pdf', PB_ISS, 'Számla – PB-gáz palackcsere',
            fields, items, tot(net))
TRUTH['pb'] = pb_tr

# ================================================================ ÜZEMANYAG
STATIONS = ['Vác, Szent László út', 'M2 Sződliget pihenő', 'Budapest, Váci út', 'Gödöllő, Dózsa György út',
            'Dunakeszi, Fóti út', 'M0 Gyál pihenő', 'Szentendre, Dózsa Gy. út', 'Veresegyház, Szadai út']
HONAP = ['január', 'február', 'március', 'április', 'május', 'június', 'július', 'augusztus', 'szeptember', 'október', 'november', 'december']
fuel_rows = {}
for m in range(1, 13):
    rows = []
    ndays = (dt.date(2025 + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
    def add(plate, prod, unit, lo, hi, price_lo, price_hi, cnt):
        for _ in range(cnt):
            day = R.randint(1, ndays)
            q = round(R.uniform(lo, hi), 2) if unit == 'l' else float(R.choice([1, 1, 2]))
            p = round(R.uniform(price_lo, price_hi), 2)
            rows.append(dict(date=f'2025-{m:02d}-{day:02d}', station=R.choice(STATIONS), plate=plate, product=prod,
                             qty=q, unit=unit, price=p, total=round(q * p)))
    add('MNT-401', 'Gázolaj', 'l', 48, 72, 590, 628, 5)
    if m <= 5: add('MNT-402', 'Gázolaj', 'l', 35, 52, 590, 628, 3)
    if m >= 6: add('MNT-404', 'Gázolaj', 'l', 45, 66, 590, 628, 4 if m > 6 else 2)
    add('MNT-403', 'Benzin 95', 'l', 30, 45, 578, 615, 3)
    add('MNT-405', 'Benzin 95', 'l', 25, 40, 578, 615, 1)
    add('MNT-405', 'Autógáz (LPG)', 'l', 32, 48, 318, 342, 3)
    add('MNT-401', 'AdBlue', 'l', 8, 15, 189, 189, 1)
    if m in (1, 4, 9, 11): add('MNT-403', 'Autómosó – prémium program', 'db', 0, 0, 4990, 4990, 1)
    if m in (1, 2, 9, 12): add('MNT-405', 'Téli ablakmosó folyadék 4l', 'db', 0, 0, 2390, 2390, 1)
    if m in (3, 9): add('MNT-401', 'Bolti tétel (kávé, snack)', 'db', 0, 0, 1290, 1290, 1)
    for r in rows:
        if r['unit'] == 'db':
            r['price'] = {'Autómosó – prémium program': 4990.0, 'Téli ablakmosó folyadék 4l': 2390.0, 'Bolti tétel (kávé, snack)': 1290.0}[r['product']]
            r['total'] = round(r['qty'] * r['price'])
        if r['product'] == 'AdBlue': r['price'] = 189.0; r['total'] = round(r['qty'] * 189)
    # new vehicle MNT-404 only from 2025-06-10
    for r in rows:
        if r['plate'] == 'MNT-404' and r['date'] < '2025-06-10':
            r['date'] = f'2025-06-{R.randint(10, 30):02d}'
    if m == 1:  # late-booked previous-year transaction on the January statement
        rows.append(dict(date='2024-12-31', station='Vác, Szent László út', plate='MNT-401', product='Gázolaj',
                         qty=61.37, unit='l', price=601.90, total=round(61.37 * 601.90)))
    rows.sort(key=lambda r: (r['date'], r['station'], r['plate'], r['product'] != 'AdBlue'))
    fuel_rows[m] = rows
TRUTH['uzemanyag'] = fuel_rows

FUEL_ISS = ('FlottaMinta Kártya Kft.', '2040 Budaörs, Kártyás u. 5.')
COLS = [44.1, 103.6, 228.4, 285.0, 392.8, 449.5, 500.5]
WRAP = {'Autómosó – prémium program': ('Autómosó – prémium', 'program'), 'Téli ablakmosó folyadék 4l': ('Téli ablakmosó folyadék', '4l')}

def fuel_pdf(m):
    rows = fuel_rows[m]
    p = Page(f'{OUT}/szamlak/uzemanyag/2025-{m:02d}_uzemanyagkartya_kivonat.pdf')
    issuer(p, *FUEL_ISS)
    p.t(51.35, 84.0, f'Üzemanyagkártya havi tranzakciós kivonat – 2025. {HONAP[m-1]}', 15, True)
    p.t(52.6, 109.3, 'Ügyfél'); p.t(180.2, 109.3, f'{CEG}, {CIM}')
    p.t(52.6, 123.8, 'Kivonat száma'); p.t(180.2, 123.8, f'FMK-K-2025{m:02d}-04')
    p.t(52.6, 138.3, 'Tranzakciók száma'); p.t(180.2, 138.3, str(len(rows)))
    def th(y):
        for x, s in zip(COLS, ['Dátum', 'Kút', 'Rendszám', 'Termék', 'Menny.', 'Egységár', 'Összeg']): p.t(x, y, s)
        p.t(COLS[5], y + 10.5, '(br.)'); p.t(COLS[6], y + 10.5, '(br.)')
    th(161.4); y = 186.4
    for r in rows:
        if y > 770:
            p.newpage(); th(66.0); y = 91.0
        prod = WRAP.get(r['product'], (r['product'], None))
        vals = [hd(r['date']), r['station'], r['plate'], prod[0], f'{hu(r["qty"],2)} {r["unit"]}', hu(r['price'], 2), hu(r['total'])]
        for x, s in zip(COLS, vals): p.t(x, y, s)
        if prod[1]:
            p.t(COLS[3], y + 10.5, prod[1]); y += 10.5
        y += 14.5
    y += 10
    p.t(51.35, y, f'Kivonat végösszege (bruttó): {hu(sum(r["total"] for r in rows))} Ft. A kivonat nem számla; a gyűjtőszámlát külön küldjük.')
    p.save()

for m in range(1, 13):
    if m != 9: fuel_pdf(m)

# ---- scanned September statement (JPG)
def fuel_jpg(m):
    rows = fuel_rows[m]
    W, Hh = 926, 1299
    img = Image.new('L', (W, Hh), 255)
    dr = ImageDraw.Draw(img)
    F = lambda s, b=False: ImageFont.truetype(FONTDIR + ('DejaVuSans-Bold.ttf' if b else 'DejaVuSans.ttf'), s)
    dr.text((W // 2, 32), HDR, font=F(11, True), fill=40, anchor='mm')
    dr.text((80, 80), FUEL_ISS[0], font=F(14, True), fill=20)
    dr.text((80, 100), FUEL_ISS[1], font=F(14), fill=20)
    dr.text((80, 130), f'Üzemanyagkártya havi tranzakciós kivonat – 2025.', font=F(23, True), fill=10)
    dr.text((80, 160), HONAP[m - 1], font=F(23, True), fill=10)
    y = 198
    for lab, val in [('Ügyfél', f'{CEG}, {CIM}'), ('Kivonat száma', f'FMK-K-2025{m:02d}-04'), ('Tranzakciók száma', str(len(rows)))]:
        dr.rectangle((78, y, 836, y + 22), outline=90)
        dr.line((272, y, 272, y + 22), fill=90)
        dr.text((84, y + 4), lab, font=F(13), fill=20); dr.text((278, y + 4), val, font=F(13), fill=20)
        y += 22
    cx = [70, 158, 350, 435, 600, 686, 764, 850]
    y += 10
    dr.rectangle((cx[0], y, cx[-1], y + 40), outline=90, fill=235)
    for x, s in zip(cx, ['Dátum', 'Kút', 'Rendszám', 'Termék', 'Menny.', 'Egységár\n(br.)', 'Összeg\n(br.)']):
        dr.multiline_text((x + 4, y + 4), s, font=F(13, True), fill=10, spacing=1)
    y += 40
    for r in rows:
        vals = [hd(r['date']), r['station'], r['plate'], r['product'].replace(' program', '').replace(' 4l', ''),
                f'{hu(r["qty"],2)} {r["unit"]}', hu(r['price'], 2), hu(r['total'])]
        dr.rectangle((cx[0], y, cx[-1], y + 22), outline=110)
        for x in cx[1:-1]: dr.line((x, y, x, y + 22), fill=110)
        for x, s in zip(cx, vals): dr.text((x + 4, y + 4), s, font=F(13), fill=15)
        y += 22
    y += 14
    dr.text((80, y), f'Kivonat végösszege (bruttó): {hu(sum(r["total"] for r in rows))} Ft. A kivonat nem számla;', font=F(13), fill=15)
    dr.text((80, y + 18), 'a gyűjtőszámlát külön küldjük.', font=F(13), fill=15)
    dr.text((80, 1250), FTR, font=F(10), fill=90)
    dr.text((820, 1245), '1. oldal', font=F(10), fill=90)
    img = img.rotate(-1.0, resample=Image.BICUBIC, expand=False, fillcolor=250)
    a = np.asarray(img).astype(np.float32)
    rs = np.random.RandomState(9)
    a += rs.normal(0, 9, a.shape)
    a[rs.rand(*a.shape) < 0.0015] = 60
    a = np.clip(a * 0.97 + 6, 0, 255).astype(np.uint8)
    img = Image.fromarray(a).filter(ImageFilter.GaussianBlur(0.45))
    img.save(f'{OUT}/szamlak/uzemanyag/2025-{m:02d}_uzemanyagkartya_kivonat_SZKENNELT_1.oldal.jpg', quality=72)
fuel_jpg(9)

# ================================================================ XLSX helpers
def xlsx(path, sheets, widths=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    for name, rows, hdr_row in sheets:
        ws = wb.create_sheet(name)
        for r in rows: ws.append([None if v == '' else v for v in r])
        if hdr_row is not None:
            for c in ws[hdr_row]: c.font = Font(bold=True)
        if widths and name in widths:
            for i, wdt in enumerate(widths[name]): ws.column_dimensions[chr(65 + i)].width = wdt
    wb.save(path)

FOOT = 'FIKTÍV MINTAADAT – MKIK AI HACKATON'
# ---- flotta
flotta = [['MNT-401', 'Ford Transit (kisteherautó)', 'gázolaj', 'saját', 2019],
          ['MNT-403', 'Suzuki Vitara (személyautó)', 'benzin', 'lízing', 2022],
          ['MNT-404', 'Toyota Proace (kisteherautó) – új, forgalomba helyezve 2025.06.10.', 'gázolaj', 'lízing', 2025],
          ['MNT-405', 'Dacia Duster ECO-G (személyautó)', 'benzin / LPG (autógáz)', 'saját', 2021],
          ['TARGONCA-1', 'Jungheinrich TFG 316 targonca', 'PB-gáz (palackos)', 'saját', 2014]]
xlsx(f'{OUT}/flotta/flottalista_2025.xlsx', [('Flotta', [[f'{CEG} – gépjármű- és gépflotta nyilvántartás (2025.12.31.)', '', '', '', ''], [''] * 5,
      ['Rendszám / azonosító', 'Típus', 'Üzemanyag', 'Tulajdonviszony', 'Gyártási év']] + flotta + [[''] * 5, [FOOT, '', '', '', '']], 3)],
     {'Flotta': [20, 40, 22, 16, 12]})

# ---- HR
emps = [
 ['E04001','férfi',1975,'ügyvezető','2008-03-01','','határozatlan',40,1050000,8,'nem'],
 ['E04002','nő',1982,'gyártásvezető','2012-06-15','','határozatlan',40,720000,16,'igen'],
 ['E04003','férfi',1979,'nyomdagép-mester','2010-09-01','','határozatlan',40,545000,24,'igen'],
 ['E04004','férfi',1988,'nyomdagép-mester','2015-02-10','','határozatlan',40,528000,24,'igen'],
 ['E04005','férfi',1991,'ofszetnyomó','2018-04-03','','határozatlan',40,462000,16,'igen'],
 ['E04006','férfi',1996,'ofszetnyomó','2021-08-23','','határozatlan',40,448000,8,'igen'],
 ['E04007','nő',1987,'digitális nyomdász','2016-11-07','','határozatlan',40,455000,16,'igen'],
 ['E04008','nő',1993,'digitális nyomdász','2022-03-14','','határozott',40,418000,4,'igen'],
 ['E04009','férfi',1984,'kötészeti gépkezelő','2013-05-20','','határozatlan',40,402000,8,'igen'],
 ['E04010','nő',1990,'kötészeti dolgozó','2019-10-01','','határozatlan',40,356000,0,'igen'],
 ['E04011','nő',1972,'kötészeti dolgozó','2005-01-17','','határozatlan',40,349000,4,'igen'],
 ['E04012','férfi',2002,'segédmunkás','2025-03-03','','határozott',40,289500,0,'nem'],
 ['E04013','nő',1995,'grafikus (prepress)','2020-06-01','','határozatlan',40,512000,40,'nem'],
 ['E04014','nő',1989,'árajánlat-készítő','2017-09-11','','határozatlan',30,318000,8,'nem'],
 ['E04015','nő',1968,'könyvelő','2009-02-02','','határozatlan',20,236000,4,'nem'],
 ['E04016','férfi',1998,'raktáros','2023-04-17','','határozatlan',40,335000,0,'nem'],
 ['E04017','férfi',1985,'gépkocsivezető','2025-06-09','','határozatlan',40,392000,4,'nem'],
 ['E04018','nő',2000,'ügyfélszolgálati munkatárs','2024-02-12','','határozatlan',30,228000,16,'nem'],
 ['E04019','férfi',1977,'karbantartó','2011-07-04','','határozatlan',40,498000,24,'igen'],
 ['E04020','nő',1999,'kötészeti dolgozó','2025-09-15','','határozott',20,152000,0,'igen'],
 ['E04021','férfi',1994,'ofszetnyomó','2019-05-06','2025-04-30','határozatlan',40,455000,8,'igen'],
 ['E04022','nő',2001,'kötészeti dolgozó','2024-09-02','2025-08-15','határozott',40,275000,0,'igen'],
 ['E04023','férfi',1990,'gépkocsivezető','2018-01-08','2025-05-31','határozatlan',40,385000,0,'nem'],
]
hours = [3012, 2874, 3105, 2968, 3051, 3020, 2688, 2702, 3166, 3240, 3118, 2795]
HRH = ['Törzsszám','Nem','Születési év','Munkakör','Belépés dátuma','Kilépés dátuma','Munkaszerződés','Heti munkaóra','Havi bruttó alapbér (Ft)','Képzési órák 2025','Kollektív szerződés hatálya alá tartozik']
xlsx(f'{OUT}/hr/berszamfejtesi_letszam_osszesito_2025.xlsx', [
    ('Munkavállalók', [[f'{CEG} – bérszámfejtési és létszám-összesítő, 2025 (anonimizált)'] + [''] * 10, [''] * 11, HRH] + emps + [[''] * 11, [FOOT] + [''] * 10], 3),
    ('Ledolgozott órák', [['Hónap', 'Ledolgozott órák összesen (munkaidő-nyilvántartás)']] + [[HONAP[i], hours[i]] for i in range(12)] + [['', ''], [FOOT, '']], None)],
    {'Munkavállalók': [11, 8, 12, 26, 14, 14, 15, 13, 20, 16, 30], 'Ledolgozott órák': [14, 48]})
TRUTH['hr'] = dict(emps=emps, hours=hours)

acc = [['2025-02-19','ofszetnyomó','Ujjsérülés a nyomóhenger tisztítása közben',9,'nem'],
       ['2025-05-07','kötészeti dolgozó','Csak elsősegély: papírél okozta kisebb vágás, munkaképtelenség nem volt (esemény, nem munkabaleset)',0,'nem'],
       ['2025-10-14','raktáros','Bokarándulás raklapmozgatás közben',1,'nem']]
xlsx(f'{OUT}/hr/munkabaleseti_nyilvantartas_2025.xlsx', [('Munkabalesetek', [[f'{CEG} – munkabaleseti nyilvántartás és eseménynapló, 2025', '', '', '', ''], [''] * 5,
     ['Dátum', 'Munkakör', 'Leírás', 'Munkaképtelenség (nap)', 'Halálos']] + acc + [[''] * 5, [FOOT, '', '', '', '']], 3)],
     {'Munkabalesetek': [12, 22, 70, 22, 10]})
TRUTH['balesetek'] = acc

# ---- hulladék (mixed kg / t)
ZK = 'ZöldKör Minta Hulladékkezelő Kft.'
waste = [
 ('2025-01-09','15 01 01','Papír és karton csomagolási hulladék','nem',2.846,'t','R3','anyagában hasznosítás (szerves)'),
 ('2025-01-21','20 03 01','Egyéb települési hulladék (vegyes)','nem',412,'kg','D1','lerakás'),
 ('2025-02-04','08 03 12*','Veszélyes anyagokat tartalmazó festékhulladék (nyomdafesték)','igen',186,'kg','R1','energetikai hasznosítás'),
 ('2025-02-18','15 02 02*','Veszélyes anyaggal szennyezett abszorbensek, törlőkendők','igen',143,'kg','R1','energetikai hasznosítás'),
 ('2025-03-06','15 01 01','Papír és karton csomagolási hulladék','nem',3.118,'t','R3','anyagában hasznosítás (szerves)'),
 ('2025-03-20','20 03 01','Egyéb települési hulladék (vegyes)','nem',398,'kg','D1','lerakás'),
 ('2025-04-11','08 03 17*','Veszélyes anyagokat tartalmazó nyomtatótoner-hulladék','igen',37,'kg','D10','égetés'),
 ('2025-04-24','08 03 18','Nyomtatótoner-hulladék, amely különbözik a 08 03 17-től','nem',52,'kg','R3','anyagában hasznosítás (szerves)'),
 ('2025-05-08','15 01 02','Műanyag csomagolási hulladék','nem',264,'kg','R3','anyagában hasznosítás (szerves)'),
 ('2025-05-22','20 03 01','Egyéb települési hulladék (vegyes)','nem',377,'kg','D1','lerakás'),
 ('2025-06-12','15 01 01','Papír és karton csomagolási hulladék','nem',2.574,'t','R3','anyagában hasznosítás (szerves)'),
 ('2025-06-26','09 01 04*','Fixálóoldatok (nyomóformakészítés)','igen',96,'kg','R4','anyagában hasznosítás (fém)'),
 ('2025-07-15','17 04 05','Vas és acél (leselejtezett hajtogatógép)','nem',1.42,'t','R4','anyagában hasznosítás (fém)'),
 ('2025-07-29','20 03 01','Egyéb települési hulladék (vegyes)','nem',365,'kg','D1','lerakás'),
 ('2025-08-19','15 01 10*','Veszélyes anyagok maradékait tartalmazó csomagolási hulladék','igen',121,'kg','D10','égetés'),
 ('2025-09-03','15 01 01','Papír és karton csomagolási hulladék','nem',2.902,'t','R3','anyagában hasznosítás (szerves)'),
 ('2025-09-23','20 03 01','Egyéb települési hulladék (vegyes)','nem',402,'kg','D1','lerakás'),
 ('2025-10-08','08 03 12*','Veszélyes anyagokat tartalmazó festékhulladék (nyomdafesték)','igen',204,'kg','R1','energetikai hasznosítás'),
 ('2025-10-21','20 01 21*','Fénycsövek és egyéb higanytartalmú hulladékok','igen',18,'kg','R4','anyagában hasznosítás (fém)'),
 ('2025-11-05','15 01 01','Papír és karton csomagolási hulladék','nem',3.377,'t','R3','anyagában hasznosítás (szerves)'),
 ('2025-11-25','20 03 01','Egyéb települési hulladék (vegyes)','nem',421,'kg','D1','lerakás'),
 ('2025-12-10','15 02 02*','Veszélyes anyaggal szennyezett abszorbensek, törlőkendők','igen',158,'kg','R1','energetikai hasznosítás'),
 ('2025-12-17','15 01 02','Műanyag csomagolási hulladék','nem',241,'kg','R3','anyagában hasznosítás (szerves)'),
]
wrows = [[f'ZKM-2025-04{i+1:04d}', w_[0], w_[1], w_[2], w_[3], w_[4], w_[5], ZK, w_[6], w_[7]] for i, w_ in enumerate(waste)]
xlsx(f'{OUT}/hulladek/hulladekatadasi_igazolasok_2025.xlsx', [('Szállítások', [[f'{CEG} – hulladékátadási igazolások összesítője, 2025 ({ZK})'] + [''] * 9, [''] * 10,
     ['Igazolás száma', 'Átadás dátuma', 'Hulladékkód (HAK)', 'Megnevezés', 'Veszélyes', 'Mennyiség', 'Mértékegység', 'Átvevő', 'Kezelési kód', 'Kezelés']] + wrows + [[''] * 10, [FOOT] + [''] * 9], 3)],
     {'Szállítások': [18, 14, 16, 50, 10, 11, 13, 32, 13, 32]})
TRUTH['hulladek'] = wrows

# ---- napelem
sol = [(1, 702, 96), (2, 1010, 143), (3, 1655, 262), (4, 2190, 371), (5, 2480, 452), (6, 2615, 488), (7, 2590, 512),
       (8, 2340, 431), (9, 1810, 298), (10, 1205, 167), (11, 690, 88), (12, 455, 51)]
solrows = [[HONAP[m - 1], p_, f_, p_ - f_] for m, p_, f_ in sol]
xlsx(f'{OUT}/egyeb/napelem_termeles_2025.xlsx', [('Havi termelés', [[f'{CEG} – 15 kWp tetőre szerelt napelemes rendszer, inverteres havi kimutatás 2025', '', '', ''], [''] * 4,
     ['Hónap', 'Megtermelt energia (kWh)', 'Hálózatba betáplált (kWh)', 'Helyben felhasznált (kWh)']] + solrows + [[''] * 4, [FOOT, '', '', '']], 3)],
     {'Havi termelés': [14, 26, 26, 26]})
TRUTH['napelem'] = solrows

# ---- cégadatok
ceg = {"cegnev": CEG, "szekhely": CIM, "adoszam": f"{ADO} (fiktív)", "jogi_forma": "Korlátolt felelősségű társaság",
       "alapitas_datuma": "2004-05-12", "fo_tevekenyseg_teaor08": "1812 – Egyéb nyomás", "orszag": "Magyarország",
       "targyev": 2025, "netto_arbevetel_mft": 368.4, "merlegfoosszeg_mft": 297.1,
       "telephelyek": [{"cim": CIM, "tipus": "székhely és telephely", "osszterulet_m2": 3400, "burkolt_beepitett_terulet_m2": 2650}],
       "megjegyzes": "Fiktív cég, kizárólag az MKIK AI hackaton céljára. (STRESSZTESZT-FIXTURE, nem a valódi rejtett cég!)"}
json.dump(ceg, open(f'{OUT}/00_cegadatok.json', 'w'), ensure_ascii=False, indent=2)
TRUTH['ceg'] = ceg
json.dump(TRUTH, open(os.path.join(HERE, '04_like_truth.json'), 'w'), ensure_ascii=False, indent=1)
print('ok')
