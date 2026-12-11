// Backend API kliens. Szerződés: backend/esg/api/szerver.py, docs/ADATSZERZODES.md
async function json(r) {
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  return r.json()
}

export const allapot = () => fetch('/api/allapot').then(json)
export const mezok = () => fetch('/api/mezok').then(json)

export function futtatas(fileList, valaszok) {
  const fd = new FormData()
  for (const f of fileList) fd.append('fajlok', f, f.webkitRelativePath || f.name)
  if (valaszok) fd.append('valaszok', JSON.stringify(valaszok))
  return fetch('/api/futtatas', { method: 'POST', body: fd }).then(json)
}

export const valaszokKuldese = (id, valaszok) =>
  fetch(`/api/futtatas/${id}/valaszok`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(valaszok),
  }).then(json)

export const kerdesek = (id) => fetch(`/api/futtatas/${id}/kerdesek`).then(json)
export const jelentes = (id) => fetch(`/api/futtatas/${id}/jelentes`).then(json)
export const torles = (id) => fetch(`/api/futtatas/${id}`, { method: 'DELETE' }).then(json)
export const letoltesUrl = (id, tipus) => `/api/futtatas/${id}/kimenet.${tipus}`
