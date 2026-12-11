import { useEffect, useMemo, useRef, useState } from 'react'
import kerdoiv from '../demo/kerdoiv.json'
import { fajlNev, gepiCsv, gepiErtekek, gepiJson } from './gepi.js'
import { kerdoivHtml, riportHtml } from './riport.js'
import './export.css'

function letolt(szoveg, nev, tipus) {
  const blob = new Blob([szoveg], { type: tipus })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nev
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// Rejtett iframe-be írt HTML nyomtatása (Mentés PDF-ként). Nincs felugró ablak.
function nyomtat(html) {
  const keret = document.createElement('iframe')
  keret.setAttribute('aria-hidden', 'true')
  keret.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden'
  document.body.appendChild(keret)
  const doc = keret.contentDocument
  doc.open()
  doc.write(html)
  doc.close()
  const indit = () => {
    const w = keret.contentWindow
    w.focus()
    w.print()
    setTimeout(() => keret.remove(), 60000)
  }
  const fontok = doc.fonts?.ready ?? Promise.resolve()
  fontok.then(() => setTimeout(indit, 50))
}

export default function ExportMenu({ eredmeny, mezok, ertekek }) {
  const [nyitva, setNyitva] = useState(false)
  const gyoker = useRef(null)
  const hianyzik = useMemo(() => gepiErtekek(mezok ?? [], ertekek).hianyzik, [mezok, ertekek])

  useEffect(() => {
    if (!nyitva) return
    const kattint = (e) => { if (!gyoker.current?.contains(e.target)) setNyitva(false) }
    const billentyu = (e) => { if (e.key === 'Escape') setNyitva(false) }
    document.addEventListener('mousedown', kattint)
    document.addEventListener('keydown', billentyu)
    return () => {
      document.removeEventListener('mousedown', kattint)
      document.removeEventListener('keydown', billentyu)
    }
  }, [nyitva])

  if (!eredmeny || !mezok) return null

  const pontok = [
    { id: 'pdf', cim: 'Jelentés (PDF)', al: 'VSME B1–B11, a megrendelőnek',
      fut: () => nyomtat(riportHtml(eredmeny, mezok, ertekek)) },
    { id: 'kerdoiv', cim: 'Beszállítói kérdőív (PDF)', al: `Kitöltve, ${kerdoiv.kerdesek.length} kérdés`,
      fut: () => nyomtat(kerdoivHtml(eredmeny, mezok, ertekek, kerdoiv)) },
    { elvalaszto: true },
    { id: 'json', cim: 'Gépi beadandó (JSON)', al: fajlNev(eredmeny, 'json'), figy: true,
      fut: () => letolt(gepiJson(eredmeny, mezok, ertekek).szoveg, fajlNev(eredmeny, 'json'), 'application/json;charset=utf-8') },
    { id: 'csv', cim: 'Gépi beadandó (CSV)', al: fajlNev(eredmeny, 'csv'), figy: true,
      fut: () => letolt('﻿' + gepiCsv(eredmeny, mezok, ertekek).szoveg, fajlNev(eredmeny, 'csv'), 'text/csv;charset=utf-8') },
  ]

  return (
    <div className="exp" ref={gyoker}>
      <button className="btn btn-primary exp-gomb" aria-haspopup="menu" aria-expanded={nyitva}
        onClick={() => setNyitva((n) => !n)}>
        Letöltés
        <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5 5 6.5 8 3.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button>
      {nyitva && (
        <div className="exp-menu" role="menu">
          {pontok.map((p, i) => p.elvalaszto ? <div key={i} className="exp-sep" role="separator" /> : (
            <button key={p.id} role="menuitem" className="exp-pont"
              onClick={() => { setNyitva(false); p.fut() }}>
              <span className="exp-cim">
                {p.cim}
                {p.figy && hianyzik.length > 0 && (
                  <span className="exp-figy" title={`Hiányzó mezők: ${hianyzik.join(', ')}`}>{hianyzik.length} hiányzik</span>
                )}
              </span>
              <span className="exp-al">{p.al}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
