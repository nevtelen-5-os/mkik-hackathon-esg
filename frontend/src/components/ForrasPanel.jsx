import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { demoFajlUrl, mezoErtek, szam } from '../lib/format.js'
import './forraspanel.css'

// ---------- Segédek ----------
const KAT = { villamos_energia: 'Villany', foldgaz: 'Gáz', viz: 'Víz', uzemanyag: 'Üzemanyag' }
const NEV = {
  '00_cegadatok': 'Cégadatok',
  berszamfejtesi_letszam_osszesito_2025: 'Létszám-összesítő 2025',
  munkabaleseti_nyilvantartas_2025: 'Munkabaleseti nyilvántartás 2025',
  hulladekatadasi_igazolasok_2025: 'Hulladékátadási igazolások 2025',
  flottalista_2025: 'Flottalista 2025',
}

export function forrasNev(fajl = '') {
  const reszek = fajl.split('/')
  if (reszek.length === 1 && !/\.\w+$/.test(fajl)) return fajl
  const alap = reszek[reszek.length - 1].replace(/\.\w+$/, '')
  const kat = KAT[reszek[reszek.length - 2]]
  if (kat) {
    const idoszak = /^(\d{4}-(?:\d{2}|Q\d))/.exec(alap)?.[1]
    return [idoszak, kat, /HELYESBITO/i.test(alap) && 'helyesbítő'].filter(Boolean).join(' · ')
  }
  return NEV[alap] ?? alap.replace(/_/g, ' ')
}

const tipusa = (f) =>
  !f ? null : f.valasz !== undefined ? 'valasz' : /\.pdf$/i.test(f.fajl) ? 'pdf'
    : /\.xlsx?$/i.test(f.fajl) ? 'xlsx' : /\.json$/i.test(f.fajl) ? 'json' : 'egyeb'

function forrasErtek(f) {
  if (f.ertek != null) return f.ertek
  if (f.gazolaj_l != null) return `${szam(f.gazolaj_l, 2)} l`
  if (f.lap) return f.lap
  return ''
}

const kulcs = (f) => `${f?.fajl}|${f?.kiemeles ?? ''}|${f?.lap ?? ''}|${f?.oldal ?? ''}`

// "6 703 kWh" -> { v: 6703, e: 'kWh' }
function bont(s) {
  const m = /^\s*([−-]?[\d\s  ]+(?:,\d+)?)\s*(\S+)\s*$/.exec(String(s ?? ''))
  if (!m) return null
  const v = Number(m[1].replace(/[\s  ]/g, '').replace('−', '-').replace(',', '.'))
  return Number.isFinite(v) ? { v, e: m[2] } : null
}

function osszeg(forrasok) {
  if (forrasok.length < 2) return null
  const b = forrasok.map((f) => bont(f.ertek))
  if (b.some((x) => !x) || b.some((x) => x.e !== b[0].e)) return null
  return `${szam(b.reduce((a, x) => a + x.v, 0), 3)} ${b[0].e}`
}

// ---------- PDF-néző ----------
function PdfNezo({ forras }) {
  const url = demoFajlUrl(forras.fajl)
  const hostRef = useRef(null)
  const sajatRef = useRef(null)
  const [szel, setSzel] = useState(0)
  const [res, setRes] = useState(null)
  const [tolt, setTolt] = useState(false)
  const [hiba, setHiba] = useState(false)

  useLayoutEffect(() => {
    const el = sajatRef.current
    if (!el) return
    const meres = () => setSzel(Math.max(240, Math.floor(el.clientWidth)))
    meres()
    const ro = new ResizeObserver(meres)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  useEffect(() => {
    if (!szel) return
    const ac = new AbortController()
    const t = setTimeout(() => setTolt(true), 250)
    setHiba(false)
    import('./pdf.js').then((m) => m.rajzol(url, forras.oldal, szel, forras.kiemeles, ac.signal))
      .then((r) => { if (!ac.signal.aborted) setRes({ ...r, kulcs: kulcs(forras) + szel }) })
      .catch((e) => { if (!ac.signal.aborted && e?.name !== 'AbortError' && e?.name !== 'RenderingCancelledException') setHiba(true) })
      .finally(() => { clearTimeout(t); if (!ac.signal.aborted) setTolt(false) })
    return () => { ac.abort(); clearTimeout(t) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, forras.oldal, forras.kiemeles, szel])

  // Új vászon becserélése + kiemelés görgetése középre.
  useLayoutEffect(() => {
    if (!res || !hostRef.current) return
    hostRef.current.replaceChildren(res.canvas)
    const sc = sajatRef.current?.parentElement
    const r = res.rects[0]
    if (sc) {
      const lap = hostRef.current.parentElement
      const top = r ? lap.offsetTop + r.y + r.h / 2 - sc.clientHeight / 2 : 0
      sc.scrollTo({ top: Math.max(0, top), behavior: 'smooth' })
    }
  }, [res])

  if (hiba) return <div ref={sajatRef} className="fp-ures">A dokumentum nem nyitható meg. <a href={url} target="_blank" rel="noreferrer">Megnyitás új lapon</a></div>

  return (
    <div ref={sajatRef} className="fp-pdf">
      <div className={`fp-lap${res ? '' : ' fp-lap-ures'}`} style={res ? { width: res.width, height: res.height } : { width: szel, aspectRatio: '1 / 1.414' }}>
        <div ref={hostRef} className="fp-vaszon" />
        {res?.rects.map((r, i) => (
          <span key={res.kulcs + i} className="fp-jel" style={{ left: r.x, top: r.y, width: r.w, height: r.h }} />
        ))}
      </div>
      {tolt && <div className="fp-tolt" role="status">Betöltés…</div>}
      {res && forras.kiemeles && res.rects.length === 0 && !tolt && (
        <div className="fp-megj">A(z) „{forras.kiemeles}” szöveg nem található az oldalon.</div>
      )}
    </div>
  )
}

// ---------- Nem-PDF források ----------
function ValaszKartya({ forras, mezo }) {
  return (
    <figure className="fp-kartya fp-idezet">
      <div className="fp-kartya-cim">A cégvezető válasza</div>
      <blockquote>„{forras.valasz}”</blockquote>
      <figcaption>Kiegészítő kérdőív{mezo?.hivatkozas ? ` · ${mezo.hivatkozas}` : ''}</figcaption>
    </figure>
  )
}

function XlsxKartya({ forras }) {
  const url = demoFajlUrl(forras.fajl)
  const [meret, setMeret] = useState(null)
  useEffect(() => {
    let el = true
    fetch(url).then((r) => (r.ok ? r.blob() : null)).then((b) => { if (el && b) setMeret(b.size) }).catch(() => {})
    return () => { el = false }
  }, [url])
  return (
    <div className="fp-kartya">
      <div className="fp-xlsx">
        <svg width="36" height="44" viewBox="0 0 36 44" aria-hidden="true">
          <path d="M4 1h20l11 11v29a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V3a2 2 0 0 1 2-2z" fill="var(--bg)" stroke="var(--line)" strokeWidth="1.5" />
          <path d="M24 1v9a2 2 0 0 0 2 2h9" fill="none" stroke="var(--line)" strokeWidth="1.5" />
          <path d="M9 21h18M9 27h18M9 33h18M17 17v20" stroke="var(--ok)" strokeWidth="1.5" />
        </svg>
        <div>
          <div className="fp-xlsx-nev">{forrasNev(forras.fajl)}</div>
          <div className="fp-xlsx-meta">
            {forras.lap && <>Munkalap: <b>{forras.lap}</b> · </>}Excel{meret ? ` · ${szam(meret / 1024, 0)} kB` : ''}
          </div>
        </div>
      </div>
      <a className="btn" href={url} download>Táblázat letöltése</a>
    </div>
  )
}

function lapit(o, ut = [], ki = []) {
  if (o && typeof o === 'object') {
    for (const [k, v] of Object.entries(o)) lapit(v, Array.isArray(o) ? (o.length > 1 ? [...ut, `${Number(k) + 1}.`] : ut) : [...ut, k], ki)
  } else ki.push({ ut, v: o })
  return ki
}
const KULCS = {
  cegnev: 'Cégnév', szekhely: 'Székhely', adoszam: 'Adószám', jogi_forma: 'Jogi forma',
  alapitas_datuma: 'Alapítás', fo_tevekenyseg_teaor08: 'Fő tevékenység (TEÁOR)', orszag: 'Ország',
  targyev: 'Tárgyév', netto_arbevetel_mft: 'Nettó árbevétel (M Ft)', merlegfoosszeg_mft: 'Mérlegfőösszeg (M Ft)',
  telephelyek: 'Telephely', cim: 'Cím', tipus: 'Típus', osszterulet_m2: 'Összterület (m²)',
  burkolt_beepitett_terulet_m2: 'Burkolt, beépített terület (m²)', megjegyzes: 'Megjegyzés',
}
const kulcsNev = (s) => {
  if (KULCS[s]) return KULCS[s]
  const t = s.replace(/_m2$/, ' (m²)').replace(/_mft$/, ' (M Ft)').replace(/_/g, ' ')
  return t.charAt(0).toUpperCase() + t.slice(1)
}

function JsonKartya({ forras, ertek }) {
  const url = demoFajlUrl(forras.fajl)
  const [sorok, setSorok] = useState(null)
  const talalt = useRef(null)
  useEffect(() => {
    let el = true
    fetch(url).then((r) => r.json()).then((j) => { if (el) setSorok(lapit(j)) }).catch(() => el && setSorok([]))
    return () => { el = false }
  }, [url])
  useEffect(() => { talalt.current?.scrollIntoView({ block: 'center', behavior: 'smooth' }) }, [sorok])
  if (!sorok) return null
  const egyezik = (v) => ertek != null && (v === ertek || (forras.kiemeles && String(v) === String(forras.kiemeles)))
  let elso = true
  return (
    <div className="fp-kartya fp-json">
      <div className="fp-kartya-cim">Cégadatok</div>
      <dl>
        {sorok.map(({ ut, v }) => {
          const jo = egyezik(v)
          const ref = jo && elso ? (elso = false, talalt) : undefined
          return (
            <div key={ut.join('.')} ref={ref} className={jo ? 'fp-json-jo' : undefined}>
              <dt>{ut.map(kulcsNev).join(' · ')}</dt>
              <dd className="num">{typeof v === 'number' ? szam(v, 3) : String(v)}</dd>
            </div>
          )
        })}
      </dl>
    </div>
  )
}

// ---------- Panel ----------
export default function ForrasPanel({ mezo, reszlet, ertek, forras, onValt, onClose }) {
  const panelRef = useRef(null)
  const listaRef = useRef(null)
  const scrollRef = useRef(null)
  const [zar, setZar] = useState(false)
  const forrasok = reszlet?.forrasok ?? (forras ? [forras] : [])
  const aktKulcs = kulcs(forras)
  const pontos = forrasok.findIndex((f) => kulcs(f) === aktKulcs)
  const idx = Math.max(0, pontos >= 0 ? pontos : forrasok.findIndex((f) => f.fajl === forras?.fajl))
  const tipus = tipusa(forras)
  const sum = osszeg(forrasok)

  const bezar = () => { if (zar) return; setZar(true); setTimeout(() => onClose?.(), 180) }
  const bezarRef = useRef(bezar); bezarRef.current = bezar
  const allapot = useRef({}); allapot.current = { forrasok, idx, onValt }

  // Fókusz, görgetés-zár, visszaállítás.
  useEffect(() => {
    const elozo = document.activeElement
    const ov = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    panelRef.current?.focus({ preventScroll: true })
    return () => { document.body.style.overflow = ov; elozo?.focus?.({ preventScroll: true }) }
  }, [])

  // Billentyűk: Esc, ↑/↓, Tab-csapda.
  useEffect(() => {
    function kd(e) {
      const { forrasok: fs, idx: i, onValt: valt } = allapot.current
      if (e.key === 'Escape') { e.preventDefault(); bezarRef.current() }
      else if (/^Arrow(Down|Up|Left|Right)$/.test(e.key) && fs.length > 1 && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) {
        e.preventDefault()
        const j = Math.min(fs.length - 1, Math.max(0, i + (e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : -1)))
        if (j !== i) valt?.(fs[j])
      } else if (e.key === 'Tab' && panelRef.current) {
        const f = [...panelRef.current.querySelectorAll('a[href],button:not([disabled]),[tabindex]:not([tabindex="-1"])')]
        if (!f.length) return
        const [a, b] = [f[0], f[f.length - 1]]
        if (e.shiftKey && (document.activeElement === a || document.activeElement === panelRef.current)) { e.preventDefault(); b.focus() }
        else if (!e.shiftKey && document.activeElement === b) { e.preventDefault(); a.focus() }
      }
    }
    document.addEventListener('keydown', kd)
    return () => document.removeEventListener('keydown', kd)
  }, [])

  // A kijelölt forrás látszódjon a listában.
  useEffect(() => {
    listaRef.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' })
  }, [idx])

  if (!mezo) return null
  const egyseg = mezo.mertekegyseg && mezo.tipus !== 'logikai' ? mezo.mertekegyseg : ''

  return (
    <div className={`fp-root${zar ? ' fp-zar' : ''}`}>
      <div className="fp-hatter" onClick={bezar} />
      <aside ref={panelRef} className="fp-panel" role="dialog" aria-modal="true" aria-labelledby="fp-cim" tabIndex={-1}>
        <header className="fp-fej">
          <div className="fp-fej-sor">
            <span className="fp-felirat">Forrás{mezo.id ? ` · ${mezo.id}` : ''}</span>
            <button className="fp-x" onClick={bezar} aria-label="Bezárás">
              <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M1 1l10 10M11 1L1 11" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
            </button>
          </div>
          <h2 id="fp-cim">{mezo.megnevezes}</h2>
          <div className="fp-ertek num">
            {mezoErtek(mezo, ertek)}{egyseg && <span> {egyseg}</span>}
          </div>
          {reszlet?.keplet && <div className="fp-keplet" title={reszlet.keplet}>{reszlet.keplet}</div>}
          {reszlet?.lepesek?.length > 0 && (
            <dl className="fp-lepesek">
              {reszlet.lepesek.map((l, i) => (
                <div key={i}><dt>{l.cimke}</dt><dd className="num">{l.ertek}</dd></div>
              ))}
            </dl>
          )}
        </header>

        {reszlet?.gyanus && (
          <div className="fp-figy" role="note">
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5l7 12.5H1z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" /><path d="M8 6v3.6M8 11.6v.1" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
            <span>{reszlet.gyanus.szoveg}</span>
          </div>
        )}

        {forrasok.length > 1 && (
          <div className="fp-lista-wrap">
            <div className="fp-lista-fej">
              <span>{forrasok.length} forrás{sum && <b className="num"> · Σ {sum}</b>}</span>
              <span className="fp-tipp">↑ ↓ lapozás</span>
            </div>
            <ul ref={listaRef} className="fp-lista" role="listbox" aria-label="Források" aria-orientation="horizontal">
              {forrasok.map((f, i) => (
                <li key={kulcs(f) + i}>
                  <button role="option" aria-selected={i === idx} className="fp-elem" onClick={() => onValt?.(f)}>
                    <span className="fp-elem-nev">{forrasNev(f.fajl)}</span>
                    <span className="fp-elem-ertek num">{forrasErtek(f) || '\u00a0'}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {tipus !== 'valasz' && <div className="fp-dok-sav">
          <span className="fp-dok-nev" title={forras?.fajl}><bdi>{forras?.fajl}</bdi></span>
          {tipus === 'pdf' && <a href={demoFajlUrl(forras.fajl)} target="_blank" rel="noreferrer">Megnyitás ↗</a>}
        </div>}
        <div ref={scrollRef} className={`fp-dok fp-dok-${tipus}`}>
          {tipus === 'pdf' && <PdfNezo forras={forras} />}
          {tipus === 'valasz' && <ValaszKartya forras={forras} mezo={mezo} />}
          {tipus === 'xlsx' && <XlsxKartya forras={forras} />}
          {tipus === 'json' && <JsonKartya forras={forras} ertek={ertek} />}
          {tipus === 'egyeb' && <div className="fp-ures">{forras?.fajl}</div>}
        </div>
      </aside>
    </div>
  )
}
