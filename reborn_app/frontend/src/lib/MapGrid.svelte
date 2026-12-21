<script module lang="ts">
  // Shared across all open editors: which grid instance currently owns the keyboard.
  // Keystrokes are routed at the WINDOW level (not via a focusable div, which loses focus
  // unreliably in WebView2) and dispatched only to the grid whose id matches. Set by clicking
  // inside a grid; cleared when a pointer goes down outside every grid.
  let _editorSeq = 0
  export function _nextEditorId(): number { return ++_editorSeq }
  let activeEditorId = 0
</script>

<script lang="ts">
  import { api, type DecodedMap } from './api'
  import {
    normSel, inSel, opSet, opAdd, opMulPct, opInterpolate, opSmooth, selToTSV, tsvToChanges,
    type Cell, type Sel,
  } from './tuning'

  // L2 interactive editor: selection (cell/block/row/col/all), batch math (set/+/-/×%),
  // interpolate (H/V/both), smooth, type-to-fill, undo/redo/revert, TSV copy/paste.
  // Edits go to the backend working buffer; the updated map is pushed back via onMapUpdate.
  // `live` gates the operating-point overlay: only stream it when a box is actually connected
  // (otherwise the always-on 20 Hz simulator would re-render the whole grid for nothing).
  let { map, onMapUpdate, live = false }:
    { map: DecodedMap; onMapUpdate: (m: DecodedMap) => void; live?: boolean } = $props()

  const editorId = _nextEditorId()

  const NEUTRAL: [number, number, number] = [42, 47, 59]
  const HOT: [number, number, number] = [220, 38, 38]
  const COLD: [number, number, number] = [37, 99, 235]

  let anchor = $state<Cell>({ r: 0, c: 0 })
  let focus = $state<Cell>({ r: 0, c: 0 })
  let dragging = $state(false)
  let opValue = $state(1)
  let busy = $state(false)
  let gridEl: HTMLDivElement | undefined = $state()
  let typeBuffer = $state('')   // digits typed for the selection (no inline input box)
  let localClip = ''
  let showDiff = $state(false)
  let showLimits = $state(false)
  let note = $state(map.note ?? '')
  $effect(() => { note = map.note ?? '' })

  // --- live operating point (RPM × charge) : surligne la case courante + trail qui s'estompe ---
  let liveCell = $state<{ r: number; c: number } | null>(null)
  let trail = $state<{ r: number; c: number; t: number }[]>([])
  const TRAIL_MS = 4000
  function nearestIdx(axis: number[], v: number): number {
    let bi = 0, bd = Infinity
    for (let i = 0; i < axis.length; i++) { const d = Math.abs(axis[i] - v); if (d < bd) { bd = d; bi = i } }
    return bi
  }
  // canal de charge selon l'axe ligne : V → Airflow Input (1104), PSI → Pressure (1131)
  const loadChannel = () => (map.rowUnit === 'PSI' ? 1131 : 1104)
  // Operating-point overlay is only meaningful with a real box streaming. Offline the
  // simulator runs at 20 Hz and would needlessly re-render the whole editable grid (which
  // also fought with selection/typing). So open the stream only while `live`.
  $effect(() => {
    if (!live) { liveCell = null; trail = []; return }
    const es = new EventSource('/api/telemetry/live')
    es.onmessage = (e) => {
      try {
        const s = JSON.parse(e.data) as { v: Record<number, number> }
        const rpm = s.v[1101], load = s.v[loadChannel()]
        if (rpm == null || load == null) return
        const c = nearestIdx(map.colAxis, rpm)
        const r = nearestIdx(map.rowAxis as unknown as number[], load)
        const now = performance.now()
        if (!liveCell || liveCell.r !== r || liveCell.c !== c) {
          liveCell = { r, c }
          trail = [...trail.filter((p) => now - p.t < TRAIL_MS), { r, c, t: now }].slice(-60)
        }
      } catch { /* ignore */ }
    }
    return () => es.close()
  })
  let trailMap = $derived.by(() => {
    const now = performance.now()
    const m = new Map<string, number>()
    for (const p of trail) {
      const age = now - p.t
      if (age < TRAIL_MS) {
        const k = `${p.r},${p.c}`
        m.set(k, Math.max(m.get(k) ?? 0, 1 - age / TRAIL_MS))
      }
    }
    return m
  })
  function liveStyle(r: number, c: number): string {
    if (liveCell && liveCell.r === r && liveCell.c === c)
      return 'box-shadow: inset 0 0 0 3px #fff, 0 0 9px 2px rgba(255,255,255,0.65);'
    const op = trailMap.get(`${r},${c}`)
    if (op) return `box-shadow: inset 0 0 0 ${Math.max(1, Math.round(op * 3))}px rgba(90,200,255,${(op * 0.85).toFixed(2)});`
    return ''
  }

  // engineering-unit safe bands per value type (out-of-band = flagged in red)
  const BANDS: Record<string, [number, number]> = {
    '%': [-50, 60], 'Duty %': [-50, 90], deg: [-20, 45], 'A/F': [0.7, 1.3], lambda: [0.7, 1.3],
  }
  let safe = $derived(BANDS[map.valueUnit])
  let oobCount = $derived(
    safe ? map.cells.flat().filter((v) => v != null && (v < safe![0] || v > safe![1])).length : 0,
  )
  let maxAbsDelta = $derived(
    Math.max(1e-6, ...map.cells.flatMap((row, r) =>
      row.map((v, c) => {
        const b = map.baseline?.[r]?.[c]
        return b != null && v != null ? Math.abs(v - b) : 0
      }))),
  )
  function deltaAt(r: number, c: number): number | null {
    const b = map.baseline?.[r]?.[c]
    const v = map.cells[r][c]
    return b != null && v != null ? Math.round((v - b) * 10) / 10 : null
  }
  function oob(v: number | null): boolean {
    return !!safe && v != null && (v < safe[0] || v > safe[1])
  }
  async function saveNote() {
    if (note !== (map.note ?? '')) onMapUpdate(await api.setNote(map.id, note))
  }

  let sel = $derived(normSel(anchor, focus))
  let diverging = $derived((map.min ?? 0) < 0)
  let bound = $derived(Math.max(Math.abs(map.min ?? 0), Math.abs(map.max ?? 0)) || 1)
  let span = $derived(((map.max ?? 0) - (map.min ?? 0)) || 1)

  function lerp(a: [number, number, number], b: [number, number, number], t: number): string {
    const c = a.map((x, i) => Math.round(x + (b[i] - x) * Math.min(1, Math.max(0, t))))
    return `rgb(${c[0]},${c[1]},${c[2]})`
  }
  function bg(v: number | null, r: number, c: number): string {
    if (showDiff) {
      const d = deltaAt(r, c)
      if (d == null || d === 0) return 'transparent'
      return lerp(NEUTRAL, d > 0 ? HOT : COLD, Math.min(1, Math.abs(d) / maxAbsDelta))
    }
    if (v == null) return 'transparent'
    if (diverging) return lerp(NEUTRAL, v >= 0 ? HOT : COLD, Math.abs(v) / bound)
    return lerp(COLD, HOT, (v - (map.min ?? 0)) / span)
  }
  function fg(v: number | null): string {
    if (v == null) return 'var(--muted)'
    const t = diverging ? Math.abs(v) / bound : (v - (map.min ?? 0)) / span
    return t > 0.35 ? 'rgba(255,255,255,0.95)' : 'var(--text)'
  }
  const fmt = (v: number | null) => (v == null ? '·' : Number.isInteger(v) ? String(v) : v.toFixed(1))

  // All mutations go through ONE serial queue: never drop an edit because another is in flight
  // (that lost writes to the box), and never run two edit_map calls concurrently (the backend
  // working buffer + box write order aren't concurrency-safe). Each op keeps its order.
  let editQueue: Promise<unknown> = Promise.resolve()
  let inflight = 0
  function enqueue(run: () => Promise<DecodedMap>) {
    inflight++
    busy = true
    editQueue = editQueue.then(async () => {
      try { onMapUpdate(await run()) } catch { /* surfaced via status refresh */ }
      finally { inflight--; if (inflight === 0) busy = false }
    })
  }
  function apply(changes: { row: number; col: number; value: number | null }[]) {
    if (map.measured || !changes.length) return  // measured maps are read-only telemetry
    enqueue(() => api.editMap(map.id, changes))
  }
  function doUndo() { enqueue(() => api.undo(map.id)) }
  function doRedo() { enqueue(() => api.redo(map.id)) }
  function doRevert() { enqueue(() => api.revert(map.id)) }

  // selection interactions — clicking inside the grid makes this editor the keyboard owner,
  // so typing applies immediately (keys are routed at window level, not via div focus).
  function claim() { activeEditorId = editorId; gridEl?.focus(); typeBuffer = '' }
  function down(r: number, c: number, e: MouseEvent) {
    claim()
    if (e.shiftKey) { focus = { r, c } } else { anchor = { r, c }; focus = { r, c }; dragging = true }
  }
  function over(r: number, c: number) { if (dragging) focus = { r, c } }
  function selectCol(c: number) { claim(); anchor = { r: 0, c }; focus = { r: map.rows - 1, c } }
  function selectRow(r: number) { claim(); anchor = { r, c: 0 }; focus = { r, c: map.cols - 1 } }
  function selectAll() { claim(); anchor = { r: 0, c: 0 }; focus = { r: map.rows - 1, c: map.cols - 1 } }

  // Window-level keyboard routing: only the active grid reacts, and never while a real input
  // (note field, op value, parameter dialog…) is focused. This is immune to the div-focus loss
  // that made typing silently no-op before.
  function winKey(e: KeyboardEvent) {
    if (activeEditorId !== editorId || map.measured) return
    const ae = document.activeElement as HTMLElement | null
    if (ae && /^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName)) return
    onKey(e)
  }
  function winDown(e: PointerEvent) {
    const t = e.target as Node | null
    if (gridEl && t && gridEl.contains(t)) activeEditorId = editorId
    else if (activeEditorId === editorId) activeEditorId = 0  // clicked outside → release keys
  }

  // fill the WHOLE current selection with one value (or null to clear) — Excel/EMU style
  function fillSelection(val: number | null) {
    const ch: { row: number; col: number; value: number | null }[] = []
    for (let r = sel.r0; r <= sel.r1; r++) for (let c = sel.c0; c <= sel.c1; c++) ch.push({ row: r, col: c, value: val })
    apply(ch)
  }
  function commitBuffer() {
    if (typeBuffer === '' || typeBuffer === '-' || typeBuffer === '.') { typeBuffer = ''; return }
    const val = Number(typeBuffer)
    if (Number.isFinite(val)) fillSelection(val)
    typeBuffer = ''
  }

  function onKey(e: KeyboardEvent) {
    if (map.measured) return  // read-only telemetry map
    const k = e.key
    if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === 'z') { e.preventDefault(); doUndo(); return }
    if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === 'y') { e.preventDefault(); doRedo(); return }
    if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === 'c') { e.preventDefault(); copy(); return }
    if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === 'v') { e.preventDefault(); paste(); return }
    // type a number → fills the whole selection; Enter (or an arrow) commits it
    if (/^[0-9.]$/.test(k) || (k === '-' && typeBuffer === '')) { e.preventDefault(); typeBuffer += k; return }
    if (k === 'Enter') { e.preventDefault(); commitBuffer(); return }
    if (k === 'Escape') { e.preventDefault(); typeBuffer = ''; return }
    if (k === 'Backspace') {
      e.preventDefault()
      if (typeBuffer !== '') typeBuffer = typeBuffer.slice(0, -1)
      else fillSelection(null)  // empty buffer → clear the selection
      return
    }
    if (k === 'Delete') { e.preventDefault(); fillSelection(null); return }
    const move = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[k]
    if (move) {
      e.preventDefault()
      if (typeBuffer !== '') commitBuffer()
      const nr = Math.min(map.rows - 1, Math.max(0, focus.r + move[0]))
      const nc = Math.min(map.cols - 1, Math.max(0, focus.c + move[1]))
      focus = { r: nr, c: nc }
      if (!e.shiftKey) anchor = { r: nr, c: nc }
    }
  }

  function corners(): Cell { return { r: sel.r0, c: sel.c0 } }
  async function copy() {
    const tsv = selToTSV(map, sel)
    localClip = tsv
    try { await navigator.clipboard.writeText(tsv) } catch { /* fallback to localClip */ }
  }
  async function paste() {
    let tsv = localClip
    try { tsv = (await navigator.clipboard.readText()) || localClip } catch { /* use localClip */ }
    if (tsv) apply(tsvToChanges(map, corners(), tsv))
  }
</script>

<svelte:window onmouseup={() => (dragging = false)} onkeydown={winKey} onpointerdown={winDown} />

<div class="editor">
  {#if map.measured}
    <div class="measured-banner">
      📊 <strong>Données mesurées (lecture seule)</strong> — A/F relevé par le boîtier pendant la conduite,
      sur les axes <em>RPM</em> (colonnes) × <em>charge / MAF</em> (lignes, V). Les cellules à 0 = non encore échantillonnées.
      Ce n'est pas une grille de correction : sert de référence pour régler les maps A/F.
    </div>
  {/if}
  {#if !map.measured}
  <div class="ops" role="toolbar" aria-label="Opérations d'édition">
    <input type="number" step="0.1" bind:value={opValue} class="opv" aria-label="valeur" />
    <button type="button" onclick={() => apply(opSet(map, sel, opValue))} title="Mettre à">=</button>
    <button type="button" onclick={() => apply(opAdd(map, sel, opValue))} title="Ajouter">+</button>
    <button type="button" onclick={() => apply(opAdd(map, sel, -opValue))} title="Soustraire">−</button>
    <button type="button" onclick={() => apply(opMulPct(map, sel, opValue))} title="×(1+%/100)">×%</button>
    <span class="sep"></span>
    <button type="button" onclick={() => apply(opInterpolate(map, sel, 'h'))} title="Interpoler horizontal">Interp ↔</button>
    <button type="button" onclick={() => apply(opInterpolate(map, sel, 'v'))} title="Interpoler vertical">Interp ↕</button>
    <button type="button" onclick={() => apply(opInterpolate(map, sel, 'both'))} title="Interpoler 4 coins">Interp ⊞</button>
    <button type="button" onclick={() => apply(opSmooth(map, sel, 'both'))} title="Lisser">Lisser</button>
    <span class="sep"></span>
    <button type="button" onclick={copy} title="Copier (Ctrl+C)">Copier</button>
    <button type="button" onclick={paste} title="Coller (Ctrl+V)">Coller</button>
    <span class="sep"></span>
    <button type="button" onclick={doUndo} disabled={!map.canUndo} title="Annuler (Ctrl+Z)">↶</button>
    <button type="button" onclick={doRedo} disabled={!map.canRedo} title="Refaire (Ctrl+Y)">↷</button>
    <button type="button" onclick={doRevert} disabled={!map.dirty} title="Revenir à l'original">Revert</button>
    <span class="sep"></span>
    <button type="button" class:on={showDiff} onclick={() => (showDiff = !showDiff)} title="Comparer vs original">Comparer</button>
    <button type="button" class:on={showLimits} onclick={() => (showLimits = !showLimits)} title="Signaler les cellules hors limites de sécurité">
      Limites{showLimits && oobCount ? ` (${oobCount})` : ''}
    </button>
    {#if typeBuffer !== ''}<span class="typing-hint">⌨ {typeBuffer} → Entrée pour appliquer à la sélection</span>{/if}
    {#if map.dirty}<span class="dirty">● modifié</span>{/if}
  </div>
  {/if}

  <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
  <div class="grid-wrap" tabindex="0" role="grid" bind:this={gridEl}>
    <table class="grid">
      <thead>
        <tr>
          <th class="corner" onclick={selectAll} title="Tout sélectionner">{map.rowUnit}\rpm</th>
          {#each map.colAxis as rpm, c}
            <th class="col-head" onclick={() => selectCol(c)}>{rpm}</th>
          {/each}
        </tr>
      </thead>
      <tbody>
        {#each map.cells as row, r}
          <tr>
            <th class="row-head" onclick={() => selectRow(r)}>{map.rowAxis[r]}</th>
            {#each row as v, c}
              <td
                class:sel={inSel(sel, r, c)}
                class:focus={focus.r === r && focus.c === c}
                class:oob={showLimits && oob(v)}
                class:typing={typeBuffer !== '' && inSel(sel, r, c)}
                style="background:{bg(v, r, c)}; color:{fg(v)}; {liveStyle(r, c)}"
                onmousedown={(e) => down(r, c, e)}
                onmouseenter={() => over(r, c)}
              >
                {#if typeBuffer !== '' && inSel(sel, r, c)}{typeBuffer}{:else}{fmt(v)}{/if}
              </td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
  </div>

  <div class="note-row">
    <input class="note" placeholder="Note pour cette map…" bind:value={note} onblur={saveNote} />
  </div>
</div>

<style>
  .editor { display: flex; flex-direction: column; flex: 1 1 auto; min-height: 0; gap: 8px; }
  .measured-banner { background: var(--accent-weak); border: 1px solid var(--accent); border-radius: 8px; padding: 8px 12px; font-size: 12.5px; color: var(--text); line-height: 1.45; }
  .measured-banner strong { color: var(--text-h); }
  .measured-banner em { font-style: normal; color: var(--accent); }
  .ops { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
  .ops button { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); padding: 4px 9px; border-radius: 6px; cursor: pointer; min-width: 30px; }
  .ops button:hover:not(:disabled) { border-color: var(--accent); }
  .ops button:disabled { opacity: 0.4; cursor: default; }
  .ops button.on { background: var(--accent-weak); border-color: var(--accent); color: var(--text-h); }
  .opv { width: 64px; background: var(--panel); border: 1px solid var(--border); color: var(--text-h); border-radius: 6px; padding: 4px 8px; }
  .ops .sep { width: 1px; height: 20px; background: var(--border); margin: 0 4px; }
  .dirty { color: var(--warn); font-size: 12px; margin-left: 6px; }

  .grid-wrap { overflow: auto; flex: 1 1 auto; border: 1px solid var(--border); border-radius: 8px; outline: none; }
  .grid-wrap:focus { box-shadow: inset 0 0 0 1px var(--accent); }
  table.grid { border-collapse: collapse; font-variant-numeric: tabular-nums; font-size: 12px; width: max-content; user-select: none; }
  th, td { text-align: center; padding: 4px 7px; min-width: 42px; border: 1px solid var(--bg); position: relative; }
  thead th { position: sticky; top: 0; z-index: 2; }
  .col-head, .row-head { background: var(--panel-2); color: var(--accent); font-weight: 600; cursor: pointer; }
  .col-head:hover, .row-head:hover { background: var(--panel-3); }
  .row-head { position: sticky; left: 0; z-index: 1; }
  .corner { position: sticky; left: 0; top: 0; z-index: 3; background: var(--panel-3); color: var(--muted); font-weight: 500; font-size: 11px; cursor: pointer; }
  td { font-weight: 500; cursor: cell; }
  /* selection must read on ANY cell colour (red/blue gradient): the second inset shadow is a
     full-cell translucent wash, the first is the accent border. */
  td.sel { box-shadow: inset 0 0 0 2px var(--accent), inset 0 0 0 2000px rgba(255,255,255,0.22); }
  td.focus { box-shadow: inset 0 0 0 3px #fff, inset 0 0 0 2000px rgba(255,255,255,0.34); z-index: 1; }
  td.oob { outline: 2px solid var(--danger); outline-offset: -2px; }
  .note-row { display: flex; }
  .note { flex: 1 1 auto; background: var(--panel); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 6px 10px; }
  .note:focus { outline: none; border-color: var(--accent); }
  td.typing { color: var(--text-h) !important; font-weight: 700; box-shadow: inset 0 0 0 2px var(--accent); }
  .typing-hint { color: var(--accent); font-size: 12px; font-weight: 600; }
</style>
