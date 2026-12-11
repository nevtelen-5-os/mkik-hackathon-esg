# 04_like – stress-test fixture ("PapírPont Nyomda Kft." look-alike)

**Not the real hidden company.** This is a made-up company that uses the same folder structure, labels, layout and number formatting as the sample companies. Its job is to exercise every rule in `modszertan.md` and all 12 anomaly codes.

| File | Contents |
|---|---|
| `04_like/` | the company folder (same structure as `mintacegek/0X_.../`) |
| `04_like_expected.json` | the correct answer in the referencia format (54 unrounded values + anomalies; `_debug` holds the intermediate sums) |
| `04_like_answers.json` | owner answers for P01..P06, C01, C02, T03 |
| `gen_04_like.py` | the document generator (it also writes `04_like_truth.json` = what is in each document) |
| `oracle_04_like.py` | the independent oracle (it applies modszertan.md by hand and does not use the engine) |

To regenerate, run `python gen_04_like.py`, using a Python that has reportlab, openpyxl, pillow and numpy. Then run `python3 oracle_04_like.py`.
To check an engine output, run `python3 ../../../csomag/MKIK_ESG_versenyzoi_csomag/kimeneti_formatum/ellenorzo.py out.json 04_like_expected.json`.
E01, E03 and E04 were cross-checked a second time by parsing the generated PDFs with `pdftotext`, and they matched.

## Planted traps and the rule that resolves each one

| # | Where | Trap | Correct handling (modszertan) | Effect if handled wrong |
|---|---|---|---|---|
| 1 | `villamos_energia/2025-12` | The period runs 2025.12.01 – **2026.01.15** (46 days). | Pro-rate by days, counting both ends inclusive: 20 490 × 31/46 = 13 808,48 kWh. **IDOSZAK_ATNYULIK** | +6 681 kWh |
| 2 | `villamos_energia/` | The **July invoice is missing**. | Rebuild it from meter readings: Aug opening − Jun closing = 12 205 kWh. **HIANYZO_SZAMLA** | −12 205 kWh |
| 3 | `villamos_energia/2025-10` | October is 31 480 kWh against about 13 000 kWh in other months, and the meter readings agree with it. | Flag it but count it as-is. **KIUGRO_ERTEK** | none (flag only) |
| 4 | `villamos_energia/2025-04..12` | "ZöldÁram … származási garanciával (GO) igazolt" applies from April. | E09 = solar self-use + GO kWh for Apr–Dec, including the rebuilt July and only the 2025 part of December (135 278,48 kWh). G02 is **not** reduced, because Scope 2 is location-based. | E09/E10/E11 |
| 5 | `foldgaz/` | Billed in **MJ**, with no kWh shown. | kWh = MJ / 3,6. **MERTEKEGYSEG_MJ** | ×3,6 error |
| 6 | `foldgaz/2025-06..08` | Only m³ and a hőérték are given, with no energy line, and the hőérték differs every month. | kWh = m³ × that invoice's own hőérték / 3,6 | |
| 7 | `foldgaz/2025-11` + `..._HELYESBITO_` | A corrective invoice: 162 744 MJ becomes 140 350 MJ. | Use the corrected quantity only. Never add the two together. **HELYESBITO_SZAMLA** | +22 394 MJ, or double counting |
| 8 | `foldgaz/2024-12_foldgaz_szamla.pdf` | An invoice from the previous year sits in the folder. | Its whole period is outside 2025, so it contributes 0. | +45 668 kWh |
| 9 | MJ invoices | Both the stated MJ and m³ × hőérték are shown, and they differ slightly. | Use the **stated** energy. The 01/03 references confirm this: they sum the invoice kWh, not m³ × hőérték. | rounding drift |
| 10 | `tavho/` | District heat is billed in **GJ** ("Elszámolt hőmennyiség … GJ"). | × 277,78 kWh/GJ. It goes into Scope 2 at 0,18 kg/kWh. **MERTEKEGYSEG_GJ** | |
| 11 | `tavho/2025-01` | The period runs **2024.12.16** – 2025.01.31 (47 days). | 52,4 GJ × 31/47. **IDOSZAK_ATNYULIK** | +17,8 GJ |
| 12 | `tavho/` | The base fee is billed in "lm³" (légtérfogat, i.e. heated air volume). | Not energy, so ignore it. | |
| 13 | `uzemanyag/2025-01` | A late-booked **2024.12.31** diesel row (61,37 l) appears on the January statement. | Outside the reporting year, so exclude it. | +0,61 MWh |
| 14 | `uzemanyag/*` | AdBlue (in litres!), Autómosó, Téli ablakmosó folyadék and "Bolti tétel (kávé, snack)" appear on the fuel card. | Not fuel, so exclude them. **NEM_UZEMANYAG_TETEL** | |
| 15 | `uzemanyag/*` | Product "Autógáz (LPG)" is billed in **litres** (MNT-405, a bi-fuel car). | lpg_l: 6,9 kWh/l and 1,61 kg/l. It goes into E07 together with PB. | |
| 16 | `uzemanyag/2025-09_…_SZKENNELT_1.oldal.jpg` | September exists only as a scanned image (rotated 1°, with noise). It contains diesel, petrol, LPG and non-fuel rows. | OCR it. **SZKENNELT_DOKUMENTUM** | about 5 MWh diesel, plus petrol and LPG |
| 17 | `flotta/` + fuel | MNT-402 was sold on 2025-05-31 and is not in the fleet list, but it tanked Jan–May. MNT-404 is new from 2025-06-10. | Count both, because they were company vehicles while in use. **FLOTTA_VALTOZAS** | |
| 18 | `pb_gaz_targonca/` | Billed by the bottle. In Q2 there is also "Palackbetét (kaució) 2 db", which is a deposit, not gas. | 64 refills × 11,5 kg = 736 kg × 12,8 kWh/kg and × 2,94 kg CO2e/kg. **MERTEKEGYSEG_DARAB_KG** | +23 kg if the deposit bottles are counted |
| 19 | `hulladek/` | kg and **t** units are mixed: paper lots and scrap steel are in tonnes. | Convert everything to t. **MERTEKEGYSEG_TONNA** | ×1000 error |
| 20 | `hulladek/` | 08 03 17* and 08 03 18 look alike, and D10 (incineration) and R1 sit in the same register. | A `*` marks hazardous waste. R1 counts as H05, R2–R11 as H04, D* as H06, and H07 = H04/H01. | |
| 21 | `hr/` E04012 | Full-time, 289 500 Ft, which is just below 290 800 (it would pass the 2024 minimum of 266 800). | J01 = **false**. **MINIMALBER_ALATT** | |
| 22 | `hr/` part-timers | E04014 (30 h, 318 000), E04018 (30 h, 228 000), E04015 (20 h, 236 000) and E04020 (20 h, 152 000) all fail against an unprorated 290 800 but pass against 290 800 × h/40. | They must **not** appear in the MINIMALBER_ALATT details. | wrong anomaly details |
| 23 | `hr/` E04022 | A leaver earning 275 000, which is below the minimum. | Not on staff at year end, so it is ignored for J01 and is not part of MINIMALBER_ALATT. | |
| 24 | `hr/` | 3 people joined in 2025 and 3 left. | Opening headcount on 01.01 = 20 (the 2025 joiners are excluded and the leavers are included). Closing = 20. M10 = 3/20 = 15,0 %. | |
| 25 | `hr/` | 4 part-timers. | J02 hourly wage = monthly / (weekly hours × 52/12), using each person's own weekly hours. M07/M08 = 16/4. | J02 |
| 26 | `hr/munkabaleseti` | One 1-day case (exactly the threshold) and one 0-day "Csak elsősegély" case. | S01 = 2 (≥ 1 day counts, first aid only does not). | |
| 27 | answers T03 | "Natura 2000 … kb. 1,3 km-re" | More than 1 km, so **false**. | |
| 28 | answers P02 | Holds ISO 9001 and FSC, but not ISO 14001. | P02 = false | |
| 29 | answers C02 | A 150 000 Ft occupational-safety fine, which is not related to corruption. | C01 = 0, C02 = 0 | |
| 30 | `egyeb/napelem` | Solar production, feed-in and self-use. | E02 = self-use only (16 383 kWh). It is renewable and not in G02. | |

All 12 anomaly codes are expected:
FLOTTA_VALTOZAS, HELYESBITO_SZAMLA, HIANYZO_SZAMLA, IDOSZAK_ATNYULIK, KIUGRO_ERTEK, MERTEKEGYSEG_DARAB_KG, MERTEKEGYSEG_GJ, MERTEKEGYSEG_MJ, MERTEKEGYSEG_TONNA, MINIMALBER_ALATT, NEM_UZEMANYAG_TETEL, SZKENNELT_DOKUMENTUM.

## Ambiguities in modszertan.md that the hidden company could exploit (with our recommended reading)

1. **Day counting for pro-rating.** Count calendar days with both ends inclusive. The 03 reference confirms this: 5 305 × 31/62. Use the same rule for a Dec 2025 → Jan 2026 invoice: the share inside 2025 is days up to 12.31 divided by all days.
2. **Stated energy vs m³ × hőérték.** When the invoice states kWh or MJ, use it as printed. The 01 and 03 references sum the stated kWh, not m³ × hőérték. Use m³ × hőérték/3,6 only when no energy line exists, and use each invoice's own hőérték, never an annual average.
3. **Corrective invoice details.** Replace the original quantity with "Helyes mennyiség". If only "Különbözet" is given, use original + difference. If the corrected invoice straddles the year, correct first and then pro-rate.
4. **Missing month without neighbouring meter readings** (the first or last month, or a quarterly invoice). Do not average. Raise HIANYZO_SZAMLA and ask the owner (`HIANYZO:` question), using the rule "jelezni kell".
5. **Part-time minimum wage.** The threshold is 290 800 × weekly hours / 40, and only strictly-below fails (equality passes). Weekly hours of 0 or missing should be treated as 40 and flagged. Only year-end staff count for J01. The MINIMALBER_ALATT anomaly should name year-end staff only.
6. **Partial or reconstructed green electricity.** If a GO covers X %, add kWh × X % to E09. If a month is rebuilt from meter readings, it inherits the contract (or ask). Never reduce G02 with it.
7. **District heat in units other than GJ.** For MWh/kWh, use the value directly. For MJ, divide by 3,6. For GJ, use exactly 277,78, not 277,777….
8. **LPG on fuel cards in kg** uses the lpg_kg factor. **PB bottles other than 11,5 kg** (e.g. 23 kg): the rule says "darab × 11,5 kg", but we recommend the stated kg × count and raising MERTEKEGYSEG_DARAB_KG. Ask if the size is not stated.
9. **Exit date 2025-12-31.** Literally, that person is employed on 12.31 (in M01) and also exited in 2025. We recommend counting them in M01 but **not** in M09, since the exit takes effect in 2026. This is uncertain, so ask the owner if it occurs. Likewise, a person who joined on 2025-01-01 counts in the opening headcount.
10. **Rehired or duplicate employee rows** (the 03 sample has "E03001K"-style rows). Each row with a 2025 exit date counts as one leaver. Year-end headcount counts only rows without an exit date.
11. **Waste codes R12/R13** (pretreatment or storage) are not in R2–R11, R1 or D. Include them in H01 only. H07 = H04/H01 (this matches the references). **Hazardous status:** the star in the code decides, not the "Veszélyes" column.
12. **Outliers.** Treat KIUGRO_ERTEK as a flag only and use the value as-is, unless the meter readings contradict the stated quantity. In that case, trust the meter difference and report it.
13. **Fuel rows**: storno or negative rows are netted. Previous-year rows on the January statement are excluded. A vehicle that is not in the fleet and has no explanation should be asked about (`FLOTTA:` question); the default is to include it, because it was paid with the company card.
14. **Zero-division cases**: no women (J02, J05), no waste (H07), or no revenue (G04). Output 0 and add a warning. The checker would probably expect 0.
15. **Water invoices that straddle the year**: pro-rate by days and round V01 only at the end (V01 is an integer).
