# -*- coding: utf-8 -*-
"""Independent oracle for the 04_like fixture: applies modszertan.md by hand to the ground-truth
document contents (04_like_truth.json) and writes 04_like_expected.json + 04_like_answers.json.
Does NOT use the Lábnyom engine."""
import json, os, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
T = json.load(open(os.path.join(HERE, '04_like_truth.json')))
Y0, Y1 = dt.date(2025, 1, 1), dt.date(2025, 12, 31)
D = lambda s: dt.date(*map(int, s.split('-')))

def in_year_share(a, b):
    a, b = D(a), D(b)
    tot = (b - a).days + 1
    lo, hi = max(a, Y0), min(b, Y1)
    return max(0, (hi - lo).days + 1) / tot

# factors (emisszios_tenyezok_verseny_konvencio.json)
EF = dict(el=0.23, gas=0.202, dh=0.18, diesel=2.66, petrol=2.31, lpg_l=1.61, lpg_kg=2.94)
KWH = dict(diesel=10.0, petrol=9.1, lpg_l=6.9, lpg_kg=12.8)

# --- E01 electricity: invoices + missing July reconstructed from meter readings, Dec pro-rated
el = T['villamos']
pres = {r['month']: r for r in el if r['present']}
e01 = 0.0; green = 0.0
for m in range(1, 13):
    if m in pres:
        r = pres[m]; q = r['kwh'] * in_year_share(r['start'], r['end'])
    else:  # missing: next invoice opening - previous invoice closing
        q = pres[m + 1]['open'] - pres[m - 1]['close']
    e01 += q
    if m >= 4:  # green contract (GO) from 2025-04-01 (invoices Apr..Dec + owner answer)
        green += q
# --- E02 solar self-consumption
e02 = sum(r[3] for r in T['napelem'])
# --- E03 gas: MJ -> kWh /3.6; m3-only -> m3*hv/3.6; Nov replaced by corrective; 2024-12 excluded
gas_kwh = 0.0
for r in T['foldgaz']:
    sh = in_year_share(r['start'], r['end'])
    if sh == 0: continue
    if r['month'] == 11:
        mj = T['foldgaz_helyesbito']['mj']
    elif r['mj'] is not None:
        mj = r['mj']
    else:
        mj = r['m3'] * r['hv']
    gas_kwh += mj / 3.6 * sh
# --- E04 district heat GJ * 277.78, Jan pro-rated
dh_kwh = sum(r['gj'] * 277.78 * in_year_share(r['start'], r['end']) for r in T['tavho'])
# --- fuels from card statements (only 2025-dated rows; non-fuel excluded)
dl = pl = ll = 0.0
for m, rows in T['uzemanyag'].items():
    for r in rows:
        if not r['date'].startswith('2025'): continue
        if r['product'] == 'Gázolaj': dl += r['qty']
        elif r['product'] == 'Benzin 95': pl += r['qty']
        elif r['product'] == 'Autógáz (LPG)': ll += r['qty']
pb_kg = sum(q['bottles'] for q in T['pb']) * 11.5   # deposit bottles are not gas
e05 = dl * KWH['diesel']; e06 = pl * KWH['petrol']; e07 = ll * KWH['lpg_l'] + pb_kg * KWH['lpg_kg']

E = {}
E['E01'] = e01 / 1000; E['E02'] = e02 / 1000; E['E03'] = gas_kwh / 1000; E['E04'] = dh_kwh / 1000
E['E05'] = e05 / 1000; E['E06'] = e06 / 1000; E['E07'] = e07 / 1000
E['E08'] = sum(E[k] for k in ['E01', 'E02', 'E03', 'E04', 'E05', 'E06', 'E07'])
E['E09'] = (e02 + green) / 1000
E['E10'] = E['E08'] - E['E09']
E['E11'] = E['E09'] / E['E08'] * 100
g1 = (gas_kwh * EF['gas'] + dl * EF['diesel'] + pl * EF['petrol'] + ll * EF['lpg_l'] + pb_kg * EF['lpg_kg']) / 1000
g2 = (e01 * EF['el'] + dh_kwh * EF['dh']) / 1000   # location-based: GO does not reduce
E['G01'] = g1; E['G02'] = g2; E['G03'] = g1 + g2
E['G04'] = (g1 + g2) / T['ceg']['netto_arbevetel_mft']
E['T01'] = T['ceg']['telephelyek'][0]['osszterulet_m2']; E['T02'] = T['ceg']['telephelyek'][0]['burkolt_beepitett_terulet_m2']
E['T03'] = False
E['V01'] = round(sum(r['m3'] * in_year_share(r['start'], r['end']) for r in T['viz']))
# --- waste
H = dict(tot=0, haz=0, rec=0, r1=0, d=0)
for r in T['hulladek']:
    t = r[5] if r[6] == 't' else r[5] / 1000
    H['tot'] += t
    if r[2].strip().endswith('*'): H['haz'] += t
    code = r[8]
    if code == 'R1': H['r1'] += t
    elif code.startswith('R') and 2 <= int(code[1:]) <= 11: H['rec'] += t
    elif code.startswith('D'): H['d'] += t
E['H01'] = H['tot']; E['H02'] = H['haz']; E['H03'] = H['tot'] - H['haz']; E['H04'] = H['rec']; E['H05'] = H['r1']; E['H06'] = H['d']
E['H07'] = H['rec'] / H['tot'] * 100
# --- HR
emps = T['hr']['emps']
ye = [e for e in emps if not e[5] or D(e[5]) >= Y1]          # employed on 2025-12-31
opening = [e for e in emps if D(e[4]) <= Y0 and (not e[5] or D(e[5]) >= Y0)]
leavers = [e for e in emps if e[5] and Y0 <= D(e[5]) <= Y1 and D(e[5]) < Y1]
men = [e for e in ye if e[1] == 'férfi']; women = [e for e in ye if e[1] == 'nő']
E['M01'] = len(ye); E['M02'] = len(men); E['M03'] = len(women); E['M04'] = len(women) / len(ye) * 100
E['M05'] = sum(e[6] == 'határozatlan' for e in ye); E['M06'] = sum(e[6] == 'határozott' for e in ye)
E['M07'] = sum(e[7] >= 40 for e in ye); E['M08'] = sum(e[7] < 40 for e in ye)
E['M09'] = len(leavers); E['M10'] = len(leavers) / ((len(opening) + len(ye)) / 2) * 100
acc = [a for a in T['balesetek'] if a[3] >= 1]
E['S01'] = len(acc); E['S02'] = sum(a[4] == 'igen' for a in acc); E['S03'] = sum(T['hr']['hours'])
E['S04'] = E['S01'] / E['S03'] * 1_000_000
below = [e[0] for e in ye if e[8] < 290800 * e[7] / 40]
E['J01'] = len(below) == 0
hr_ = lambda e: e[8] / (e[7] * 52 / 12)
mh = sum(map(hr_, men)) / len(men); wh = sum(map(hr_, women)) / len(women)
E['J02'] = (mh - wh) / mh * 100
E['J03'] = sum(e[10] == 'igen' for e in ye) / len(ye) * 100
E['J04'] = sum(e[9] for e in men) / len(men); E['J05'] = sum(e[9] for e in women) / len(women); E['J06'] = sum(e[9] for e in ye) / len(ye)
ans = {"P01": True, "P02": False, "P03": True, "P04": True, "P05": False, "P06": True, "C01": 0, "C02": 0, "T03": False}
E.update({k: ans[k] for k in ['C01', 'C02', 'P01', 'P02', 'P03', 'P04', 'P05', 'P06']})

order = ['E01','E02','E03','E04','E05','E06','E07','E08','E09','E10','E11','G01','G02','G03','G04','T01','T02','T03','V01',
         'H01','H02','H03','H04','H05','H06','H07','M01','M02','M03','M04','M05','M06','M07','M08','M09','M10','S01','S02','S03','S04',
         'J01','J02','J03','J04','J05','J06','C01','C02','P01','P02','P03','P04','P05','P06']
an = sorted(['HIANYZO_SZAMLA', 'HELYESBITO_SZAMLA', 'IDOSZAK_ATNYULIK', 'KIUGRO_ERTEK', 'SZKENNELT_DOKUMENTUM', 'NEM_UZEMANYAG_TETEL',
             'FLOTTA_VALTOZAS', 'MERTEKEGYSEG_MJ', 'MERTEKEGYSEG_GJ', 'MERTEKEGYSEG_TONNA', 'MERTEKEGYSEG_DARAB_KG', 'MINIMALBER_ALATT'])
out = {"formatum": "MKIK-ESG-2026", "ceg": "04", "ertekek": {k: E[k] for k in order}, "anomaliak": an,
       "_megjegyzes": "04_like STRESSZTESZT – oracle_04_like.py számolta modszertan.md alapján; nem a valódi rejtett cég.",
       "_debug": {"el_kwh": e01, "green_kwh": green, "gas_kwh": gas_kwh, "dh_kwh": dh_kwh, "diesel_l": dl, "petrol_l": pl,
                  "lpg_l": ll, "pb_kg": pb_kg, "below_min": below, "opening": len(opening)}}
json.dump(out, open(os.path.join(HERE, '04_like_expected.json'), 'w'), ensure_ascii=False, indent=2)
json.dump(ans, open(os.path.join(HERE, '04_like_answers.json'), 'w'), ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
