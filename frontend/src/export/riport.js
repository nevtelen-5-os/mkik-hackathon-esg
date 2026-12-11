// Nyomtatható dokumentumok (HTML + print CSS) – tiszta függvények.
import { mezoErtek, vsmeSzakasz, SZAKASZ_CIM, szam } from '../lib/format.js'
import { normalizal } from './gepi.js'

const LABLEC = 'MI-vel készült, nem szakértői tanács.'
const SZAKASZ_SORREND = ['B2', 'B3', 'B5', 'B6', 'B7', 'B8', 'B9', 'B10', 'B11', 'Kérdőív']
const TERULET = { E: 'Környezet', S: 'Társadalom', G: 'Vállalatirányítás' }

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}

export function modositott(eredmeny, ertekek, id) {
  const eredeti = eredmeny?.ertekek ?? {}
  if (!(id in (ertekek ?? {}))) return false
  return ertekek[id] !== eredeti[id]
}

const datum = (d = new Date()) =>
  d.toLocaleDateString('hu-HU', { year: 'numeric', month: 'long', day: 'numeric' })

const egyseg = (u) => (!u || u === '–' ? '' : u)
const fajlNev = (p) => String(p).split('/').pop()

function ertekCella(mezo, eredmeny, ertekek) {
  const v = normalizal(mezo, ertekek?.[mezo.id])
  const kezi = modositott(eredmeny, ertekek, mezo.id)
  return `${esc(mezoErtek(mezo, v))}${kezi ? '<span class="kezi">(kézzel módosítva)</span>' : ''}`
}

function forrasCella(reszlet) {
  if (!reszlet) return ''
  const fajlok = [...new Set((reszlet.forrasok ?? []).map((f) => f.fajl).filter((f) => f && f !== reszlet.keplet))].map(fajlNev)
  const lista = fajlok.length > 3 ? `${fajlok.slice(0, 3).join(', ')} +${fajlok.length - 3} további` : fajlok.join(', ')
  return `${reszlet.keplet ? `<div>${esc(reszlet.keplet)}</div>` : ''}${lista ? `<div class="fajl">${esc(lista)}</div>` : ''}`
}

const ALAP_CSS = () => `
@page { size: A4; margin: 18mm 18mm 20mm;
  @bottom-left { content: "${LABLEC}"; font: 7.5pt -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif; color: #6e6e73; vertical-align: top; padding-top: 5mm; }
  @bottom-right { content: counter(page) " / " counter(pages); font: 7.5pt -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif; color: #6e6e73; vertical-align: top; padding-top: 5mm; } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; color: #000; background: #fff;
  font: 9.5pt/1.45 -apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased; }
.num { font-variant-numeric: tabular-nums; }
.lablec { display: none; }
.fej { padding-bottom: 7mm; border-bottom: 0.5pt solid #000; margin-bottom: 8mm; }
.cimke { font-size: 8pt; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: #6e6e73; margin: 0 0 3mm; }
h1 { font-size: 24pt; line-height: 1.1; font-weight: 600; letter-spacing: -.02em; margin: 0 0 2mm; }
.meta { color: #6e6e73; font-size: 9.5pt; margin: 0; }
.adatok { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4mm; margin-top: 6mm; font-size: 8.5pt; }
.adatok dt { color: #6e6e73; font-size: 7.5pt; margin-bottom: 0.5mm; }
.adatok dd { margin: 0; }
.kpi { display: grid; grid-template-columns: repeat(4, 1fr); border-top: 0.5pt solid #d2d2d7; border-bottom: 0.5pt solid #d2d2d7; margin-bottom: 9mm; }
.kpi > div { padding: 4mm 4mm 4mm 0; }
.kpi > div + div { padding-left: 4mm; border-left: 0.5pt solid #d2d2d7; }
.kpi .ertek { font-size: 17pt; font-weight: 600; letter-spacing: -.01em; line-height: 1.15; }
.kpi .egys { font-size: 9pt; font-weight: 400; color: #6e6e73; margin-left: 1mm; }
.kpi .nev { font-size: 8pt; color: #6e6e73; margin-top: 1mm; }
h2 { font-size: 12pt; font-weight: 600; letter-spacing: -.01em; margin: 0 0 2.5mm; break-after: avoid; }
h2 .kod { color: #6e6e73; font-weight: 500; margin-right: 2mm; }
section { margin-bottom: 8mm; }
table { width: 100%; border-collapse: collapse; }
thead { display: table-header-group; }
th { text-align: left; font-size: 7.5pt; font-weight: 500; color: #6e6e73; padding: 0 3mm 1.5mm 0; border-bottom: 0.5pt solid #000; }
td { padding: 2mm 3mm 2mm 0; border-bottom: 0.5pt solid #e5e5ea; vertical-align: top; }
tr { break-inside: avoid; }
th:last-child, td:last-child { padding-right: 0; }
.r { text-align: right; }
.id { color: #6e6e73; font-size: 8pt; width: 9mm; }
.kezi { display: block; font-size: 7pt; color: #6e6e73; font-style: italic; font-weight: 400; }
.forras { font-size: 7.5pt; color: #6e6e73; line-height: 1.35; }
.forras .fajl { color: #8e8e93; word-break: break-word; }
.anomalia { padding: 3mm 0; border-bottom: 0.5pt solid #e5e5ea; break-inside: avoid; }
.anomalia:first-of-type { border-top: 0.5pt solid #000; }
.anomalia b { font-weight: 600; }
.anomalia .kodja { float: right; font-size: 7.5pt; color: #6e6e73; font-family: ui-monospace, Menlo, monospace; }
.anomalia p { margin: 1mm 0 0; color: #3a3a3c; }
.anomalia .erint { font-size: 7.5pt; color: #6e6e73; margin-top: 1mm; }
.megj { font-size: 8pt; color: #6e6e73; margin-top: 8mm; }
@media screen { body { max-width: 210mm; margin: 0 auto; padding: 18mm; } .lablec { display: flex; justify-content: space-between; font-size: 7.5pt; color: #6e6e73; border-top: 0.5pt solid #d2d2d7; padding-top: 2mm; margin-top: 10mm; } }
`

function dokumentum(cim, tartalom) {
  return `<!doctype html><html lang="hu"><head><meta charset="utf-8"><title>${esc(cim)}</title><style>${ALAP_CSS()}</style></head>
<body>${tartalom}<div class="lablec"><span>${esc(LABLEC)}</span><span>${esc(cim)}</span></div></body></html>`
}

function fejlec(cimke, eredmeny) {
  const c = eredmeny?.cegadatok ?? {}
  const ev = c.targyev ?? 2025
  const adat = [
    ['Székhely', c.szekhely],
    ['Adószám', c.adoszam],
    ['Fő tevékenység', c.fo_tevekenyseg_teaor08],
    ['Nettó árbevétel', c.netto_arbevetel_mft != null ? `${szam(c.netto_arbevetel_mft, 1)} M Ft` : null],
  ].filter(([, v]) => v)
  return `<header class="fej">
<p class="cimke">${esc(cimke)}</p>
<h1>${esc(c.cegnev ?? 'Vállalkozás')}</h1>
<p class="meta">Tárgyév ${esc(ev)} · Készült: ${esc(datum())}</p>
${adat.length ? `<dl class="adatok">${adat.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>` : ''}
</header>`
}

export function riportHtml(eredmeny, mezok, ertekek) {
  const c = eredmeny?.cegadatok ?? {}
  const byId = Object.fromEntries(mezok.map((m) => [m.id, m]))
  const kpiMezok = ['E08', 'G03', 'M01', 'H01'].map((id) => byId[id]).filter(Boolean)
  const kpi = kpiMezok.map((m) => `<div><div class="ertek num">${esc(mezoErtek(m, normalizal(m, ertekek?.[m.id])))}<span class="egys">${esc(egyseg(m.mertekegyseg))}</span></div><div class="nev">${esc(m.megnevezes)}</div></div>`).join('')

  const csoport = {}
  for (const m of mezok) (csoport[vsmeSzakasz(m)] ??= []).push(m)
  const szakaszok = SZAKASZ_SORREND.filter((k) => csoport[k]).map((k) => `<section>
<h2>${k !== 'Kérdőív' ? `<span class="kod">${k}</span>` : ''}${esc(SZAKASZ_CIM[k] ?? k)}</h2>
<table><thead><tr><th class="id"></th><th style="width:36%">Mutató</th><th class="r" style="width:17%">Érték</th><th style="width:11%">Egység</th><th>Forrás</th></tr></thead><tbody>
${csoport[k].map((m) => `<tr><td class="id">${esc(m.id)}</td><td>${esc(m.megnevezes)}</td><td class="r num">${ertekCella(m, eredmeny, ertekek)}</td><td>${esc(egyseg(m.mertekegyseg))}</td><td class="forras">${forrasCella(eredmeny?.reszletek?.[m.id])}</td></tr>`).join('\n')}
</tbody></table></section>`).join('\n')

  const anomaliak = (eredmeny?.anomaliak ?? []).filter((a) => a && typeof a === 'object')
  const anomSzakasz = anomaliak.length ? `<section><h2>Észrevételek a dokumentumokban</h2>
${anomaliak.map((a) => `<div class="anomalia"><span class="kodja">${esc(a.kod)}</span><b>${esc(a.cim ?? a.jelentes ?? a.kod)}</b>
${a.leiras ? `<p>${esc(a.leiras)}</p>` : ''}
<div class="erint">${a.mezok?.length ? `Érintett mezők: ${esc(a.mezok.join(', '))}` : ''}${a.forras?.fajl ? `${a.mezok?.length ? ' · ' : ''}Forrás: ${esc(fajlNev(a.forras.fajl))}${a.forras.oldal ? `, ${esc(a.forras.oldal)}. oldal` : ''}` : ''}</div></div>`).join('\n')}
</section>` : ''

  const tartalom = `${fejlec('ESG-jelentés · VSME alapmodul (B1–B11)', eredmeny)}
<div class="kpi">${kpi}</div>
${szakaszok}
${anomSzakasz}
<p class="megj">A számokat a feltöltött számlákból és nyilvántartásokból az alkalmazás számolta; a „Forrás” oszlop a képletet és a felhasznált dokumentumokat mutatja. A kézzel módosított értékeket jelöltük.</p>`
  return dokumentum(`ESG-jelentés – ${c.cegnev ?? ''} ${c.targyev ?? ''}`.trim(), tartalom)
}

// "VSME B3 · kérdőív K03" -> { K03: mezo }
export function kerdoivTerkep(mezok) {
  const t = {}
  for (const m of mezok) {
    const r = /kérdőív\s+(K\d+)/i.exec(m.hivatkozas ?? '')
    if (r) t[r[1]] = m
  }
  return t
}

export function kerdoivHtml(eredmeny, mezok, ertekek, kerdoiv) {
  const c = eredmeny?.cegadatok ?? {}
  const terkep = kerdoivTerkep(mezok)
  const kerdesek = kerdoiv?.kerdesek ?? []
  const csoport = {}
  for (const q of kerdesek) (csoport[q.terulet] ??= []).push(q)
  const valasz = (q) => {
    const m = terkep[q.id]
    if (!m) return '–'
    return ertekCella(m, eredmeny, ertekek)
  }
  const blokk = Object.keys(csoport).map((t) => `<section><h2>${esc(TERULET[t] ?? t)}</h2>
<table><thead><tr><th class="id"></th><th style="width:60%">Kérdés</th><th class="r" style="width:18%">Válasz</th><th>Egység</th></tr></thead><tbody>
${csoport[t].map((q) => `<tr><td class="id">${esc(q.id)}</td><td>${esc(q.kerdes)}</td><td class="r num">${valasz(q)}</td><td>${terkep[q.id] ? esc(egyseg(q.mertekegyseg)) : ''}</td></tr>`).join('\n')}
</tbody></table></section>`).join('\n')
  const tartalom = `${fejlec('Beszállítói ESG-kérdőív', eredmeny)}
${blokk}
<p class="megj">A válaszok a VSME-jelentés azonos mezőiből származnak. A „–” jelölésű kérdésekre a dokumentumokból nem állt elő válasz; ezeket kézzel kell kitölteni.</p>`
  return dokumentum(`Beszállítói kérdőív – ${c.cegnev ?? ''} ${c.targyev ?? ''}`.trim(), tartalom)
}
