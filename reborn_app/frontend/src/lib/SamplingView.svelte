<script lang="ts">
  import { onDestroy, untrack } from 'svelte'
  import { api, type SamplingState, type ErrorGrid, type CompareGrid } from './api'

  // Live A/F (λ) sampling view — the tuning core (Lots 2-5).
  // - "Mesuré": live λ grid (RPM × tension débit d'air) filling in real time, hit-count / std /
  //   freshness overlays, λ↔AFR(E85) display toggle.
  // - "Cible": the software-only λ target map (sw_lambda_target), with a standard-fill helper and
  //   an "edit" shortcut to open it as a normal map tab.
  // - "Erreur": measured − target per cell (diverging), only where enough samples.
  // Plus: Start/Stop/Clear, gating config, snapshots+compare, offline replay from a log, and the
  // one-click "Générer corrections I/J" (→ approval popup, handled globally by App).
  let { onOpenMap, onToast }: { onOpenMap: (id: string) => void; onToast: (m: string) => void } = $props()

  const E85_STOICH = 9.765

  // palette (matches MapGrid / ApprovalDialog)
  const NEUTRAL: [number, number, number] = [42, 47, 59]
  const HOT: [number, number, number] = [220, 38, 38]
  const COLD: [number, number, number] = [37, 99, 235]
  const lerp = (a: number[], b: number[], t: number) => {
    const u = Math.min(1, Math.max(0, t))
    const c = a.map((x, i) => Math.round(x + (b[i] - x) * u))
    return `rgb(${c[0]},${c[1]},${c[2]})`
  }

  let st = $state<SamplingState | null>(null)
  let err = $state<ErrorGrid | null>(null)
  let target = $state<{ cells: (number | null)[][]; min: number | null; max: number | null } | null>(null)
  let mode = $state<'measured' | 'target' | 'error'>('measured')
  let overlay = $state<'value' | 'count' | 'std'>('value')
  let asAfr = $state(false)
  let showConfig = $state(false)
  let snapshots = $state<{ id: string; label: string }[]>([])
  let cmpA = $state(''); let cmpB = $state('')
  let cmp = $state<CompareGrid | null>(null)
  let busy = $state(false)
  let connected = $state(true)   // backend reachable?

  // gate config (editable copy)
  let gate = $state({ lambda_min: 0.7, lambda_max: 1.35, max_rpm_per_s: 1500, sensor_delay_ms: 0, min_count_display: 1, drift_threshold: 0.05 })

  async function refresh() {
    try {
      st = await api.samplingState()
      connected = true
      if (st?.gate) gate = { ...gate, ...st.gate }
      snapshots = st?.snapshots ?? []
      if (mode === 'error') err = await api.samplingError().catch(() => null)
      if (mode === 'target') {
        const m = await api.map('sw_lambda_target').catch(() => null)
        if (m) target = { cells: m.cells, min: m.min, max: m.max }
      }
    } catch { connected = false }
  }
  const iv = setInterval(refresh, 700)
  refresh()

  // --- live operating-point marker (fluid) ---
  // Fed by the telemetry SSE stream so the dot tracks the engine in real time, independent of the
  // grid poll. Position is INTERPOLATED between axis breakpoints (not snapped to a cell) so it
  // glides smoothly; CSS transitions do the easing, and we keep a short fading trail behind it.
  let live = $state<{ rpm: number | null; v: number | null; lam: number | null; state: string }>({
    rpm: null, v: null, lam: null, state: '',
  })
  let es: EventSource | null = null
  let reconnectT: ReturnType<typeof setTimeout> | null = null
  let esStopped = false
  let trail = $state<{ x: number; y: number; id: number }[]>([])
  let trailId = 0
  function connectMarkerSSE() {
    if (esStopped) return
    try {
      es = new EventSource('/api/telemetry/live')
      es.onmessage = (e) => {
        try {
          const s = JSON.parse(e.data)
          const v = s.v || {}
          live = { rpm: v[1101] ?? null, v: v[1104] ?? null, lam: v[1141] ?? null, state: s.state || '' }
        } catch { /* ping / partial */ }
      }
      es.onerror = () => {
        if (es && es.readyState === EventSource.CLOSED && !esStopped) {
          es.close(); es = null
          if (reconnectT) clearTimeout(reconnectT)
          reconnectT = setTimeout(connectMarkerSSE, 1000)
        }
      }
    } catch { /* no SSE (plain browser) */ }
  }
  connectMarkerSSE()
  onDestroy(() => { esStopped = true; clearInterval(iv); es?.close(); if (reconnectT) clearTimeout(reconnectT) })

  function fracIndex(axis: number[], val: number): number {
    const n = axis.length
    if (n === 0) return 0
    if (val <= axis[0]) return 0
    if (val >= axis[n - 1]) return n - 1
    for (let i = 0; i < n - 1; i++) {
      if (val >= axis[i] && val <= axis[i + 1]) {
        const seg = axis[i + 1] - axis[i]
        return i + (seg ? (val - axis[i]) / seg : 0)
      }
    }
    return n - 1
  }
  let marker = $derived.by(() => {
    if (!st || live.rpm == null || live.v == null) return null
    return {
      x: ((fracIndex(st.colAxis, live.rpm) + 0.5) / st.cols) * 100,
      y: ((fracIndex(st.rowAxis, live.v) + 0.5) / st.rows) * 100,
    }
  })
  // append marker positions to the trail (capped, fading). MUST untrack the trail read/write,
  // otherwise the effect depends on `trail` it just wrote -> infinite update loop that throws
  // effect_update_depth_exceeded and freezes the whole component (buttons stop responding).
  $effect(() => {
    const m = marker
    const active = st?.active   // only trace while sampling is actually running
    if (m && active) untrack(() => {
      const last = trail[trail.length - 1]
      // skip near-duplicate points so the tail doesn't bunch up when the engine sits still
      if (last && Math.abs(last.x - m.x) < 0.15 && Math.abs(last.y - m.y) < 0.15) return
      trail = [...trail.slice(-7), { x: m.x, y: m.y, id: trailId++ }]   // keep ~8 points (short)
    })
  })
  let trailPath = $derived(trail.map((t) => `${t.x},${t.y}`).join(' '))

  async function start() {
    busy = true
    trail = []   // fresh tail
    try { st = await api.samplingStart(); connected = true; onToast('Échantillonnage démarré — roule (live/boîtier) ou rejoue un log') }
    catch (e) { connected = false; onToast('Backend injoignable : ' + String(e)) }
    finally { busy = false }
  }
  async function stop() {
    busy = true
    try { st = await api.samplingStop(); trail = []; onToast('Échantillonnage arrêté') }
    catch (e) { onToast('Erreur : ' + String(e)) }
    finally { busy = false }
  }
  async function clear() {
    busy = true
    try { st = await api.samplingClear(); onToast('Grille vidée') }
    catch (e) { onToast('Erreur : ' + String(e)) }
    finally { busy = false }
  }

  async function fillTarget() {
    try { await api.fillTarget(); onToast('Cible λ remplie (standard NA E85)'); mode = 'target'; await refresh() }
    catch (e) { onToast('Cible : ' + String(e)) }
  }
  async function generate() {
    busy = true
    try {
      const r = await api.samplingCorrect({ gain: 0.6, min_count: Math.max(1, gate.min_count_display) })
      if (r.status === 'proposed') onToast(`Proposition prête : ${r.change_count} cellule(s) — valide dans la popup`)
      else onToast(r.reason || 'Aucune correction à proposer')
    } catch (e) { onToast('Corrections : ' + String(e)) }
    finally { busy = false }
  }
  async function applyConfig() {
    try { st = await api.samplingConfig(gate); onToast('Filtres mis à jour') }
    catch (e) { onToast('Config : ' + String(e)) }
  }
  async function snapshot() {
    try { const s = await api.samplingSnapshot(); onToast(`Snapshot ${s.label} (${s.coverage_pct}%)`); await refresh() }
    catch (e) { onToast('Snapshot : ' + String(e)) }
  }
  async function setBaseline() {
    try { await api.samplingBaseline(true); onToast('Baseline figée (détection de dérive active)') }
    catch (e) { onToast('Baseline : ' + String(e)) }
  }
  async function doCompare() {
    if (!cmpA || !cmpB) return
    try { cmp = await api.samplingCompare(cmpA, cmpB) } catch (e) { onToast('Comparaison : ' + String(e)) }
  }
  // --- display helpers ---
  const disp = (lam: number | null): number | null =>
    lam == null ? null : Math.round((asAfr ? lam * E85_STOICH : lam) * 100) / 100

  function measuredColor(lam: number | null): string {
    if (lam == null) return 'transparent'
    // λ heat: rich (<1) toward red, lean (>1) toward blue, ~stoich neutral
    const t = (lam - 0.80) / (1.20 - 0.80)
    return lerp(HOT, COLD, t)
  }
  function stdColor(s: number | null): string {
    if (s == null) return 'transparent'
    return lerp(NEUTRAL, HOT, Math.min(1, s / 0.06))   // unstable cell = hot
  }
  function countColor(n: number): string {
    if (!n) return 'transparent'
    return lerp(NEUTRAL, [22, 163, 74], Math.min(1, n / 50))  // green by fill
  }
  function errColor(d: number | null): string {
    if (d == null) return 'transparent'
    const bound = 0.15
    return lerp(NEUTRAL, d >= 0 ? COLD : HOT, Math.min(1, Math.abs(d) / bound))  // lean=blue, rich=red
  }
  function targetColor(v: number | null, mn: number | null, mx: number | null): string {
    if (v == null) return 'transparent'
    const span = (mx ?? 1) - (mn ?? 0) || 1
    return lerp(HOT, COLD, (v - (mn ?? 0)) / span)
  }

  // freshness: dim cells not updated recently (live mode only)
  function freshness(lastTs: number | null): number {
    if (lastTs == null || !st) return 1
    return 1  // (relative ts in window; keep full opacity — count already conveys reliability)
  }

  function cellTitle(r: number, c: number): string {
    if (!st) return ''
    const lam = st.cells[r]?.[c]
    const n = st.count[r]?.[c] ?? 0
    const s = st.std[r]?.[c]
    return `r${r}·c${c} — λ ${lam ?? '·'} · n=${n}${s != null ? ` · σ=${s}` : ''}`
  }
</script>

<div class="sv">
  {#if !connected}
    <div class="offline-banner">⚠ Backend injoignable — l'application redémarre peut-être. Patiente quelques secondes.</div>
  {/if}
  <div class="bar">
    <div class="grp">
      {#if st?.active}
        <button class="btn stop" onclick={stop} disabled={busy}>■ Arrêter</button>
      {:else}
        <button class="btn go" onclick={start} disabled={busy}>▶ Démarrer</button>
      {/if}
      <button class="btn" onclick={clear} disabled={busy}>Vider</button>
      <button class="btn" onclick={snapshot} disabled={busy}>⎘ Figer</button>
      <button class="btn" onclick={setBaseline} disabled={busy} title="Mémorise l'état actuel pour détecter une dérive">⚑ Baseline</button>
    </div>
    <span class="flex"></span>
    <div class="grp">
      <span class="unit-toggle">
        <button type="button" class:on={!asAfr} onclick={() => (asAfr = false)}>λ</button>
        <button type="button" class:on={asAfr} onclick={() => (asAfr = true)}>AFR E85</button>
      </span>
    </div>
  </div>

  {#if st}
    <div class="stats">
      <span class="stat"><b>{st.coverage_pct}%</b> couverture ({st.cells_hit}/{st.cells_total})</span>
      <span class="stat ok">✓ {st.totals.accepted}</span>
      <span class="stat">vus {st.totals.seen}</span>
      <span class="stat muted">rejets — état {st.totals.dropped_state} · λ {st.totals.dropped_lambda} · transit. {st.totals.dropped_transient} · vide {st.totals.dropped_nodata}</span>
      <span class="stat muted">axes: {st.axis_source}</span>
      {#if st.drift && st.drift.count > 0}
        <span class="stat drift">⚠ dérive: {st.drift.count} cellule(s) &gt; {st.drift.threshold}λ</span>
      {/if}
    </div>
  {/if}

  <div class="modes">
    <button class:on={mode === 'measured'} onclick={() => (mode = 'measured')}>Mesuré (λ)</button>
    <button class:on={mode === 'target'} onclick={() => { mode = 'target'; refresh() }}>Cible λ</button>
    <button class:on={mode === 'error'} onclick={() => { mode = 'error'; refresh() }}>Erreur (mesuré − cible)</button>
    <span class="flex"></span>
    {#if mode === 'measured'}
      <span class="ov">Affiche&nbsp;:
        <select bind:value={overlay}>
          <option value="value">valeur λ</option>
          <option value="count">hit-count</option>
          <option value="std">écart-type</option>
        </select>
      </span>
    {/if}
    {#if mode === 'target'}
      <button class="btn small" onclick={fillTarget}>Remplir cible standard</button>
      <button class="btn small" onclick={() => onOpenMap('sw_lambda_target')}>✎ Éditer la cible</button>
    {/if}
    {#if mode === 'error'}
      <button class="btn small accent" onclick={generate} disabled={busy}>⚙ Générer corrections I/J</button>
    {/if}
  </div>

  <!-- the grid + live operating-point marker -->
  {#if st}
    {@const cols = st.cols}
    <div class="plot">
      <div class="colhead" style="grid-template-columns: 34px repeat({cols}, minmax(0,1fr));">
        <div class="ax corner" title="lignes = tension débit d'air (V) · colonnes = régime (tr/min)">V\rpm</div>
        {#each st.colAxis as c}<div class="ax axc">{c}</div>{/each}
      </div>
      <div class="rowsarea">
        <div class="rowlabels" style="grid-template-rows: repeat({st.rows}, 1fr);">
          {#each st.rowAxis as rv}<div class="ax axr">{rv}</div>{/each}
        </div>
        <div class="cells" style="grid-template-columns: repeat({cols}, minmax(0,1fr)); grid-template-rows: repeat({st.rows}, 1fr);">
          {#each st.rowAxis as rv, r}
            {#each Array(cols) as _, c}
              {#if mode === 'measured'}
                {@const lam = st.cells[r]?.[c]}
                {@const n = st.count[r]?.[c] ?? 0}
                {@const s = st.std[r]?.[c]}
                {@const bg = overlay === 'count' ? countColor(n) : overlay === 'std' ? stdColor(s) : measuredColor(lam)}
                <div class="cell" style="background:{bg};opacity:{freshness(st.last_ts[r]?.[c] ?? null)}" title={cellTitle(r, c)}>
                  {#if overlay === 'count'}{n || ''}
                  {:else if overlay === 'std'}{s ?? ''}
                  {:else}{disp(lam) ?? ''}{/if}
                  {#if overlay === 'value' && n > 0}<i class="cnt">{n}</i>{/if}
                </div>
              {:else if mode === 'target'}
                {@const v = target?.cells?.[r]?.[c] ?? null}
                <div class="cell" style="background:{targetColor(v, target?.min ?? null, target?.max ?? null)}" title="r{r}·c{c}: {v ?? '·'}">
                  {disp(v) ?? ''}
                </div>
              {:else}
                {@const d = err?.cells?.[r]?.[c] ?? null}
                <div class="cell" style="background:{errColor(d)}" title="Δλ r{r}·c{c}: {d ?? '·'}">
                  {d == null ? '' : (d > 0 ? '+' : '') + d}
                </div>
              {/if}
            {/each}
          {/each}
          <!-- live marker overlay — only while sampling is running -->
          {#if marker && st?.active}
            {#if trail.length > 1}
              <svg class="trailsvg" viewBox="0 0 100 100" preserveAspectRatio="none">
                {#each trail.slice(0, -1) as t, i (t.id)}
                  {@const f = (i + 1) / trail.length}
                  <line x1={t.x} y1={t.y} x2={trail[i + 1].x} y2={trail[i + 1].y}
                    stroke="var(--accent)" stroke-linecap="round"
                    vector-effect="non-scaling-stroke"
                    stroke-width={0.8 + f * 3} opacity={f * 0.6} />
                {/each}
              </svg>
            {/if}
            <div class="marker" style="left:{marker.x}%; top:{marker.y}%"></div>
            <div class="marker-tag" style="left:{marker.x}%; top:{marker.y}%">
              {live.state || '—'} · {live.rpm ?? '—'} tr · {asAfr ? 'AFR ' + (disp(live.lam) ?? '—') : 'λ ' + (live.lam ?? '—')}
            </div>
          {/if}
        </div>
      </div>
    </div>
    <div class="legend">
      {#if mode === 'measured'}
        <span><i class="sw" style="background:{lerp(HOT, COLD, 0)}"></i> riche (λ&lt;1)</span>
        <span><i class="sw" style="background:{lerp(HOT, COLD, 1)}"></i> pauvre (λ&gt;1)</span>
        <span class="muted">chiffre coin = nb d'échantillons</span>
      {:else if mode === 'error'}
        <span><i class="sw" style="background:{errColor(-0.15)}"></i> trop riche</span>
        <span><i class="sw" style="background:{errColor(0.15)}"></i> trop pauvre</span>
        <span class="muted">vide = pas assez d'échantillons</span>
      {:else}
        <span class="muted">Cible λ logicielle — jamais envoyée au boîtier. Éditable comme une map.</span>
      {/if}
    </div>
  {:else}
    <div class="empty muted">Démarre l'échantillonnage, puis roule (live/boîtier) ou rejoue un log dans le Logger (▶).</div>
  {/if}

  <!-- snapshots + offline + config -->
  <div class="panels">
    <details class="panel">
      <summary>Snapshots & comparaison</summary>
      <div class="pbody">
        {#if snapshots.length}
          <div class="cmp">
            <select bind:value={cmpA}><option value="">A…</option>{#each snapshots as s}<option value={s.id}>{s.label}</option>{/each}</select>
            <span>−</span>
            <select bind:value={cmpB}><option value="">B…</option>{#each snapshots as s}<option value={s.id}>{s.label}</option>{/each}</select>
            <button class="btn small" onclick={doCompare} disabled={!cmpA || !cmpB}>Comparer</button>
          </div>
          {#if cmp}<p class="muted">Δ {cmp.a.label} − {cmp.b.label} : {cmp.changed} cellule(s) différentes</p>{/if}
        {:else}
          <p class="muted">Aucun snapshot. « ⎘ Figer » mémorise la grille courante.</p>
        {/if}
      </div>
    </details>
    <details class="panel" bind:open={showConfig}>
      <summary>Filtres (gating) & délai sonde</summary>
      <div class="pbody cfg">
        <label>λ min <input type="number" step="0.01" bind:value={gate.lambda_min} /></label>
        <label>λ max <input type="number" step="0.01" bind:value={gate.lambda_max} /></label>
        <label>Transitoire max (rpm/s) <input type="number" step="50" bind:value={gate.max_rpm_per_s} /></label>
        <label>Délai sonde (ms) <input type="number" step="50" bind:value={gate.sensor_delay_ms} /></label>
        <label>Count mini (affichage) <input type="number" step="1" bind:value={gate.min_count_display} /></label>
        <label>Seuil de dérive (λ) <input type="number" step="0.01" bind:value={gate.drift_threshold} /></label>
        <button class="btn small" onclick={applyConfig}>Appliquer</button>
      </div>
    </details>
  </div>
</div>

<style>
  .sv { display: flex; flex-direction: column; gap: 10px; height: 100%; min-height: 0; overflow: auto; }
  .offline-banner { background: var(--danger); color: #fff; padding: 6px 12px; border-radius: 7px; font-size: 13px; font-weight: 600; }
  .bar, .modes { display: flex; align-items: center; gap: 8px; }
  .grp { display: flex; align-items: center; gap: 6px; }
  .flex { flex: 1 1 auto; }
  .btn { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); padding: 5px 12px; border-radius: 6px; cursor: pointer; }
  .btn:hover:not(:disabled) { border-color: var(--accent); }
  .btn:disabled { opacity: 0.45; cursor: default; }
  .btn.small { padding: 3px 10px; font-size: 12px; }
  .btn.go { background: var(--ok); border-color: var(--ok); color: #04221a; font-weight: 600; }
  .btn.stop { background: var(--danger); border-color: var(--danger); color: #fff; font-weight: 600; }
  .btn.accent, .modes .accent { background: var(--accent-weak); border-color: var(--accent); color: var(--text-h); font-weight: 600; }
  .live { color: var(--ok); font-size: 12px; font-weight: 600; }
  .unit-toggle, .modes { }
  .unit-toggle { display: inline-flex; border: 1px solid var(--border); border-radius: 7px; overflow: hidden; }
  .unit-toggle button { background: var(--panel-3); border: 0; color: var(--muted); padding: 4px 12px; cursor: pointer; font-size: 12px; }
  .unit-toggle button.on { background: var(--accent); color: #fff; }

  .stats { display: flex; flex-wrap: wrap; gap: 12px; font-size: 12px; align-items: center; }
  .stat b { color: var(--text-h); }
  .stat.ok { color: var(--ok); }
  .stat.drift { color: var(--danger); font-weight: 600; }
  .muted { color: var(--muted); }

  .modes button { background: var(--panel-3); border: 1px solid var(--border); color: var(--muted); padding: 5px 12px; border-radius: 6px; cursor: pointer; }
  .modes button.on { background: var(--accent-weak); border-color: var(--accent); color: var(--text-h); }
  .ov select, .cfg input, .cmp select { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 3px 6px; }

  .plot { display: flex; flex-direction: column; gap: 1px; min-width: 540px; }
  .colhead { display: grid; gap: 1px; }
  .rowsarea { display: flex; gap: 1px; align-items: stretch; }
  .rowlabels { display: grid; gap: 1px; width: 34px; flex: 0 0 34px; }
  .cells { position: relative; flex: 1 1 auto; display: grid; gap: 1px; min-height: 420px; }
  .ax { font-size: 9px; color: var(--muted); display: flex; align-items: center; justify-content: center; padding: 1px; font-variant-numeric: tabular-nums; }
  .axr { justify-content: flex-end; padding-right: 4px; }
  .corner { font-size: 9px; }
  .cell { position: relative; display: flex; align-items: center; justify-content: center; font-size: 10px; color: rgba(255,255,255,0.92); font-variant-numeric: tabular-nums; border-radius: 2px; transition: background 0.25s ease; }
  .cell .cnt { position: absolute; top: 1px; right: 2px; font-size: 7px; font-style: normal; color: rgba(255,255,255,0.6); }

  /* live operating-point marker + trail */
  .marker { position: absolute; width: 18px; height: 18px; transform: translate(-50%, -50%);
    border-radius: 50%; background: radial-gradient(circle at 35% 35%, #fff, var(--accent) 70%);
    box-shadow: 0 0 10px 3px var(--accent); pointer-events: none; z-index: 6;
    transition: left 0.09s linear, top 0.09s linear; animation: mk-pulse 1.3s ease-in-out infinite; }
  .trailsvg { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 5; overflow: visible; }
  .marker-tag { position: absolute; transform: translate(-50%, calc(-50% - 18px));
    background: rgba(0,0,0,0.74); color: #fff; font-size: 10px; font-variant-numeric: tabular-nums;
    padding: 2px 6px; border-radius: 5px; white-space: nowrap; pointer-events: none; z-index: 7;
    transition: left 0.09s linear, top 0.09s linear; }
  @keyframes mk-pulse {
    0%, 100% { box-shadow: 0 0 8px 2px var(--accent); }
    50% { box-shadow: 0 0 18px 7px var(--accent); }
  }

  .legend { display: flex; gap: 16px; font-size: 11px; color: var(--text); align-items: center; }
  .legend .sw { display: inline-block; width: 12px; height: 12px; border-radius: 3px; vertical-align: middle; margin-right: 4px; }
  .empty { padding: 30px; text-align: center; }

  .panels { display: flex; flex-direction: column; gap: 6px; }
  .panel { border: 1px solid var(--border); border-radius: 8px; background: var(--panel-2); }
  .panel summary { cursor: pointer; padding: 8px 12px; font-size: 13px; color: var(--text-h); }
  .pbody { padding: 6px 12px 12px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .cfg label { display: flex; flex-direction: column; font-size: 11px; color: var(--muted); gap: 3px; }
  .cfg input { width: 110px; }
  .cmp { display: flex; align-items: center; gap: 6px; }
  .logitem { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 5px 10px; cursor: pointer; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .logitem:hover:not(:disabled) { border-color: var(--accent); }
</style>
