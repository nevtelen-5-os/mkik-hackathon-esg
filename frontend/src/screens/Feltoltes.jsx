import { useEffect, useRef, useState } from 'react'
import demo from '../demo/eredmeny.json'
import './feltoltes.css'

const KATEGORIAK = [
  { id: 'villany', cim: 'Villany', minta: /villamos|villany|aram/ },
  { id: 'foldgaz', cim: 'Földgáz', minta: /foldgaz|(^|[^a-z])gaz([^a-z]|$)/ },
  { id: 'uzemanyag', cim: 'Üzemanyag', minta: /uzemanyag|tankol|benzin|diesel|dizel/ },
  { id: 'viz', cim: 'Víz', minta: /(^|[^a-z])viz|csatorna/ },
  { id: 'hr', cim: 'HR', minta: /(^|[^a-z])hr([^a-z]|$)|berszam|letszam|munkabalese|munkavallal/ },
  { id: 'flotta', cim: 'Flotta', minta: /flotta|jarmu|gepjarmu/ },
  { id: 'hulladek', cim: 'Hulladék', minta: /hulladek/ },
  { id: 'cegadatok', cim: 'Cégadatok', minta: /ceg/ },
  { id: 'egyeb', cim: 'Egyéb', minta: /.*/ },
]

const ekezetNelkul = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
const kategoria = (ut) => KATEGORIAK.find((k) => k.minta.test(ekezetNelkul(ut))).id
const fajlnev = (ut) => ut.split('/').pop()
const rejtett = (ut) => ut.split('/').some((r) => r.startsWith('.') || r === '__MACOSX')

// Hány különböző hónapot fednek le a fájlnevek (2025-03 → 1 hónap, 2025-Q2 → 3 hónap).
function honapok(utak) {
  const h = new Set()
  for (const u of utak) {
    const m = /(20\d\d)-(\d\d)(?!\d)/.exec(u)
    if (m) { h.add(`${m[1]}-${m[2]}`); continue }
    const q = /(20\d\d)-Q([1-4])/i.exec(u)
    if (q) for (let i = 1; i <= 3; i++) h.add(`${q[1]}-${String((q[2] - 1) * 3 + i).padStart(2, '0')}`)
  }
  return h.size
}

const varj = (ms) => new Promise((r) => setTimeout(r, ms))

/**
 * Az egyetlen hely, ahol a feldolgozás történik.
 * Éles verzió: `return futtatas(tetelek.map((t) => t.file))` (../api.js) — a haladást a szerver adja.
 * Demó: végigolvassa a fájlneveket ~3,5 mp alatt, majd a beépített eredményt adja vissza.
 */
async function feldolgoz(tetelek, onHalad) {
  const n = tetelek.length
  const lepes = Math.max(1, Math.ceil(n / 48))
  const utem = 3100 / Math.ceil(n / lepes)
  for (let kesz = 0; kesz < n; ) {
    await varj(utem * (0.6 + Math.random() * 0.8))
    kesz = Math.min(n, kesz + lepes)
    onHalad(kesz)
  }
  return demo
}

// Mappa bejárása húzással (webkitGetAsEntry).
async function bejar(entry, ut = '') {
  if (entry.isFile) {
    const file = await new Promise((ok, hiba) => entry.file(ok, hiba))
    return [{ ut: ut + file.name, file }]
  }
  if (!entry.isDirectory) return []
  const olvaso = entry.createReader()
  const elemek = []
  for (;;) {
    const adag = await new Promise((ok, hiba) => olvaso.readEntries(ok, hiba))
    if (!adag.length) break
    elemek.push(...adag)
  }
  const reszek = await Promise.all(elemek.map((e) => bejar(e, `${ut}${entry.name}/`)))
  return reszek.flat()
}

async function ejtettFajlok(dt) {
  const entries = [...(dt.items ?? [])].map((i) => i.webkitGetAsEntry?.()).filter(Boolean)
  if (entries.length) return (await Promise.all(entries.map((e) => bejar(e)))).flat()
  return [...dt.files].map((file) => ({ ut: file.name, file }))
}

// Kategória szerint rendezett tételek: { ut, file?, kat }
function rendez(tetelek) {
  const sorrend = Object.fromEntries(KATEGORIAK.map((k, i) => [k.id, i]))
  return tetelek
    .filter((t) => !rejtett(t.ut))
    .map((t) => ({ ...t, kat: kategoria(t.ut) }))
    .sort((a, b) => sorrend[a.kat] - sorrend[b.kat] || a.ut.localeCompare(b.ut, 'hu'))
}

export default function Feltoltes({ onKesz }) {
  const [futas, setFutas] = useState(null) // { tetelek, kesz, cim, eredmeny?, hiba? }
  const [huzas, setHuzas] = useState(false)
  const fajlInput = useRef(null)
  const mappaInput = useRef(null)
  const melyseg = useRef(0)
  const elo = useRef(true)

  useEffect(() => () => { elo.current = false }, [])

  async function indit(nyers, cim) {
    const tetelek = rendez(nyers)
    if (!tetelek.length) return
    setFutas({ tetelek, kesz: 0, cim })
    try {
      const eredmeny = await feldolgoz(tetelek, (kesz) => elo.current && setFutas((f) => f && { ...f, kesz }))
      if (!elo.current) return
      setFutas((f) => ({ ...f, kesz: tetelek.length, eredmeny }))
      await varj(1100)
      if (elo.current) onKesz(eredmeny)
    } catch (e) {
      if (elo.current) setFutas((f) => ({ ...f, hiba: e.message || 'Ismeretlen hiba' }))
    }
  }

  const mintaceg = () =>
    indit(demo.fajlok.map((ut) => ({ ut })), demo.cegadatok?.cegnev ?? 'Mintacég')

  const valasztott = (e) => {
    const lista = [...e.target.files].map((file) => ({ ut: file.webkitRelativePath || file.name, file }))
    e.target.value = ''
    indit(lista, 'Saját dokumentumok')
  }

  const dragEnter = (e) => { e.preventDefault(); melyseg.current++; setHuzas(true) }
  const dragLeave = () => { if (--melyseg.current <= 0) { melyseg.current = 0; setHuzas(false) } }
  const dragOver = (e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'copy' }
  const drop = async (e) => {
    e.preventDefault()
    melyseg.current = 0
    setHuzas(false)
    indit(await ejtettFajlok(e.dataTransfer), 'Saját dokumentumok')
  }

  if (futas) return <Feldolgozas futas={futas} onVissza={() => setFutas(null)} />

  return (
    <section className="fe">
      <div
        className={`fe-zona${huzas ? ' is-huzas' : ''}`}
        onDragEnter={dragEnter} onDragLeave={dragLeave} onDragOver={dragOver} onDrop={drop}
        onClick={(e) => { if (!e.target.closest('button')) fajlInput.current.click() }}
      >
        <svg className="fe-ikon" viewBox="0 0 48 48" aria-hidden="true">
          <path d="M24 8v22M15 21l9 9 9-9" />
          <path d="M8 30v7a3 3 0 0 0 3 3h26a3 3 0 0 0 3-3v-7" />
        </svg>
        <h1 className="fe-cim">{huzas ? 'Engedje el' : 'Húzza ide a cég dokumentumait'}</h1>
        <p className="fe-tipusok">PDF · szkennelt kép · Excel</p>
        <div className="fe-gombok">
          <button type="button" className="btn btn-primary" onClick={() => fajlInput.current.click()}>
            Fájlok kiválasztása
          </button>
          <button type="button" className="btn" onClick={() => mappaInput.current.click()}>
            Mappa kiválasztása
          </button>
        </div>
        <input ref={fajlInput} type="file" multiple hidden onChange={valasztott}
          accept=".pdf,.jpg,.jpeg,.png,.heic,.tif,.tiff,.xlsx,.xls,.csv,.json" />
        <input ref={mappaInput} type="file" multiple hidden onChange={valasztott}
          webkitdirectory="" directory="" />
      </div>

      <div className="fe-minta">
        <button type="button" className="btn btn-dark" onClick={mintaceg}>Kipróbálom a mintacéggel</button>
        <span className="fe-minta-info">{demo.cegadatok?.cegnev} · {demo.fajlok.length} dokumentum</span>
      </div>
    </section>
  )
}

function Feldolgozas({ futas, onVissza }) {
  const { tetelek, kesz, cim, eredmeny, hiba } = futas
  const n = tetelek.length
  const lathato = tetelek.slice(0, Math.min(n, kesz + 1))
  const csoportok = KATEGORIAK
    .map((k) => ({
      ...k,
      osszes: tetelek.filter((t) => t.kat === k.id).length,
      fajlok: lathato.map((t, i) => ({ ...t, i })).filter((t) => t.kat === k.id),
    }))
    .filter((k) => k.fajlok.length)

  const ho = honapok(tetelek.map((t) => t.ut))
  const elteres = eredmeny?.anomaliak?.length ?? 0
  const osszegzes = [
    `${n} dokumentum`,
    ho ? `${ho} hónap` : null,
    `${elteres} eltérés`,
  ].filter(Boolean).join(' · ')

  return (
    <section className="fe">
      <header className="fe-fej">
        <div>
          <div className="fe-ceg">{cim}</div>
          <h1 className="fe-allapot" aria-live="polite">
            {hiba ? 'Nem sikerült feldolgozni' : eredmeny ? osszegzes : 'Dokumentumok olvasása'}
          </h1>
        </div>
        <div className="fe-szamlalo num" aria-hidden="true">
          <span>{kesz}</span> / {n} <span className="fe-szamlalo-egyseg">dokumentum</span>
        </div>
      </header>

      <div className="fe-sav" role="progressbar" aria-label="Feldolgozás" aria-valuemin={0}
        aria-valuemax={n} aria-valuenow={kesz} aria-valuetext={`${kesz} / ${n} dokumentum`}>
        <div className="fe-sav-ertek" style={{ transform: `scaleX(${n ? kesz / n : 0})` }} />
      </div>

      {hiba && (
        <div className="fe-hiba">
          <span>{hiba}</span>
          <button type="button" className="btn" onClick={onVissza}>Vissza</button>
        </div>
      )}

      <div className="fe-csoportok">
        {csoportok.map((k) => {
          const olvasott = k.fajlok.filter((f) => f.i < kesz).length
          return (
            <div className="fe-csoport" key={k.id}>
              <div className="fe-csoport-fej">
                <span>{k.cim}</span>
                <span className="num">{olvasott === k.osszes ? k.osszes : `${olvasott} / ${k.osszes}`}</span>
              </div>
              <ul>
                {k.fajlok.map((f) => {
                  const ok = f.i < kesz
                  return (
                    <li key={f.ut} className={ok ? 'is-kesz' : 'is-olvas'}>
                      <span className="fe-jel" aria-hidden="true">
                        {ok && <svg viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" /></svg>}
                      </span>
                      <span className="fe-nev" title={f.ut}>{fajlnev(f.ut)}</span>
                    </li>
                  )
                })}
              </ul>
            </div>
          )
        })}
      </div>
    </section>
  )
}
