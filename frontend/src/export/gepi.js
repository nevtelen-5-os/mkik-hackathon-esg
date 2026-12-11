// Gépi beadandó (MKIK-ESG-2026) – tiszta függvények, böngésző és Node alatt is futnak.
// Formátum: csomag/MKIK_ESG_versenyzoi_csomag/kimeneti_formatum/FORMATUM.md

export const FORMATUM = 'MKIK-ESG-2026'

// Egy érték a mező típusára hozva. Érvénytelen / üres -> undefined.
export function normalizal(mezo, v) {
  if (v === null || v === undefined || v === '') return undefined
  const tipus = mezo?.tipus
  if (tipus === 'logikai') {
    if (typeof v === 'boolean') return v
    const s = String(v).trim().toLowerCase()
    if (['igen', 'true', '1', 'i'].includes(s)) return true
    if (['nem', 'false', '0', 'n'].includes(s)) return false
    return undefined
  }
  let n = v
  if (typeof n === 'boolean') return undefined
  if (typeof n !== 'number') {
    const s = String(n).replace(/[\s  ]/g, '').replace(',', '.')
    if (s === '' || !/^[-+]?\d*\.?\d+(e[-+]?\d+)?$/i.test(s)) return undefined
    n = Number(s)
  }
  if (!Number.isFinite(n)) return undefined
  if (tipus === 'egesz') return Math.round(n)
  return n
}

// Az 54 mező normalizált értékei a katalógus sorrendjében + a hiányzók listája.
export function gepiErtekek(mezok, ertekek) {
  const ki = {}
  const hianyzik = []
  for (const m of mezok) {
    const v = normalizal(m, ertekek?.[m.id])
    if (v === undefined) hianyzik.push(m.id)
    else ki[m.id] = v
  }
  return { ertekek: ki, hianyzik }
}

export function anomaliaKodok(eredmeny) {
  const kodok = (eredmeny?.anomaliak ?? []).map((a) => (typeof a === 'string' ? a : a?.kod)).filter(Boolean)
  return [...new Set(kodok)]
}

export function cegAzonosito(eredmeny) {
  return String(eredmeny?.ceg ?? '').padStart(2, '0')
}

export function targyev(eredmeny) {
  return eredmeny?.cegadatok?.targyev ?? 2025
}

export function fajlNev(eredmeny, kiterjesztes) {
  return `esg_${cegAzonosito(eredmeny)}_${targyev(eredmeny)}.${kiterjesztes}`
}

// Rövid forrásszöveg mezőnként (nem kötelező, a zsűri szúrópróbájához).
function forrasSzoveg(reszlet) {
  if (!reszlet) return null
  const fajlok = [...new Set((reszlet.forrasok ?? []).map((f) => f.fajl).filter(Boolean))]
  const reszek = []
  if (reszlet.keplet) reszek.push(reszlet.keplet)
  if (fajlok.length) reszek.push(fajlok.length > 4 ? `${fajlok.slice(0, 4).join(', ')} (+${fajlok.length - 4})` : fajlok.join(', '))
  return reszek.length ? reszek.join(' – ') : null
}

export function gepiJson(eredmeny, mezok, ertekek) {
  const { ertekek: ki, hianyzik } = gepiErtekek(mezok, ertekek)
  const forrasok = {}
  for (const m of mezok) {
    const s = forrasSzoveg(eredmeny?.reszletek?.[m.id])
    if (s && m.id in ki) forrasok[m.id] = s
  }
  const obj = {
    formatum: FORMATUM,
    ceg: cegAzonosito(eredmeny),
    ertekek: ki,
    anomaliak: anomaliaKodok(eredmeny),
    forrasok,
  }
  return { szoveg: JSON.stringify(obj, null, 2) + '\n', hianyzik, obj }
}

// Szám tizedesvesszővel, teljes pontossággal (kerekítés nélkül beküldhető).
function csvSzam(n) {
  return String(n).replace('.', ',')
}

const tisztit = (s) => String(s ?? '').replace(/[;\r\n]+/g, ' ').trim()

export function gepiCsv(eredmeny, mezok, ertekek) {
  const { ertekek: ki, hianyzik } = gepiErtekek(mezok, ertekek)
  const sorok = [`#formatum;${FORMATUM}`, `#ceg;${cegAzonosito(eredmeny)}`, 'mezo;ertek;megnevezes;mertekegyseg;tizedes']
  for (const m of mezok) {
    const v = ki[m.id]
    const ertek = v === undefined ? '' : typeof v === 'boolean' ? (v ? 'igen' : 'nem') : csvSzam(v)
    const tizedes = m.tipus === 'logikai' ? '' : (m.tizedes ?? '')
    sorok.push([m.id, ertek, tisztit(m.megnevezes), tisztit(m.mertekegyseg || '–'), tizedes].join(';'))
  }
  sorok.push(`#anomaliak;${anomaliaKodok(eredmeny).join(',')}`)
  return { szoveg: sorok.join('\r\n') + '\r\n', hianyzik }
}
