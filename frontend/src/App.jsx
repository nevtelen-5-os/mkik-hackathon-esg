import { useEffect, useMemo, useState } from 'react'
import mezoKatalogus from './demo/mezok.json'
import Feltoltes from './screens/Feltoltes.jsx'
import Ellenorzes from './screens/Ellenorzes.jsx'
import Jelentes from './screens/Jelentes.jsx'
import ForrasPanel from './components/ForrasPanel.jsx'
import ExportMenu from './export/ExportMenu.jsx'

const LEPESEK = [
  { id: 'feltoltes', cim: 'Feltöltés' },
  { id: 'ellenorzes', cim: 'Ellenőrzés' },
  { id: 'jelentes', cim: 'Jelentés' },
]

export default function App() {
  const [lepes, setLepes] = useState('feltoltes')
  const [eredmeny, setEredmeny] = useState(null)
  // A felhasználó kézi javításai: { [mezoId]: ertek }. Az eredeti érték megmarad az eredmeny.ertekek-ben.
  const [javitasok, setJavitasok] = useState({})
  // Válaszok a hiánypótló kérdésekre: { [kulcs]: ertek }
  const [valaszok, setValaszok] = useState({})
  // Nyitott forrás: { mezoId, forras } vagy null
  const [forras, setForras] = useState(null)

  useEffect(() => { window.scrollTo(0, 0) }, [lepes])

  const mezok = mezoKatalogus.mezok
  const ertekek = useMemo(() => ({ ...(eredmeny?.ertekek ?? {}), ...javitasok }), [eredmeny, javitasok])

  const elerheto = { feltoltes: true, ellenorzes: !!eredmeny, jelentes: !!eredmeny }

  function kesz(e) {
    setEredmeny(e)
    setJavitasok({})
    setValaszok({})
    setLepes('ellenorzes')
  }

  const kozos = {
    eredmeny, mezok, ertekek, javitasok, valaszok,
    onJavit: (id, v) => setJavitasok((j) => {
      const u = { ...j }
      if (v === undefined || v === eredmeny.ertekek[id]) delete u[id]; else u[id] = v
      return u
    }),
    onValasz: (kulcs, v) => setValaszok((x) => ({ ...x, [kulcs]: v })),
    onForras: (mezoId, f) => setForras({ mezoId, forras: f }),
    onLepes: setLepes,
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand"><img src="/mkik-logo.png" alt="Magyar Kereskedelmi és Iparkamara" /><span className="sep" /><span className="nev">ESG-jelentés</span></div>
        <nav className="steps" aria-label="Lépések">
          {LEPESEK.map((l, i) => (
            <button key={l.id} className="step" disabled={!elerheto[l.id]}
              aria-current={lepes === l.id ? 'step' : undefined} onClick={() => setLepes(l.id)}>
              {l.cim}
            </button>
          ))}
        </nav>
        <div className="privacy" title="A dokumentumok ezen a gépen maradnak. Nincs külső MI-szolgáltatás.">
          <span className="dot" /><span className="label">Helyi</span>
        </div>
      </header>

      <section className="hero">
        <div className="hero-in">
          <div className="hero-sor">
            <div>
              <p className="kicker">Magyar Kereskedelmi és Iparkamara</p>
              <h1>{eredmeny?.cegadatok?.cegnev ?? 'KKV ESG-jelentés'}</h1>
            </div>
            {lepes === 'jelentes' && eredmeny && <ExportMenu eredmeny={eredmeny} mezok={mezok} ertekek={ertekek} />}
          </div>
          {eredmeny && (
            <div className="facts">
              <div><span>Dokumentum</span><b>{eredmeny.fajlok.length}</b></div>
              <div><span>Adat</span><b>{mezok.length}</b></div>
              <div><span>Eltérés</span><b>{eredmeny.anomaliak.length}</b></div>
              <div><span>Tárgyév</span><b>{eredmeny.cegadatok?.targyev ?? 2025}</b></div>
            </div>
          )}
        </div>
      </section>

      <main className="page">
        {lepes === 'feltoltes' && <Feltoltes onKesz={kesz} />}
        {lepes === 'ellenorzes' && eredmeny && <Ellenorzes {...kozos} />}
        {lepes === 'jelentes' && eredmeny && <Jelentes {...kozos} />}
      </main>

      <footer className="disclaimer">MI-vel készült, nem szakértői tanács.</footer>

      {forras && eredmeny && (
        <ForrasPanel
          mezo={mezok.find((m) => m.id === forras.mezoId)}
          reszlet={eredmeny.reszletek[forras.mezoId]}
          ertek={ertekek[forras.mezoId]}
          forras={forras.forras}
          onValt={(f) => setForras({ ...forras, forras: f })}
          onClose={() => setForras(null)}
        />
      )}
    </div>
  )
}
