import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { mezoErtek, vsmeSzakasz, SZAKASZ_CIM } from '../lib/format.js'
import ExportMenu from '../export/ExportMenu.jsx'
import Javaslatok from '../components/Javaslatok.jsx'
import './jelentes.css'

const KULCS = [
  { id: 'E08', cimke: 'Teljes energia' },
  { id: 'G03', cimke: 'Scope 1 + 2' },
  { id: 'M01', cimke: 'Létszám' },
  { id: 'H07', cimke: 'Újrahasznosítás' },
]
const SORREND = ['B3', 'B5', 'B6', 'B7', 'B8', 'B9', 'B10', 'B11', 'B2', 'Kérdőív']
const ID_RE = /\b([A-Z]\d{2})\b/g

// Fájlnév -> emberi név, pl. "szamlak/villamos_energia/2025-06_villamos_energia_szamla.pdf" -> "2025-06 villanyszámla"
const SZOTAR = [
  [/villamos_energia_szamla/, 'villanyszámla'],
  [/foldgaz_HELYESBITO_szamla/, 'helyesbítő gázszámla'],
  [/foldgaz_szamla/, 'gázszámla'],
  [/uzemanyagkartya_kivonat/, 'üzemanyagkártya'],
  [/viz_csatorna_szamla/, 'vízszámla'],
  [/berszamfejtesi_letszam_osszesito_\d+/, 'Bérszámfejtés'],
  [/munkabaleseti_nyilvantartas_\d+/, 'Munkabaleseti nyilvántartás'],
  [/hulladekatadasi_igazolasok_\d+/, 'Hulladékátadási igazolások'],
  [/flottalista_\d+/, 'Flottalista'],
  [/^00_cegadatok$/, 'Cégadatok'],
]
function fajlNev(fajl = '') {
  let n = fajl.split('/').pop().replace(/\.[a-z0-9]+$/i, '')
  for (const [re, s] of SZOTAR) if (re.test(n)) { n = n.replace(re, s); break }
  return n.replace(/_/g, ' ').trim()
}

function hivatkozottIdk(keplet, ismert) {
  const out = []
  for (const m of (keplet ?? '').matchAll(ID_RE)) if (ismert.has(m[1]) && !out.includes(m[1])) out.push(m[1])
  return out
}

function forrasOsszegzes(r, ismert) {
  const f = r?.forrasok ?? []
  if (f.some((x) => x.valasz)) return 'Cégvezető válasza'
  if (f.length > 1) {
    const szamla = f.every((x) => /^szamlak\//.test(x.fajl))
    return `${f.length} ${szamla ? 'számla' : 'dokumentum'}`
  }
  if (f.length === 1) return fajlNev(f[0].fajl) + (f[0].lap ? ` · ${f[0].lap}` : '')
  if (hivatkozottIdk(r?.keplet, ismert).length) return `Számított: ${r.keplet}`
  return r?.keplet ?? '–'
}

function parseSzam(s) {
  const t = String(s).replace(/\s/g, '').replace(',', '.')
  if (t === '' || t === '-' ) return null
  const n = Number(t)
  return Number.isFinite(n) ? n : null
}

export default function Jelentes({ eredmeny, mezok, ertekek, javitasok, onJavit, onForras }) {
  const [kereses, setKereses] = useState('')
  const [csakFigyelem, setCsakFigyelem] = useState(false)
  const [nyitott, setNyitott] = useState(null)
  const [villan, setVillan] = useState(null)
  const sorRef = useRef({})

  const reszletek = eredmeny?.reszletek ?? {}
  const ismert = useMemo(() => new Set(mezok.map((m) => m.id)), [mezok])
  const mezoById = useMemo(() => Object.fromEntries(mezok.map((m) => [m.id, m])), [mezok])

  // Szakasz: a VSME hivatkozásból; a csak kérdőíves mezők az azonos betűjelű mezők szakaszába kerülnek.
  const szakaszOf = useMemo(() => {
    const prefix = {}
    for (const m of mezok) { const s = vsmeSzakasz(m); if (s !== 'Kérdőív') prefix[m.id[0]] ??= s }
    return (m) => { const s = vsmeSzakasz(m); return s === 'Kérdőív' ? prefix[m.id[0]] ?? s : s }
  }, [mezok])

  const anomaliakByMezo = useMemo(() => {
    const o = {}
    for (const a of eredmeny?.anomaliak ?? []) for (const id of a.mezok ?? []) (o[id] ??= []).push(a)
    return o
  }, [eredmeny])

  const figyelmet = (id) => !!reszletek[id]?.gyanus || id in javitasok
  const figyelemSzam = mezok.filter((m) => figyelmet(m.id)).length

  const q = kereses.trim().toLowerCase()
  const lathato = mezok.filter((m) =>
    (!q || m.megnevezes.toLowerCase().includes(q) || m.id.toLowerCase().includes(q)) &&
    (!csakFigyelem || figyelmet(m.id)))

  const csoportok = SORREND.map((s) => ({ s, sorok: lathato.filter((m) => szakaszOf(m) === s) }))
    .filter((g) => g.sorok.length)

  function ugras(id) {
    if (!lathato.some((m) => m.id === id)) { setKereses(''); setCsakFigyelem(false) }
    setNyitott(id)
    setVillan(id)
  }

  useEffect(() => {
    if (!villan) return
    const el = sorRef.current[villan]
    const csendes = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    requestAnimationFrame(() => el?.scrollIntoView({ behavior: csendes ? 'auto' : 'smooth', block: 'center' }))
    const t = setTimeout(() => setVillan(null), 1400)
    return () => clearTimeout(t)
  }, [villan])

  const ceg = eredmeny?.cegadatok?.cegnev ?? 'Jelentés'
  const ev = eredmeny?.cegadatok?.targyev ?? 2025

  return (
    <div className="jl">
      <header className="jl-fej">
        <div className="jl-cim">
          <div>
            <h1>{ceg}</h1>
            <p className="jl-al">{ev} · {mezok.length} adat</p>
          </div>
          <div className="jl-export"><ExportMenu eredmeny={eredmeny} mezok={mezok} ertekek={ertekek} /></div>
        </div>
        <dl className="jl-kulcs">
          {KULCS.map(({ id, cimke }) => {
            const m = mezoById[id]
            if (!m) return null
            return (
              <button key={id} type="button" className="jl-kulcs-elem" onClick={() => ugras(id)}>
                <dt>{cimke}</dt>
                <dd>
                  <span className="jl-kulcs-szam num">{mezoErtek({ ...m, tizedes: Math.min(m.tizedes ?? 1, 1) }, ertekek[id])}</span>
                  <span className="jl-kulcs-egyseg">{m.mertekegyseg}</span>
                </dd>
              </button>
            )
          })}
        </dl>
      </header>

      <div className="jl-szuro">
        <label className="jl-kereso">
          <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="5" /><path d="M11 11l3.5 3.5" /></svg>
          <input type="search" placeholder="Keresés név vagy azonosító szerint" value={kereses}
            onChange={(e) => setKereses(e.target.value)} aria-label="Keresés" />
        </label>
        <button type="button" className="jl-kapcsolo" role="switch" aria-checked={csakFigyelem}
          onClick={() => setCsakFigyelem((x) => !x)}>
          <span className="jl-kapcsolo-sin" aria-hidden="true"><span /></span>
          Csak a figyelmet igénylők
          <span className="jl-db num">{figyelemSzam}</span>
        </button>
      </div>

      {csoportok.length === 0 && <p className="jl-ures">Nincs találat.</p>}

      {csoportok.map(({ s, sorok }) => (
        <section key={s} className="jl-szakasz" aria-labelledby={`sz-${s}`}>
          <h2 id={`sz-${s}`}>
            {SZAKASZ_CIM[s] ?? s}
            {s !== 'Kérdőív' && <span className="jl-szakasz-kod">VSME {s}</span>}
          </h2>
          <ul className="jl-lista">
            {sorok.map((m) => (
              <Sor key={m.id} m={m} r={reszletek[m.id]}
                ertek={ertekek[m.id]} eredeti={eredmeny?.ertekek?.[m.id]}
                modositva={m.id in javitasok}
                nyitva={nyitott === m.id} villan={villan === m.id}
                anomaliak={anomaliakByMezo[m.id] ?? []}
                ismert={ismert} mezoById={mezoById} ertekek={ertekek}
                setRef={(el) => { sorRef.current[m.id] = el }}
                onToggle={() => setNyitott((x) => (x === m.id ? null : m.id))}
                onUgras={ugras} onJavit={onJavit} onForras={onForras} />
            ))}
          </ul>
        </section>
      ))}

      <Javaslatok id={eredmeny?.id} />
    </div>
  )
}

function Sor({ m, r, ertek, eredeti, modositva, nyitva, villan, anomaliak, ismert, mezoById, ertekek, setRef, onToggle, onUgras, onJavit, onForras }) {
  const [szerkeszt, setSzerkeszt] = useState(false)
  const gyanus = r?.gyanus
  const egyseg = m.mertekegyseg && m.mertekegyseg !== '–' ? m.mertekegyseg : ''
  const reszletId = `r-${m.id}`

  useEffect(() => { if (!nyitva) setSzerkeszt(false) }, [nyitva])

  return (
    <li ref={setRef} className={`jl-sor${nyitva ? ' nyitva' : ''}${villan ? ' villan' : ''}`}>
      <button type="button" className="jl-sor-fej" aria-expanded={nyitva} aria-controls={reszletId} onClick={onToggle}>
        <span className="jl-sor-nev">
          <span className="jl-sor-cim">
            {gyanus && <span className="jl-pont" aria-label="Ellenőrizendő" title={gyanus.szoveg} />}
            {m.megnevezes}
          </span>
          <span className="jl-sor-forras">
            <span className="jl-id">{m.id}</span>
            {forrasOsszegzes(r, ismert)}
          </span>
        </span>
        <span className="jl-sor-ertek">
          {modositva && <span className="jl-tag">Módosítva</span>}
          <span className="num">{mezoErtek(m, ertek)}</span>
          {egyseg && <span className="jl-egyseg">{egyseg}</span>}
        </span>
        <svg className="jl-nyil" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5l3 3 3-3" /></svg>
      </button>

      <div className="jl-reszlet" id={reszletId} {...(!nyitva && { inert: '' })}>
        <div className="jl-reszlet-belso">
          <div className="jl-reszlet-tartalom">
            {gyanus && (
              <div className="jl-figyel">
                <span className="jl-pont" aria-hidden="true" />
                {gyanus.szoveg}
              </div>
            )}
            {!gyanus && anomaliak.map((a) => (
              <div key={a.kod + a.cim} className="jl-figyel halk">
                <span className="jl-pont halk" aria-hidden="true" />
                {a.cim}
              </div>
            ))}

            <Keplet r={r} ismert={ismert} mezoById={mezoById} ertekek={ertekek} onUgras={onUgras} />

            {r?.forrasok?.length > 0 && (
              <div className="jl-blokk">
                <div className="jl-blokk-cim">Források</div>
                <div className="jl-forrasok">
                  {r.forrasok.map((f, i) => f.valasz ? (
                    <blockquote key={i} className="jl-idezet">
                      <span>„{f.valasz}”</span>
                      <cite>Cégvezető válasza</cite>
                    </blockquote>
                  ) : (
                    <button key={i} type="button" className="jl-chip" onClick={() => onForras?.(m.id, f)}>
                      <svg viewBox="0 0 12 14" aria-hidden="true"><path d="M2 1h5l3 3v9H2z" /><path d="M7 1v3h3" /></svg>
                      <span className="jl-chip-nev">{fajlNev(f.fajl)}{f.lap ? ` · ${f.lap}` : ''}</span>
                      {f.ertek && <span className="jl-chip-ertek num">{f.ertek}</span>}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="jl-javitas">
              {szerkeszt ? (
                <Szerkeszto m={m} ertek={ertek} onMegse={() => setSzerkeszt(false)}
                  onMent={(v) => { onJavit?.(m.id, v); setSzerkeszt(false) }} />
              ) : (
                <>
                  <button type="button" className="btn btn-ghost jl-javit-gomb" onClick={() => setSzerkeszt(true)}>
                    <svg viewBox="0 0 14 14" aria-hidden="true"><path d="M9.5 2.5l2 2L5 11l-2.6.6L3 9z" /></svg>
                    Javítás
                  </button>
                  {modositva && (
                    <span className="jl-eredeti">
                      Eredeti: <span className="num">{mezoErtek(m, eredeti)}</span>{egyseg && ` ${egyseg}`}
                      <button type="button" className="jl-vissza" onClick={() => onJavit?.(m.id, undefined)}>Visszaállítás</button>
                    </span>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </li>
  )
}

function Keplet({ r, ismert, mezoById, ertekek, onUgras }) {
  if (!r?.keplet) return null
  const idk = hivatkozottIdk(r.keplet, ismert)
  const reszek = r.keplet.split(/\b([A-Z]\d{2})\b/)
  return (
    <div className="jl-blokk">
      <div className="jl-blokk-cim">Számítás</div>
      <p className="jl-keplet">
        {reszek.map((p, i) => (i % 2 === 1 && ismert.has(p)) ? (
          <button key={i} type="button" className="jl-ref" title={mezoById[p]?.megnevezes} onClick={() => onUgras(p)}>{p}</button>
        ) : <Fragment key={i}>{p}</Fragment>)}
      </p>
      {r.lepesek?.length > 0 && (
        <dl className="jl-lepesek">
          {r.lepesek.map((l, i) => (
            <div key={i} className={i === r.lepesek.length - 1 ? 'osszeg' : ''}>
              <dt>{l.cimke}</dt><dd className="num">{l.ertek}</dd>
            </div>
          ))}
        </dl>
      )}
      {!r.lepesek?.length && idk.length > 0 && (
        <dl className="jl-lepesek">
          {idk.map((id) => {
            const mm = mezoById[id]
            const e = mm?.mertekegyseg && mm.mertekegyseg !== '–' ? ` ${mm.mertekegyseg}` : ''
            return (
              <div key={id}>
                <dt><button type="button" className="jl-ref" onClick={() => onUgras(id)}>{id}</button> {mm?.megnevezes}</dt>
                <dd className="num">{mezoErtek(mm, ertekek[id])}{e}</dd>
              </div>
            )
          })}
        </dl>
      )}
    </div>
  )
}

function Szerkeszto({ m, ertek, onMent, onMegse }) {
  const logikai = m.tipus === 'logikai'
  const [v, setV] = useState(logikai ? ertek : ertek == null ? '' : String(ertek).replace('.', ','))
  const ref = useRef(null)
  useEffect(() => { ref.current?.focus(); ref.current?.select?.() }, [])

  if (logikai) {
    return (
      <div className="jl-szerk">
        <div className="jl-szegmens" role="radiogroup" aria-label={m.megnevezes}>
          {[true, false].map((b) => (
            <button key={String(b)} ref={b === ertek ? ref : undefined} type="button" role="radio" aria-checked={v === b}
              className={v === b ? 'be' : ''} onClick={() => setV(b)}>{b ? 'Igen' : 'Nem'}</button>
          ))}
        </div>
        <button type="button" className="btn btn-primary" onClick={() => onMent(v)}>Mentés</button>
        <button type="button" className="btn" onClick={onMegse}>Mégse</button>
      </div>
    )
  }

  const n = parseSzam(v)
  const ervenyes = n !== null && (m.tipus !== 'egesz' || Number.isInteger(n))
  return (
    <form className="jl-szerk" onSubmit={(e) => { e.preventDefault(); if (ervenyes) onMent(n) }}>
      <label className="jl-mezo">
        <input ref={ref} inputMode="decimal" value={v} aria-label={m.megnevezes}
          aria-invalid={!ervenyes && v !== ''} onChange={(e) => setV(e.target.value)}
          onKeyDown={(e) => e.key === 'Escape' && onMegse()} />
        {m.mertekegyseg && m.mertekegyseg !== '–' && <span>{m.mertekegyseg}</span>}
      </label>
      <button type="submit" className="btn btn-primary" disabled={!ervenyes}>Mentés</button>
      <button type="button" className="btn" onClick={onMegse}>Mégse</button>
    </form>
  )
}
