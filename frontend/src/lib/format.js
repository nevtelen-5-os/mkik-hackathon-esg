// Közös formázók. Magyar számformátum: szóköz ezres elválasztó, vessző tizedes.
export function szam(v, tizedes = 2) {
  if (v === null || v === undefined || v === '') return '–'
  if (typeof v === 'boolean') return v ? 'Igen' : 'Nem'
  if (typeof v !== 'number' || Number.isNaN(v)) return String(v)
  return v.toLocaleString('hu-HU', { minimumFractionDigits: 0, maximumFractionDigits: tizedes })
}

// Egy mező értéke a katalógus szerinti pontossággal (mezok.json: tipus, tizedes).
export function mezoErtek(mezo, v) {
  if (mezo?.tipus === 'logikai') return v === true ? 'Igen' : v === false ? 'Nem' : '–'
  if (mezo?.tipus === 'egesz') return szam(v, 0)
  return szam(v, Math.min(mezo?.tizedes ?? 2, 3))
}

// VSME szakasz a mezők "hivatkozas" mezőjéből, pl. "VSME B3 · kérdőív K03" -> "B3"
export function vsmeSzakasz(mezo) {
  const m = /VSME (B\d+)/.exec(mezo?.hivatkozas ?? '')
  return m ? m[1] : 'Kérdőív'
}

export const SZAKASZ_CIM = {
  B2: 'Szabályzatok', B3: 'Energia és kibocsátás', B5: 'Biodiverzitás', B6: 'Víz',
  B7: 'Hulladék', B8: 'Munkavállalók', B9: 'Munkavédelem', B10: 'Bérezés és képzés',
  B11: 'Korrupció', 'Kérdőív': 'Kiegészítő kérdőív',
}

export const demoFajlUrl = (fajl) => `/demo/01_Kovaszos_Kenyer_Kft/${fajl}`
