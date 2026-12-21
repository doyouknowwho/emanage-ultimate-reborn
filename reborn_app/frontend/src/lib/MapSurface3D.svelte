<script lang="ts">
  import { api, type DecodedMap } from './api'

  // 3D surface view with editing.
  //  - Naviguer : glisser = pivoter, Ctrl+glisser = pan, molette = zoom
  //  - Sélection : glisser un cadre (marquee) sélectionne plusieurs cellules ; Ctrl+clic ajoute/retire ;
  //    puis =, −1/+1, ×% s'appliquent à TOUTE la sélection
  //  - Sculpt : pinceau (rayon + falloff doux), clic-glisser ↕ = raise/lower (grab), commit en un undo
  let { map, onMapUpdate }: { map: DecodedMap; onMapUpdate: (m: DecodedMap) => void } = $props()

  let canvas: HTMLCanvasElement | undefined = $state()
  let yaw = $state(-0.6)
  let pitch = $state(0.9)
  let zoom = $state(1)
  let panX = $state(0)
  let panY = $state(0)
  let mode = $state<'orbit' | 'select' | 'sculpt'>('orbit')
  let brush = $state(1)
  let selCells = $state<string[]>([])
  let selValue = $state('')
  let redrawTick = $state(0)
  let boxing = $state(false)
  let boxStart = $state({ x: 0, y: 0 })
  let boxEnd = $state({ x: 0, y: 0 })

  let drag = false
  let lastX = 0
  let lastY = 0
  let sculpting = false
  let sculptStart: (number | null)[][] | null = null
  let sculptCenter: { r: number; c: number } | null = null
  let dragStartY = 0
  let draft: (number | null)[][] | null = null

  const NEUTRAL: [number, number, number] = [42, 47, 59]
  const HOT: [number, number, number] = [220, 38, 38]
  const COLD: [number, number, number] = [37, 99, 235]
  const lerp = (a: number, b: number, t: number) => a + (b - a) * t
  const fmt = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(1))
  const key = (r: number, c: number) => `${r},${c}`

  function color(v: number, diverging: boolean, bound: number, min: number, span: number): string {
    let target: [number, number, number]
    let t: number
    if (diverging) { target = v >= 0 ? HOT : COLD; t = Math.min(1, Math.abs(v) / bound) }
    else { target = HOT; t = (v - min) / span }
    const c = NEUTRAL.map((x, i) => Math.round(lerp(x, target[i], Math.min(1, Math.max(0, t)))))
    return `rgb(${c[0]},${c[1]},${c[2]})`
  }

  function projector() {
    const cv = canvas!
    const W = cv.clientWidth, H = cv.clientHeight
    const cells = draft ?? map.cells
    const rows = map.rows, cols = map.cols
    let mn = Infinity, mx = -Infinity
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) { const v = cells[r][c]; if (v != null) { if (v < mn) mn = v; if (v > mx) mx = v } }
    const min = isFinite(mn) ? mn : 0, max = isFinite(mx) ? mx : 0
    const diverging = min < 0
    const bound = Math.max(Math.abs(min), Math.abs(max)) || 1
    const span = (max - min) || 1
    const norm = (v: number) => (diverging ? v / bound : (v - min) / span - 0.5) * 5
    const cx = (cols - 1) / 2, cz = (rows - 1) / 2
    const cosY = Math.cos(yaw), sinY = Math.sin(yaw), cosP = Math.cos(pitch), sinP = Math.sin(pitch)
    const scale = (Math.min(W, H) / Math.max(rows, cols)) * 0.62 * zoom
    const project = (c: number, v: number, r: number) => {
      const px = c - cx, pz = r - cz
      const x1 = px * cosY - pz * sinY
      const z1 = px * sinY + pz * cosY
      const y2 = v * cosP - z1 * sinP
      const z2 = v * sinP + z1 * cosP
      return { sx: W / 2 + x1 * scale + panX, sy: H / 2 - y2 * scale + panY, depth: z2 }
    }
    return { W, H, cells, rows, cols, min, max, diverging, bound, span, norm, project }
  }

  function draw() {
    const cv = canvas
    if (!cv) return
    const ctx = cv.getContext('2d')
    if (!ctx) return
    const W = (cv.width = cv.clientWidth)
    const H = (cv.height = cv.clientHeight)
    ctx.clearRect(0, 0, W, H)
    const { cells, rows, cols, min, span, diverging, bound, norm, project } = projector()

    type Quad = { pts: { sx: number; sy: number }[]; depth: number; fill: string }
    const quads: Quad[] = []
    for (let r = 0; r < rows - 1; r++) {
      for (let c = 0; c < cols - 1; c++) {
        const vs = [cells[r][c], cells[r][c + 1], cells[r + 1][c + 1], cells[r + 1][c]]
        const nums = vs.map((v) => (v == null ? 0 : v))
        const ps = [project(c, norm(nums[0]), r), project(c + 1, norm(nums[1]), r), project(c + 1, norm(nums[2]), r + 1), project(c, norm(nums[3]), r + 1)]
        const avg = (nums[0] + nums[1] + nums[2] + nums[3]) / 4
        quads.push({ pts: ps, depth: (ps[0].depth + ps[1].depth + ps[2].depth + ps[3].depth) / 4, fill: vs.some((v) => v == null) ? 'rgba(40,44,56,0.35)' : color(avg, diverging, bound, min, span) })
      }
    }
    quads.sort((a, b) => a.depth - b.depth)
    ctx.lineWidth = 0.5
    ctx.strokeStyle = 'rgba(0,0,0,0.35)'
    for (const q of quads) {
      ctx.beginPath()
      ctx.moveTo(q.pts[0].sx, q.pts[0].sy)
      for (let i = 1; i < q.pts.length; i++) ctx.lineTo(q.pts[i].sx, q.pts[i].sy)
      ctx.closePath()
      ctx.fillStyle = q.fill
      ctx.fill()
      ctx.stroke()
    }

    let floor = Infinity
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) { const v = cells[r][c]; if (v != null) floor = Math.min(floor, norm(v)) }
    if (!isFinite(floor)) floor = 0
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.font = '9px system-ui'
    ctx.fillStyle = 'rgba(255,255,255,0.82)'
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) { const v = cells[r][c]; if (v == null) continue; const p = project(c, norm(v), r); ctx.fillText(fmt(v), p.sx, p.sy - 6) }
    ctx.font = '10px system-ui'
    ctx.fillStyle = '#7fb6ff'
    for (let c = 0; c < cols; c++) { const p = project(c, floor, rows - 1 + 0.5); ctx.fillText(String(map.colAxis[c]), p.sx, p.sy) }
    ctx.fillStyle = '#8ee0b0'
    for (let r = 0; r < rows; r++) { const p = project(-0.7, floor, r); ctx.fillText(String(map.rowAxis[r]), p.sx, p.sy) }
    ctx.font = '11px system-ui'
    ctx.fillStyle = 'rgba(190,195,205,0.95)'
    const rpmT = project((cols - 1) / 2, floor, rows - 1 + 1.4); ctx.fillText('RPM', rpmT.sx, rpmT.sy)
    const loadT = project(-1.7, floor, (rows - 1) / 2); ctx.fillText(map.rowUnit, loadT.sx, loadT.sy)

    // selected cells — box must wrap the value LABEL, which is drawn at (sx, sy-6)
    // with the 9px font, centered. Match the font/anchor and size to the text width.
    if (selCells.length) {
      ctx.strokeStyle = '#ffffff'
      ctx.lineWidth = 2
      ctx.font = '9px system-ui'
      for (const k of selCells) {
        const [r, c] = k.split(',').map(Number)
        const v = cells[r]?.[c]
        const p = project(c, norm(v ?? 0), r)
        const w = Math.max(14, (v == null ? 0 : ctx.measureText(fmt(v)).width) + 9)
        const h = 14
        ctx.strokeRect(p.sx - w / 2, p.sy - 6 - h / 2, w, h)
      }
    }
    // marquee box
    if (boxing) {
      const x = Math.min(boxStart.x, boxEnd.x), y = Math.min(boxStart.y, boxEnd.y)
      const w = Math.abs(boxEnd.x - boxStart.x), h = Math.abs(boxEnd.y - boxStart.y)
      ctx.fillStyle = 'rgba(59,157,255,0.12)'
      ctx.strokeStyle = '#3b9dff'
      ctx.lineWidth = 1
      ctx.setLineDash([4, 3])
      ctx.fillRect(x, y, w, h)
      ctx.strokeRect(x, y, w, h)
      ctx.setLineDash([])
    }
  }

  $effect(() => { void map; void yaw; void pitch; void zoom; void panX; void panY; void selCells; void redrawTick; draw() })

  function pickAt(x: number, y: number): { r: number; c: number } | null {
    if (!canvas) return null
    const P = projector()
    let best: { r: number; c: number } | null = null
    let bd = 24 * 24
    for (let r = 0; r < P.rows; r++) for (let c = 0; c < P.cols; c++) {
      const v = P.cells[r][c]
      const p = P.project(c, P.norm(v == null ? 0 : v), r)
      const d = (p.sx - x) ** 2 + (p.sy - y) ** 2
      if (d < bd) { bd = d; best = { r, c } }
    }
    return best
  }
  function cellsInBox(): string[] {
    const P = projector()
    const x0 = Math.min(boxStart.x, boxEnd.x), x1 = Math.max(boxStart.x, boxEnd.x)
    const y0 = Math.min(boxStart.y, boxEnd.y), y1 = Math.max(boxStart.y, boxEnd.y)
    const out: string[] = []
    for (let r = 0; r < P.rows; r++) for (let c = 0; c < P.cols; c++) {
      const v = P.cells[r][c]
      const p = P.project(c, P.norm(v == null ? 0 : v), r)
      if (p.sx >= x0 && p.sx <= x1 && p.sy >= y0 && p.sy <= y1) out.push(key(r, c))
    }
    return out
  }

  function applyToSel(transform: (cur: number) => number) {
    if (map.measured) return  // read-only telemetry map
    const changes: { row: number; col: number; value: number | null }[] = []
    for (const k of selCells) {
      const [r, c] = k.split(',').map(Number)
      const cur = map.cells[r]?.[c]
      if (cur == null) continue
      changes.push({ row: r, col: c, value: Math.round(transform(cur) * 10) / 10 })
    }
    if (changes.length) void api.editMap(map.id, changes).then(onMapUpdate)
  }
  function setSel() {
    if (map.measured) return  // read-only telemetry map
    const v = Number(selValue)
    if (!Number.isFinite(v)) return
    const changes = selCells.map((k) => { const [r, c] = k.split(',').map(Number); return { row: r, col: c, value: Math.round(v * 10) / 10 } })
    if (changes.length) void api.editMap(map.id, changes).then(onMapUpdate)
  }

  function weight(dr: number, dc: number): number {
    const d = Math.hypot(dr, dc)
    if (d > brush + 0.0001) return 0
    if (brush === 0) return d === 0 ? 1 : 0
    const w = 1 - d / (brush + 1)
    return Math.max(0, Math.min(1, w * w * (3 - 2 * w)))
  }

  function onDown(ev: MouseEvent) {
    if (mode === 'orbit') { drag = true; lastX = ev.clientX; lastY = ev.clientY; return }
    if (mode === 'select') {
      if (ev.ctrlKey || ev.shiftKey) {
        const hit = pickAt(ev.offsetX, ev.offsetY)
        if (hit) { const k = key(hit.r, hit.c); selCells = selCells.includes(k) ? selCells.filter((s) => s !== k) : [...selCells, k] }
        return
      }
      boxing = true
      boxStart = { x: ev.offsetX, y: ev.offsetY }
      boxEnd = { x: ev.offsetX, y: ev.offsetY }
      selCells = []
      return
    }
    // sculpt
    if (map.measured) return  // read-only telemetry map
    const hit = pickAt(ev.offsetX, ev.offsetY)
    if (!hit) return
    sculpting = true
    sculptCenter = hit
    dragStartY = ev.clientY
    sculptStart = map.cells.map((row) => row.slice())
    draft = map.cells.map((row) => row.slice())
  }

  function onMove(ev: MouseEvent) {
    if (mode === 'orbit' && drag) {
      const dx = ev.clientX - lastX, dy = ev.clientY - lastY
      if (ev.ctrlKey || ev.shiftKey) { panX += dx; panY += dy }
      else { yaw -= dx * 0.01; pitch = Math.min(1.5, Math.max(0.05, pitch + dy * 0.01)) }
      lastX = ev.clientX; lastY = ev.clientY
      return
    }
    if (mode === 'select' && boxing && canvas) {
      const rect = canvas.getBoundingClientRect()
      boxEnd = { x: ev.clientX - rect.left, y: ev.clientY - rect.top }
      selCells = cellsInBox()
      redrawTick++
      return
    }
    if (mode === 'sculpt' && sculpting && sculptStart && sculptCenter && draft) {
      const range = ((map.max ?? 0) - (map.min ?? 0)) || 20
      const unitsPerPx = Math.max(0.05, range / 260)
      const delta = -(ev.clientY - dragStartY) * unitsPerPx
      const { r: cr, c: cc } = sculptCenter
      for (let r = Math.max(0, cr - brush); r <= Math.min(map.rows - 1, cr + brush); r++) {
        for (let c = Math.max(0, cc - brush); c <= Math.min(map.cols - 1, cc + brush); c++) {
          const base = sculptStart[r][c]
          if (base == null) continue
          const w = weight(r - cr, c - cc)
          if (w === 0) continue
          draft[r][c] = Math.round((base + delta * w) * 10) / 10
        }
      }
      redrawTick++
    }
  }

  function onUp() {
    if (mode === 'orbit') { drag = false; return }
    if (mode === 'select' && boxing) {
      boxing = false
      const dx = Math.abs(boxEnd.x - boxStart.x), dy = Math.abs(boxEnd.y - boxStart.y)
      if (dx < 4 && dy < 4) { const hit = pickAt(boxStart.x, boxStart.y); selCells = hit ? [key(hit.r, hit.c)] : [] }
      redrawTick++
      return
    }
    if (sculpting && draft && sculptStart) {
      const changes: { row: number; col: number; value: number | null }[] = []
      for (let r = 0; r < map.rows; r++) for (let c = 0; c < map.cols; c++) if (draft[r][c] !== sculptStart[r][c]) changes.push({ row: r, col: c, value: draft[r][c] })
      sculpting = false
      sculptStart = null
      sculptCenter = null
      draft = null
      if (changes.length) void api.editMap(map.id, changes).then(onMapUpdate)
      else redrawTick++
    }
  }

  function onWheel(ev: WheelEvent) { ev.preventDefault(); zoom = Math.min(3, Math.max(0.4, zoom - ev.deltaY * 0.001)) }
  function onKey(ev: KeyboardEvent) {
    if (mode === 'sculpt') { if (ev.key === ']') brush = Math.min(5, brush + 1); else if (ev.key === '[') brush = Math.max(0, brush - 1) }
    if (mode === 'select' && selCells.length) {
      if (ev.key === '+' || ev.key === '=') applyToSel((v) => v + 1)
      else if (ev.key === '-') applyToSel((v) => v - 1)
    }
  }
  function reset() { yaw = -0.6; pitch = 0.9; zoom = 1; panX = 0; panY = 0 }
</script>

<svelte:window onmouseup={onUp} onmousemove={onMove} />

<div class="wrap">
  <div class="bar">
    <div class="seg">
      <button class:on={mode === 'orbit'} type="button" onclick={() => (mode = 'orbit')}>Naviguer</button>
      <button class:on={mode === 'select'} type="button" onclick={() => (mode = 'select')}>Sélection</button>
      <button class:on={mode === 'sculpt'} type="button" onclick={() => (mode = 'sculpt')}>Sculpt</button>
    </div>
    {#if mode === 'orbit'}
      <span class="hint">Glisser = pivoter · Ctrl+glisser = déplacer · molette = zoom</span>
    {:else if mode === 'select'}
      {#if selCells.length}
        <span class="hint">{selCells.length} cellule(s)</span>
        <input class="sv" bind:value={selValue} onkeydown={(e) => e.key === 'Enter' && setSel()} placeholder="valeur" />
        <button type="button" onclick={setSel} title="Mettre toute la sélection à cette valeur">=</button>
        <button type="button" onclick={() => applyToSel((v) => v - 1)}>−1</button>
        <button type="button" onclick={() => applyToSel((v) => v + 1)}>+1</button>
        <button type="button" onclick={() => applyToSel((v) => v * 1.05)} title="+5%">×1.05</button>
        <button type="button" onclick={() => (selCells = [])}>Désélec.</button>
      {:else}
        <span class="hint">Glisse un cadre pour sélectionner · Ctrl+clic = ajouter/retirer</span>
      {/if}
    {:else}
      <span class="hint">Clic-glisser ↕ = sculpter</span>
      <button type="button" onclick={() => (brush = Math.max(0, brush - 1))}>[</button>
      <span class="hint">rayon {brush}</span>
      <button type="button" onclick={() => (brush = Math.min(5, brush + 1))}>]</button>
    {/if}
    <span class="sp"></span>
    <button type="button" onclick={reset}>Reset vue</button>
  </div>
  <canvas bind:this={canvas} class:grab={mode === 'orbit'} onmousedown={onDown} onwheel={onWheel} onkeydown={onKey} tabindex="0" role="img" aria-label="Surface 3D de la map"></canvas>
</div>

<style>
  .wrap { flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: var(--panel); }
  .bar { display: flex; align-items: center; gap: 8px; padding: 6px 10px; font-size: 12px; color: var(--muted); border-bottom: 1px solid var(--border); flex-wrap: wrap; }
  .bar button { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 3px 9px; cursor: pointer; }
  .bar button:hover { border-color: var(--accent); }
  .seg { display: flex; border: 1px solid var(--border); border-radius: 7px; overflow: hidden; }
  .seg button { border: 0; border-radius: 0; }
  .seg button.on { background: var(--accent-weak); color: var(--text-h); }
  .hint { color: var(--muted); }
  .sv { width: 70px; background: var(--bg); border: 1px solid var(--border); color: var(--text-h); border-radius: 6px; padding: 3px 8px; }
  .sp { flex: 1 1 auto; }
  canvas { flex: 1 1 auto; width: 100%; height: 100%; display: block; outline: none; cursor: crosshair; }
  canvas.grab { cursor: grab; }
  canvas.grab:active { cursor: grabbing; }
</style>
