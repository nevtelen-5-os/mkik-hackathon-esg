// PDF-segéd a Forrás panelhez: dokumentum-cache, oldalrenderelés, szövegkeresés.
import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

const docs = new Map()

export function pdfDoc(url) {
  if (!docs.has(url)) {
    const p = pdfjs.getDocument({ url }).promise
    p.catch(() => docs.delete(url))
    docs.set(url, p)
  }
  return docs.get(url)
}

// Normalizálás: minden szóköz (NBSP, keskeny szóköz is) eltűnik, a mínuszjelek egységesek.
const WS = /[\s    ]/
const normChar = (c) => (c === '−' || c === '–' || c === '‒' ? '-' : c)
export const norm = (s) => Array.from(String(s ?? '')).filter((c) => !WS.test(c)).map(normChar).join('').toLowerCase()

// Megkeresi a tűt az oldal szövegében; a találatot elemdobozokra (CSS px) képezi le.
function keres(items, viewport, tu) {
  const t = norm(tu)
  if (!t) return []
  let hay = ''
  const map = [] // hay minden karakteréhez: [elemIndex, karakterIndex az eredeti str-ben]
  items.forEach((it, i) => {
    const s = it.str ?? ''
    for (let k = 0; k < s.length; k++) {
      if (WS.test(s[k])) continue
      hay += normChar(s[k]).toLowerCase()
      map.push([i, k])
    }
  })
  let from = 0
  while (from <= hay.length) {
    const at = hay.indexOf(t, from)
    if (at < 0) return []
    // Ne egy hosszabb szám belsejébe illeszkedjen (pl. "16 703" a "6 703"-ra).
    const elotte = hay[at - 1]
    if (/\d/.test(t[0]) && elotte && /[\d,.]/.test(elotte)) { from = at + 1; continue }
    const per = new Map()
    for (let j = at; j < at + t.length; j++) {
      const [i, k] = map[j]
      const r = per.get(i) ?? [k, k]
      per.set(i, [Math.min(r[0], k), Math.max(r[1], k)])
    }
    const rects = []
    for (const [i, [a, b]] of per) {
      const it = items[i]
      const tx = pdfjs.Util.transform(viewport.transform, it.transform)
      const h = Math.hypot(tx[2], tx[3])
      const w = it.width * viewport.scale
      const len = Math.max(it.str.length, 1)
      const x0 = tx[4] + (w * a) / len
      const x1 = tx[4] + (w * (b + 1)) / len
      rects.push({ x: x0, y: tx[5] - h, w: x1 - x0, h })
    }
    // Soronként összevonva, kis ráhagyással — egy filctoll-csík egy sorra.
    const sorok = []
    for (const r of rects.sort((p, q) => p.y - q.y || p.x - q.x)) {
      const s = sorok.find((o) => Math.abs(o.y - r.y) < r.h * 0.5)
      if (s) { const x1 = Math.max(s.x + s.w, r.x + r.w); s.x = Math.min(s.x, r.x); s.w = x1 - s.x; s.h = Math.max(s.h, r.h) }
      else sorok.push({ ...r })
    }
    return sorok.map((r) => ({ x: r.x - 3, y: r.y - 2, w: r.w + 6, h: r.h + 5 }))
  }
  return []
}

// Egy oldal kirajzolása egy ÚJ vászonra (a hívó cseréli ki, így nincs villanás).
// Visszaad: { canvas, width, height, rects, oldalak }.
export async function rajzol(url, oldal, cssWidth, kiemeles, signal) {
  const doc = await pdfDoc(url)
  const n = Math.min(Math.max(1, oldal || 1), doc.numPages)
  const page = await doc.getPage(n)
  if (signal?.aborted) throw new DOMException('aborted', 'AbortError')
  const base = page.getViewport({ scale: 1 })
  const viewport = page.getViewport({ scale: cssWidth / base.width })
  const dpr = Math.min(window.devicePixelRatio || 1, 3)
  const canvas = document.createElement('canvas')
  canvas.width = Math.floor(viewport.width * dpr)
  canvas.height = Math.floor(viewport.height * dpr)
  canvas.style.width = `${viewport.width}px`
  canvas.style.height = `${viewport.height}px`
  const task = page.render({
    canvasContext: canvas.getContext('2d'),
    viewport,
    transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : null,
  })
  signal?.addEventListener('abort', () => task.cancel())
  const [, text] = await Promise.all([task.promise, kiemeles ? page.getTextContent() : null])
  const rects = kiemeles && text ? keres(text.items, viewport, kiemeles) : []
  return { canvas, width: viewport.width, height: viewport.height, rects, oldalak: doc.numPages, oldal: n }
}
