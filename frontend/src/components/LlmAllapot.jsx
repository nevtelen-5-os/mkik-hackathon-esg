// LLM-állapot (GET /api/llm): címke a fejlécbe, nem-EU végpontnál piros sáv az alternatívákkal.
import { useEffect, useState } from 'react'
import './llmallapot.css'

export function useLlm() {
  const [llm, setLlm] = useState(null)
  useEffect(() => {
    fetch('/api/llm').then((r) => (r.ok ? r.json() : null)).then(setLlm).catch(() => setLlm(null))
  }, [])
  return llm
}

function cimke(l) {
  if (!l || l.allapot === 'nincs') return { szoveg: 'LLM: ki', szin: 'ki' }
  if (l.allapot === 'nem_eu')
    return l.engedelyezett
      ? { szoveg: `LLM: nem EU · ${l.modell ?? l.hoszt}`, szin: 'rossz' }
      : { szoveg: 'LLM: nem EU – letiltva', szin: 'rossz' }
  const hely = l.allapot === 'eu' ? 'EU' : 'helyi'
  if (l.elerheto === false) return { szoveg: `LLM: ${hely} · nem elérhető`, szin: 'ki' }
  return { szoveg: `LLM: ${hely} · ${l.modell ?? l.hoszt}`, szin: 'jo' }
}

export function LlmCimke({ llm }) {
  const c = cimke(llm)
  return (
    <div className={`privacy llm-${c.szin}`}>
      <span className="dot" /><span className="label">{c.szoveg}</span>
    </div>
  )
}

export function LlmSav({ llm }) {
  if (!llm || llm.allapot !== 'nem_eu') return null
  return (
    <div className="llm-sav" role="alert">
      <strong>{llm.uzenet}</strong>
      {llm.javaslatok?.map((j) => (
        <code key={j.nev}>{j.nev}: {j.parancs ? `${j.parancs} · ` : ''}{j.env}</code>
      ))}
    </div>
  )
}
