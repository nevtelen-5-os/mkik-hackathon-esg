import { useEffect, useState } from 'react'
import * as api from './api.js'

function ertekSzoveg(v) {
  if (typeof v === 'boolean') return v ? 'igen' : 'nem'
  if (typeof v === 'number') return v.toLocaleString('hu-HU', { maximumFractionDigits: 4 })
  return String(v ?? '')
}

function Kerdesek({ kerdesek, onKuld }) {
  const [v, setV] = useState({})
  if (!kerdesek.length) return null
  return (
    <section>
      <h2>Kérdések a cégvezetőnek</h2>
      {kerdesek.map((q) => (
        <label key={q.kulcs} className="kerdes">
          <span>{q.kerdes}</span>
          {q.tipus === 'igen_nem' ? (
            <select value={v[q.kulcs] ?? ''} onChange={(e) => setV({ ...v, [q.kulcs]: e.target.value === '' ? undefined : e.target.value === 'igen' })}>
              <option value="">–</option>
              <option value="igen">igen</option>
              <option value="nem">nem</option>
            </select>
          ) : (
            <input type="number" value={v[q.kulcs] ?? ''} onChange={(e) => setV({ ...v, [q.kulcs]: e.target.value === '' ? undefined : Number(e.target.value) })} />
          )}
        </label>
      ))}
      <button onClick={() => onKuld(v)}>Válaszok mentése</button>
    </section>
  )
}

export default function App() {
  const [katalogus, setKatalogus] = useState(null)
  const [rendszer, setRendszer] = useState(null)
  const [eredmeny, setEredmeny] = useState(null)
  const [valaszok, setValaszok] = useState({})
  const [allapot, setAllapot] = useState('')
  const [hiba, setHiba] = useState('')

  useEffect(() => {
    api.mezok().then(setKatalogus).catch((e) => setHiba(String(e)))
    api.allapot().then(setRendszer).catch(() => {})
  }, [])

  async function feltolt(e) {
    const fajlok = [...e.target.files]
    if (!fajlok.length) return
    setHiba(''); setAllapot('Feldolgozás…')
    try {
      setEredmeny(await api.futtatas(fajlok))
      setAllapot('')
    } catch (err) { setHiba(String(err)); setAllapot('') }
  }

  async function valaszKuld(uj) {
    const osszes = { ...valaszok, ...uj }
    setValaszok(osszes)
    try { setEredmeny(await api.valaszokKuldese(eredmeny.id, osszes)) } catch (err) { setHiba(String(err)) }
  }

  const mezoLista = katalogus?.mezok ?? []

  return (
    <main>
      <header>
        <h1>KKV ESG-jelentés asszisztens</h1>
        {rendszer && (
          <div className="rendszer">
            OCR: {rendszer.ocr ? 'elérhető' : 'nem elérhető'} · LLM: {rendszer.llm?.uzenet}
          </div>
        )}
      </header>

      <section className="feltoltes">
        <label>Cégmappa <input type="file" webkitdirectory="" directory="" multiple onChange={feltolt} /></label>
        <label>Fájlok <input type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.xlsx,.json" onChange={feltolt} /></label>
        {allapot && <span className="allapot">{allapot}</span>}
        {hiba && <div className="hiba">{hiba}</div>}
      </section>

      {eredmeny && (
        <>
          <section className="osszegzes">
            <div>Cég: {eredmeny.cegadatok?.cegnev} ({eredmeny.ceg})</div>
            <div>Fájlok: {eredmeny.fajlok.length} · Tételek: {eredmeny.tetelek_szama}</div>
            <a href={api.letoltesUrl(eredmeny.id, 'json')}>kimenet.json</a>
            <a href={api.letoltesUrl(eredmeny.id, 'csv')}>kimenet.csv</a>
          </section>

          {eredmeny.figyelmeztetesek.length > 0 && (
            <section className="hiba">{eredmeny.figyelmeztetesek.map((w) => <div key={w}>{w}</div>)}</section>
          )}

          {eredmeny.anomaliak.length > 0 && (
            <section>
              <h2>Anomáliák</h2>
              <ul>{eredmeny.anomaliak.map((a) => <li key={a.kod}><code>{a.kod}</code> {a.jelentes}</li>)}</ul>
            </section>
          )}

          <Kerdesek kerdesek={eredmeny.kerdesek} onKuld={valaszKuld} />

          <section>
            <h2>Mezők</h2>
            <table>
              <thead>
                <tr><th>Mező</th><th>Megnevezés</th><th>Érték</th><th>Egység</th><th>Képlet</th><th>Forrás</th></tr>
              </thead>
              <tbody>
                {mezoLista.map((m) => {
                  const r = eredmeny.reszletek[m.id]
                  return (
                    <tr key={m.id} className={r ? '' : 'nincs'}>
                      <td>{m.id}</td>
                      <td>{m.megnevezes}</td>
                      <td className="szam">{ertekSzoveg(eredmeny.ertekek[m.id])}</td>
                      <td>{m.mertekegyseg}</td>
                      <td>{r?.keplet}</td>
                      <td>{r?.forrasok?.map((f, i) => <div key={i}>{f.fajl}{f.oldal ? ` (${f.oldal}. o.)` : ''}{f.sor ? ` [${f.sor}. sor]` : ''}</div>)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </section>
        </>
      )}
    </main>
  )
}
