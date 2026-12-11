import { useEffect, useState } from 'react'
import { kerdesek as kerdesekLekerese } from '../api.js'
import { szam } from '../lib/format.js'
import './ellenorzes.css'

const kitoltve = (v) => v !== undefined && v !== null && v !== ''

function parseSzam(s) {
  const t = String(s).replace(/\s/g, '').replace(',', '.')
  if (t === '' || t === '-') return undefined
  const n = Number(t)
  return Number.isFinite(n) ? n : undefined
}

function Pipa({ kesz }) {
  return (
    <span className={`ell-pipa${kesz ? ' is-kesz' : ''}`} aria-hidden="true">
      <svg viewBox="0 0 16 16" width="16" height="16">
        <path d="M4.5 8.4l2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth="1.8"
          strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  )
}

// LLM-fogalmazás: /api/futtatas/{id}/kerdesek; amíg folyamatban, újrakérdezés (max. ~2 perc). Hiba esetén a sablon marad.
const LLM_KOZ_MS = 3000
const LLM_MAX_MS = 120000

function useLlmKerdesek(id) {
  const [llm, setLlm] = useState({ id: null, szovegek: {}, modell: null, folyamatban: false })
  useEffect(() => {
    if (!id) return undefined
    let el = false
    let idozito
    const kezdet = Date.now()
    const kor = () => {
      kerdesekLekerese(id).then((v) => {
        if (el) return
        const szovegek = {}
        for (const q of v.kerdesek ?? []) if (q.fogalmazta === 'llm' && q.kerdes) szovegek[q.kulcs] = q.kerdes
        const tovabb = !!v.folyamatban && Date.now() - kezdet < LLM_MAX_MS
        setLlm({ id, szovegek, modell: v.modell ?? null, folyamatban: tovabb })
        if (tovabb) idozito = setTimeout(kor, LLM_KOZ_MS)
      }).catch(() => { if (!el) setLlm({ id, szovegek: {}, modell: null, folyamatban: false }) })
    }
    kor()
    return () => { el = true; clearTimeout(idozito) }
  }, [id])
  return llm.id === id ? llm : { szovegek: {}, modell: null, folyamatban: false }
}

function Kerdes({ q, ertek, onValt, llm }) {
  const [szoveg, setSzoveg] = useState(() => (kitoltve(ertek) ? szam(ertek, 3) : ''))
  const [utolso, setUtolso] = useState(ertek)
  if (ertek !== utolso) {
    setUtolso(ertek)
    if (parseSzam(szoveg) !== ertek) setSzoveg(kitoltve(ertek) ? szam(ertek, 3) : '')
  }
  const kesz = kitoltve(ertek)
  const id = `ell-q-${q.kulcs}`

  return (
    <div className={`ell-kerdes${kesz ? ' is-kesz' : ''}`}>
      <Pipa kesz={kesz} />
      <div className="ell-kerdes-fej">
        <label className="ell-kerdes-szoveg" htmlFor={q.tipus === 'szam' ? id : undefined} id={`${id}-l`}>
          {llm?.szovegek[q.kulcs] ?? q.kerdes}
        </label>
        {llm?.szovegek[q.kulcs] ? (
          <span className="ell-ai">{llm.modell ? `AI-fogalmazás · ${llm.modell}` : 'AI-fogalmazás'}</span>
        ) : llm?.folyamatban ? (
          <span className="ell-ai">AI-fogalmazás folyamatban</span>
        ) : null}
      </div>
      <div className="ell-kerdes-valasz">
        {q.tipus === 'igen_nem' ? (
          <div className="ell-szegmens" role="radiogroup" aria-labelledby={`${id}-l`}>
            {[[true, 'Igen'], [false, 'Nem']].map(([v, felirat]) => (
              <button key={felirat} type="button" role="radio" aria-checked={ertek === v}
                className={ertek === v ? 'is-on' : ''} onClick={() => onValt(v)}>
                {felirat}
              </button>
            ))}
          </div>
        ) : (
          <div className="ell-mezo">
            <input id={id} type="text" inputMode="decimal" autoComplete="off" placeholder="0"
              className="num" value={szoveg}
              onChange={(e) => { setSzoveg(e.target.value); onValt(parseSzam(e.target.value)) }} />
            {q.egyseg && <span className="ell-egyseg">{q.egyseg}</span>}
          </div>
        )}
      </div>
    </div>
  )
}

export default function Ellenorzes({ eredmeny, mezok, valaszok, onJavit, onValasz, onForras, onLepes }) {
  const anomaliak = eredmeny.anomaliak ?? []
  const kerdesek = eredmeny.kerdesek ?? []
  const nev = (id) => mezok.find((m) => m.id === id)?.megnevezes ?? id
  const llm = useLlmKerdesek(kerdesek.length > 0 ? eredmeny.id : null)

  const valaszolt = (q) => kitoltve(valaszok[q.kulcs])
  const nyitottMezok = new Set(kerdesek.filter((q) => !q.anomalia && !valaszolt(q)).map((q) => q.mezo))
  const osszes = mezok.length
  const kesz = osszes - nyitottMezok.size
  const megvalaszolt = kerdesek.filter(valaszolt).length
  const hatra = kerdesek.length - megvalaszolt

  function valt(q, v) {
    onValasz(q.kulcs, v)
    if (!q.anomalia) onJavit(q.mezo, v)
  }

  function mintak() {
    kerdesek.forEach((q) => valt(q, q.valasz))
  }

  const anomaliaKerdes = (kod) => kerdesek.filter((q) => q.anomalia === kod)
  const sima = kerdesek.filter((q) => !q.anomalia || !anomaliak.some((a) => a.kod === q.anomalia))

  return (
    <div className="ell">
      <header className="ell-fej">
        <h1>{eredmeny.cegadatok?.cegnev ?? 'Ellenőrzés'}</h1>
        <p className="num">
          {hatra > 0 ? `${osszes} adatból ${kesz} kész. ${hatra} kérdés maradt.` : `Mind a ${osszes} adat kész.`}
        </p>
      </header>

      {anomaliak.length > 0 && (
        <section className="ell-blokk" aria-labelledby="ell-elteresek">
          <div className="ell-blokk-fej">
            <h2 id="ell-elteresek">Eltérések</h2>
          </div>
          <div className="ell-kartyak">
            {anomaliak.map((a) => (
              <article key={a.kod} className="ell-kartya">
                <div className="ell-kartya-test">
                  <h3>
                    <span className={`ell-pont ell-pont-${a.sulyossag === 'figyelem' ? 'warn' : 'info'}`}
                      aria-label={a.sulyossag === 'figyelem' ? 'Figyelem' : 'Tájékoztatás'} />
                    {a.cim}
                  </h3>
                  <p>{a.leiras}</p>
                  <ul className="ell-chipek" aria-label="Érintett adatok">
                    {a.mezok.map((id) => <li key={id}>{nev(id)}</li>)}
                  </ul>
                  <button type="button" className="btn ell-forras-gomb"
                    onClick={() => onForras(a.mezok[0], a.forras)}>
                    Megnézem a számlán
                  </button>
                </div>
                {anomaliaKerdes(a.kod).map((q) => (
                  <div key={q.kulcs} className="ell-kartya-kerdes">
                    <Kerdes q={q} ertek={valaszok[q.kulcs]} onValt={(v) => valt(q, v)} llm={llm} />
                  </div>
                ))}
              </article>
            ))}
          </div>
        </section>
      )}

      <section className="ell-blokk" aria-labelledby="ell-kerdesek">
        <div className="ell-blokk-fej">
          <h2 id="ell-kerdesek">Kérdések</h2>
          <span className="ell-haladas num" aria-live="polite">{megvalaszolt} / {kerdesek.length}</span>
          {hatra > 0 && (
            <button type="button" className="btn btn-ghost ell-minta" onClick={mintak}>
              Mintaválaszok kitöltése
            </button>
          )}
        </div>
        <div className="ell-lista">
          {sima.map((q) => (
            <Kerdes key={q.kulcs} q={q} ertek={valaszok[q.kulcs]} onValt={(v) => valt(q, v)} llm={llm} />
          ))}
        </div>
      </section>

      <div className="ell-lab">
        {hatra > 0 && <span className="ell-lab-info num">{hatra} kérdés megválaszolatlan</span>}
        <button type="button" className="btn btn-primary ell-tovabb" onClick={() => onLepes('jelentes')}>
          Tovább a jelentéshez
        </button>
      </div>
    </div>
  )
}
