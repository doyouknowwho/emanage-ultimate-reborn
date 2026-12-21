<script lang="ts">
  import { api, type Proposal, type DecodedMap } from './api'

  // Approval popup for an out-of-band (MCP) edit proposal. Granularity = whole map /
  // whole settings group (never cell-by-cell). For a MAP it shows the full grid as a
  // heatmap with an Avant/Après toggle and the changed cells highlighted, plus the exact
  // before->after diff table. Accept/Refuse decides the entire proposal.
  let { proposal, onDecide }: { proposal: Proposal; onDecide: (d: 'accept' | 'reject') => void } = $props()

  // heatmap palette (matches MapGrid.svelte)
  const NEUTRAL: [number, number, number] = [42, 47, 59]
  const HOT: [number, number, number] = [220, 38, 38]
  const COLD: [number, number, number] = [37, 99, 235]
  const lerp = (a: number[], b: number[], t: number) => {
    const u = Math.min(1, Math.max(0, t))
    const c = a.map((x, i) => Math.round(x + (b[i] - x) * u))
    return `rgb(${c[0]},${c[1]},${c[2]})`
  }

  function delta(d: { before: number | string | null; after: number | string | null }): number | null {
    const a = typeof d.before === 'number' ? d.before : null
    const b = typeof d.after === 'number' ? d.after : null
    return a != null && b != null ? Math.round((b - a) * 10) / 10 : null
  }
  const fmt = (v: number | string | null) => (v == null ? '·' : String(v))
  const round1 = (v: number | null) => (v == null ? null : Math.round(v * 10) / 10)

  // --- map heatmap (fetched lazily for kind === 'map') ---
  let map = $state<DecodedMap | null>(null)
  let loadFailed = $state(false)
  let showAfter = $state(true)
  $effect(() => {
    if (proposal.kind === 'map' && proposal.target) {
      loadFailed = false
      api.map(proposal.target)
        .then((m) => {
          if (m && Array.isArray(m.cells) && m.cells.length) map = m
          else { map = null; loadFailed = true }  // no calibration loaded -> nothing to draw
        })
        .catch(() => { map = null; loadFailed = true })
    }
  })

  // changed cells -> {before, after}; built from the diff (robust whether the buffer is pre/post)
  let changed = $derived.by(() => {
    const m = new Map<string, { before: number | null; after: number | null }>()
    for (const d of proposal.diff) {
      if (d.row == null || d.col == null) continue
      m.set(`${d.row},${d.col}`, {
        before: typeof d.before === 'number' ? d.before : null,
        after: typeof d.after === 'number' ? d.after : null,
      })
    }
    return m
  })

  // grid to display. The fetched map buffer is the CURRENT (pre-approval) state, so it IS the
  // "Avant" grid for every cell — we don't rely on diff.before (which the backend may leave null).
  // "Après" overlays the proposed value on changed cells.
  function cellVal(r: number, c: number): number | null {
    const base = map?.cells?.[r]?.[c] ?? null
    if (!showAfter) return base
    const ch = changed.get(`${r},${c}`)
    return ch ? ch.after : base
  }
  const baseAt = (r: number, c: number): number | null => map?.cells?.[r]?.[c] ?? null

  let diverging = $derived((map?.min ?? 0) < 0)
  let bound = $derived(Math.max(Math.abs(map?.min ?? 0), Math.abs(map?.max ?? 0)) || 1)
  let span = $derived(((map?.max ?? 0) - (map?.min ?? 0)) || 1)
  function bg(v: number | null): string {
    if (v == null) return 'transparent'
    if (diverging) return lerp(NEUTRAL, v >= 0 ? HOT : COLD, Math.abs(v) / bound)
    return lerp(COLD, HOT, (v - (map?.min ?? 0)) / span)
  }
  function fg(v: number | null): string {
    if (v == null) return 'var(--muted)'
    const t = diverging ? Math.abs(v) / bound : (v - (map?.min ?? 0)) / span
    return t > 0.4 ? 'rgba(255,255,255,0.96)' : 'var(--text)'
  }
</script>

<div class="overlay" role="presentation">
  <div class="dialog" class:wide={proposal.kind === 'map'} role="dialog" aria-modal="true" aria-label="Approbation" tabindex="-1">
    <header class="head">
      <span class="badge-ai">IA</span>
      <span>Proposition — <strong>{proposal.target_name}</strong></span>
      <span class="kind">{proposal.kind === 'map' ? 'map' : 'réglages'} · {proposal.change_count} changement{proposal.change_count > 1 ? 's' : ''}</span>
    </header>

    {#if proposal.rationale}
      <div class="rationale"><span class="why">Pourquoi&nbsp;:</span> {proposal.rationale}</div>
    {/if}

    <div class="body">
      {#if proposal.kind === 'map' && map}
        <div class="heatwrap">
          <div class="hbar">
            <div class="toggle">
              <button type="button" class:active={!showAfter} onclick={() => (showAfter = false)}>Avant</button>
              <button type="button" class:active={showAfter} onclick={() => (showAfter = true)}>Après</button>
            </div>
            <span class="legend"><i class="chip"></i> cellule modifiée &nbsp;·&nbsp; {map.valueUnit}</span>
          </div>
          <div class="grid" style="grid-template-columns: 30px repeat({map.cols}, minmax(0, 1fr));">
            <div class="ax corner" title="lignes = {map.rowUnit} / colonnes = régime">⤡</div>
            {#each map.colAxis as c}<div class="ax axc">{c}</div>{/each}
            {#each map.rowAxis as rv, r}
              <div class="ax axr">{rv}</div>
              {#each Array(map.cols) as _, c}
                {@const v = cellVal(r, c)}
                {@const ch = changed.get(`${r},${c}`)}
                <div
                  class="cell"
                  class:chg={!!ch}
                  style="background:{bg(v)};color:{fg(v)};"
                  title={ch ? `r${r}·c${c}: ${fmt(round1(baseAt(r, c)))} → ${fmt(ch.after)}` : `r${r}·c${c}: ${fmt(round1(v))}`}
                >{v == null ? '' : round1(v)}</div>
              {/each}
            {/each}
          </div>
        </div>
      {:else if proposal.kind === 'map'}
        <div class="loading">
          {loadFailed
            ? 'Aucune calibration chargée — ouvre un .EM2 (ou importe depuis le boîtier) pour voir la heatmap.'
            : 'chargement de la map…'}
        </div>
      {/if}

      <div class="diff">
        <table>
          <thead>
            <tr>
              {#if proposal.kind === 'map'}<th>Cellule</th>{:else}<th>Champ</th>{/if}
              <th>Avant</th><th></th><th>Après</th><th>Δ</th>
            </tr>
          </thead>
          <tbody>
            {#each proposal.diff as d}
              {@const dl = delta(d)}
              <tr>
                <td class="loc">{proposal.kind === 'map' ? `r${d.row} · c${d.col}` : d.label}</td>
                <td class="before">{fmt(d.before)}</td>
                <td class="arrow">→</td>
                <td class="after">{fmt(d.after)}</td>
                <td class="d" class:pos={dl != null && dl > 0} class:neg={dl != null && dl < 0}>
                  {dl == null ? '' : dl > 0 ? `+${dl}` : dl}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </div>

    <footer class="foot">
      <button class="reject" type="button" onclick={() => onDecide('reject')}>Refuser</button>
      <button class="accept" type="button" onclick={() => onDecide('accept')}>Accepter</button>
    </footer>
  </div>
</div>

<style>
  .overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.6); display: grid; place-items: center; z-index: 70; }
  .dialog { width: 540px; max-width: 92vw; max-height: 86vh; background: var(--panel); border: 1px solid var(--accent); border-radius: 12px; box-shadow: var(--shadow); display: flex; flex-direction: column; overflow: hidden; }
  .dialog.wide { width: 760px; }
  .head { display: flex; align-items: center; gap: 10px; padding: 13px 16px; background: var(--panel-2); border-bottom: 1px solid var(--border); color: var(--text-h); font-weight: 600; }
  .head .kind { margin-left: auto; color: var(--muted); font-weight: 400; font-size: 12px; }
  .badge-ai { background: linear-gradient(135deg, var(--accent), #7c3aed); color: #fff; font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 5px; }
  .rationale { padding: 12px 16px; color: var(--text); font-size: 13px; border-bottom: 1px solid var(--border); background: var(--accent-weak); }
  .rationale .why { color: var(--accent); font-weight: 600; }
  .body { overflow: auto; }

  .heatwrap { padding: 12px 16px 4px; }
  .hbar { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
  .toggle { display: inline-flex; border: 1px solid var(--border); border-radius: 7px; overflow: hidden; }
  .toggle button { padding: 4px 14px; background: var(--panel-3); color: var(--muted); border: 0; cursor: pointer; font-weight: 600; font-size: 12px; }
  .toggle button.active { background: var(--accent); color: #fff; }
  .legend { color: var(--muted); font-size: 11px; display: inline-flex; align-items: center; gap: 6px; }
  .legend .chip { width: 12px; height: 12px; border-radius: 3px; background: transparent; outline: 2px solid #fde047; outline-offset: -2px; display: inline-block; }

  .grid { display: grid; gap: 1px; }
  .ax { font-size: 9px; color: var(--muted); display: flex; align-items: center; justify-content: center; padding: 1px; font-variant-numeric: tabular-nums; }
  .axr { justify-content: flex-end; padding-right: 4px; }
  .corner { font-size: 11px; }
  .cell { aspect-ratio: 1.6 / 1; min-height: 16px; display: flex; align-items: center; justify-content: center; font-size: 9px; font-variant-numeric: tabular-nums; border-radius: 2px; }
  .cell.chg { outline: 2px solid #fde047; outline-offset: -2px; font-weight: 800; }

  .diff { overflow: auto; padding: 8px 16px 4px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
  th { text-align: left; color: var(--muted); font-weight: 500; font-size: 11px; text-transform: uppercase; padding: 4px 6px; border-bottom: 1px solid var(--border); }
  td { padding: 4px 6px; border-bottom: 1px solid var(--bg); }
  .loc { color: var(--muted); }
  .before { color: var(--muted); }
  .arrow { color: var(--muted); }
  .after { color: var(--text-h); font-weight: 600; }
  .d.pos { color: var(--danger); }
  .d.neg { color: var(--accent); }
  .loading { padding: 18px 16px; color: var(--muted); font-size: 13px; }

  .foot { display: flex; justify-content: flex-end; gap: 10px; padding: 12px 16px; border-top: 1px solid var(--border); background: var(--panel-2); }
  .foot button { padding: 8px 20px; border-radius: 8px; cursor: pointer; border: 1px solid var(--border); font-weight: 600; }
  .reject { background: var(--panel-3); color: var(--text); }
  .reject:hover { border-color: var(--danger); color: var(--danger); }
  .accept { background: var(--ok); border-color: var(--ok); color: #04221a; }
  .accept:hover { filter: brightness(1.08); }
</style>
