// Pure tuning math for the map editor. Each op takes the map cells + a selection and
// returns a list of cell changes (row/col/value) to apply. Industry-standard ops:
// set / add / multiply-% / interpolate (H/V/both) / smooth, plus TSV clipboard.
import type { CellChange, DecodedMap } from './api'

export interface Cell {
  r: number
  c: number
}
export interface Sel {
  r0: number
  c0: number
  r1: number
  c1: number
}

export function normSel(a: Cell, b: Cell): Sel {
  return {
    r0: Math.min(a.r, b.r),
    c0: Math.min(a.c, b.c),
    r1: Math.max(a.r, b.r),
    c1: Math.max(a.c, b.c),
  }
}

export function inSel(sel: Sel, r: number, c: number): boolean {
  return r >= sel.r0 && r <= sel.r1 && c >= sel.c0 && c <= sel.c1
}

function* cells(sel: Sel): Generator<Cell> {
  for (let r = sel.r0; r <= sel.r1; r++) for (let c = sel.c0; c <= sel.c1; c++) yield { r, c }
}

const round1 = (v: number) => Math.round(v * 10) / 10

export function opSet(map: DecodedMap, sel: Sel, x: number): CellChange[] {
  const out: CellChange[] = []
  for (const { r, c } of cells(sel)) out.push({ row: r, col: c, value: round1(x) })
  return out
}

export function opAdd(map: DecodedMap, sel: Sel, x: number): CellChange[] {
  const out: CellChange[] = []
  for (const { r, c } of cells(sel)) {
    const cur = map.cells[r][c]
    if (cur == null) continue
    out.push({ row: r, col: c, value: round1(cur + x) })
  }
  return out
}

export function opMulPct(map: DecodedMap, sel: Sel, pct: number): CellChange[] {
  const out: CellChange[] = []
  const k = 1 + pct / 100
  for (const { r, c } of cells(sel)) {
    const cur = map.cells[r][c]
    if (cur == null) continue
    out.push({ row: r, col: c, value: round1(cur * k) })
  }
  return out
}

function lerp(a: number, b: number, t: number) {
  return a + (b - a) * t
}

// Interpolate: 'h' = each row across columns; 'v' = each column down rows; 'both' = bilinear
// from the 4 selection corners. Endpoints (edges) are kept; interior is filled.
export function opInterpolate(map: DecodedMap, sel: Sel, mode: 'h' | 'v' | 'both'): CellChange[] {
  const out: CellChange[] = []
  const g = map.cells
  const num = (v: number | null) => (v == null ? 0 : v)
  if (mode === 'h') {
    for (let r = sel.r0; r <= sel.r1; r++) {
      const a = num(g[r][sel.c0])
      const b = num(g[r][sel.c1])
      const span = sel.c1 - sel.c0 || 1
      for (let c = sel.c0 + 1; c < sel.c1; c++)
        out.push({ row: r, col: c, value: round1(lerp(a, b, (c - sel.c0) / span)) })
    }
  } else if (mode === 'v') {
    for (let c = sel.c0; c <= sel.c1; c++) {
      const a = num(g[sel.r0][c])
      const b = num(g[sel.r1][c])
      const span = sel.r1 - sel.r0 || 1
      for (let r = sel.r0 + 1; r < sel.r1; r++)
        out.push({ row: r, col: c, value: round1(lerp(a, b, (r - sel.r0) / span)) })
    }
  } else {
    const tl = num(g[sel.r0][sel.c0]), tr = num(g[sel.r0][sel.c1])
    const bl = num(g[sel.r1][sel.c0]), br = num(g[sel.r1][sel.c1])
    const rs = sel.r1 - sel.r0 || 1
    const cs = sel.c1 - sel.c0 || 1
    for (const { r, c } of cells(sel)) {
      const tv = lerp(tl, tr, (c - sel.c0) / cs)
      const bv = lerp(bl, br, (c - sel.c0) / cs)
      out.push({ row: r, col: c, value: round1(lerp(tv, bv, (r - sel.r0) / rs)) })
    }
  }
  return out
}

// Weighted 3-point smoothing within the selection (directional).
export function opSmooth(map: DecodedMap, sel: Sel, mode: 'h' | 'v' | 'both'): CellChange[] {
  const out: CellChange[] = []
  const g = map.cells
  const at = (r: number, c: number) => g[r]?.[c]
  for (const { r, c } of cells(sel)) {
    const cur = at(r, c)
    if (cur == null) continue
    let sum = cur * 2
    let w = 2
    const neigh: [number, number][] = []
    if (mode !== 'v') neigh.push([r, c - 1], [r, c + 1])
    if (mode !== 'h') neigh.push([r - 1, c], [r + 1, c])
    for (const [nr, nc] of neigh) {
      if (!inSel(sel, nr, nc)) continue
      const nv = at(nr, nc)
      if (nv == null) continue
      sum += nv
      w += 1
    }
    out.push({ row: r, col: c, value: round1(sum / w) })
  }
  return out
}

export function selToTSV(map: DecodedMap, sel: Sel): string {
  const lines: string[] = []
  for (let r = sel.r0; r <= sel.r1; r++) {
    const row: string[] = []
    for (let c = sel.c0; c <= sel.c1; c++) {
      const v = map.cells[r][c]
      row.push(v == null ? '' : String(v))
    }
    lines.push(row.join('\t'))
  }
  return lines.join('\n')
}

export function tsvToChanges(map: DecodedMap, anchor: Cell, tsv: string): CellChange[] {
  const out: CellChange[] = []
  const rows = tsv.replace(/\r/g, '').replace(/\n$/, '').split('\n')
  rows.forEach((line, dr) => {
    line.split('\t').forEach((tok, dc) => {
      const r = anchor.r + dr
      const c = anchor.c + dc
      if (r >= map.rows || c >= map.cols) return
      const t = tok.trim()
      if (t === '') return
      const v = Number(t)
      if (Number.isFinite(v)) out.push({ row: r, col: c, value: round1(v) })
    })
  })
  return out
}
