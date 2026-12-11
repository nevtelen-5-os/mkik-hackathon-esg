// Bónusz: fejlesztési javaslatok, támogatások, előző évi összevetés. API: backend/esg/bonusz/api.py
import { useEffect, useState } from 'react'
import { szam } from '../lib/format.js'
import './javaslatok.css'

const alap = (id) => `/api/futtatas/${id}/bonusz`

async function json(r) {
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  return r.json()
}

function Hatas({ h }) {
  if (!h) return '–'
  return (
    <>
      {h.mennyiseg != null && <div className="num">{szam(h.mennyiseg, 1)} {h.egyseg}</div>}
      {h.tco2e ? <div className="num">{szam(h.tco2e, 2)} tCO2e/év</div> : null}
      {h.ft ? <div className="num">{szam(h.ft, 0)} Ft/év</div> : null}
      {h.keplet && <div className="jv-kis">{h.keplet}</div>}
    </>
  )
}

export default function Javaslatok({ id }) {
  const [adat, setAdat] = useState(null)
  const [hiba, setHiba] = useState(null)

  useEffect(() => {
    if (!id) return
    fetch(alap(id)).then(json).then(setAdat).catch((e) => setHiba(e.message))
  }, [id])

  async function elozo(e) {
    const f = e.target.files?.[0]
    if (!f) return
    const fd = new FormData()
    fd.append('fajl', f, f.name)
    try { setAdat(await fetch(`${alap(id)}/elozo`, { method: 'POST', body: fd }).then(json)); setHiba(null) }
    catch (err) { setHiba(err.message) }
    e.target.value = ''
  }

  if (!id || (!adat && !hiba)) return null
  const tam = Object.fromEntries((adat?.tamogatasok ?? []).map((t) => [t.id, t]))
  const ev = adat?.evek_osszevetese

  return (
    <section className="jl-szakasz jv" aria-labelledby="sz-javaslatok">
      <h2 id="sz-javaslatok">Fejlesztési javaslatok és támogatások</h2>
      {hiba && <p className="jv-hiba">{hiba}</p>}
      {adat && (
        <>
          <p className="jv-meta">
            {adat.cegmeret.megnevezes} · M01 = {adat.cegmeret.letszam} fő
            <a className="btn btn-ghost" href={`/api/futtatas/${id}/bonusz.csv`}>CSV</a>
          </p>
          <div className="jv-gorget">
            <table className="jv-tabla">
              <thead><tr><th>Javaslat</th><th>Kiváltó adat</th><th>Becsült hatás</th><th>Támogatás</th></tr></thead>
              <tbody>
                {adat.javaslatok.map((j) => (
                  <tr key={j.id}>
                    <td>{j.cim}<div className="jv-kis">{j.terulet}</div></td>
                    <td>{j.kivalto_adat.map((x) => (
                      <div key={x.mezo}><span className="jl-id">{x.mezo}</span> <span className="num">{szam(x.ertek, 3)}</span> {x.mertekegyseg && x.mertekegyseg !== '–' ? x.mertekegyseg : ''} <span className="jv-kis">{x.feltetel}</span></div>
                    ))}</td>
                    <td><Hatas h={j.hatas} /></td>
                    <td>{j.tamogatasok.map((t) => (
                      <div key={t}><a href={tam[t].forras_url} target="_blank" rel="noreferrer">{tam[t].nev}</a>
                        <div className="jv-kis">{tam[t].allapot}{tam[t].kamarai ? ' · kamarai' : ''}</div></div>
                    ))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3 className="jv-al">Előző év</h3>
          <label className="btn jv-feltolt">
            Előző évi kimenet (JSON)
            <input type="file" accept=".json,application/json" onChange={elozo} hidden />
          </label>
          {ev?.van_adat ? (
            <div className="jv-gorget">
              <table className="jv-tabla">
                <thead><tr><th>Mező</th><th>{ev.elozo_ev}</th><th>{ev.targyev}</th><th>Változás</th><th>%</th></tr></thead>
                <tbody>
                  {ev.sorok.map((s) => (
                    <tr key={s.mezo}>
                      <td><span className="jl-id">{s.mezo}</span> {s.megnevezes}</td>
                      <td className="num">{szam(s.elozo, 3)}</td>
                      <td className="num">{szam(s.aktualis, 3)} {s.mertekegyseg}</td>
                      <td className="num">{szam(s.valtozas, 3)}</td>
                      <td className="num">{s.valtozas_szazalek == null ? '–' : `${szam(s.valtozas_szazalek, 1)} %`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="jv-kis">Nincs előző évi adat.</p>}
        </>
      )}
    </section>
  )
}
