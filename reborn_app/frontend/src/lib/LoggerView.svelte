<script lang="ts">
  import { onMount } from 'svelte'
  import { api, type TeleChannel, type LiveSample, type TeleWindow, type LogEntry } from './api'

  // Logger: LIVE streaming + REVUE (review a captured/opened window with scrub + playback).
  // Capture a pass, save it (.reblog), or open a saved pass / a box .lg2 log and replay it.
  const PALETTE = ['#3b9dff', '#34d399', '#fbbf24', '#f87171', '#c084fc', '#22d3ee', '#fb923c']

  let canvas: HTMLCanvasElement | undefined = $state()
  let catalog = $state<TeleChannel[]>([])
  let mode = $state<'live' | 'review'>('live')
  const DEFAULT_CH = [1141, 1123, 1190, 1101, 1104, 1112]  // A/F, allumage, conso (gros) puis le reste
  let selected = $state<number[]>([...DEFAULT_CH])      // currently displayed (live or review)
  let liveSelected: number[] = [...DEFAULT_CH]           // the user's persisted LIVE channel config
  let prefsLoaded = false
  let channelsOpen = $state(false)
  let active = $state<Set<number>>(new Set())  // channels actually receiving a live signal
  const BIG = new Set([1141, 1123, 1190])  // A/F + ignition + fuel consumption = the big gauges
  let latest = $state<LiveSample | null>(null)
  let capturing = $state(false)
  let backendCapturing = $state(false)   // a capture is running in the backend (e.g. AI via MCP)
  let captureCount = $state(0)
  let demo = $state(false)               // simulator (fake data) explicitly enabled
  let boxConnected = $state(false)
  let canSave = $state(false)
  let reviewWin = $state<TeleWindow | null>(null)
  let scrubIdx = $state(0)
  let playing = $state(false)
  let logsOpen = $state(false)
  let logsList = $state<LogEntry[]>([])
  let offlineArmed = $state(false)   // an opened log drives the backend replay stream (sim paused)
  let info = $state('')
  let buffer: LiveSample[] = []
  let playTimer: ReturnType<typeof setInterval> | null = null
  // time-axis viewport (pan/zoom). viewLen 0 = tout. follow = auto-scroll au temps réel (live).
  let viewLen = $state(0)
  let viewStart = $state(0)
  let follow = $state(true)
  let saveFmt = $state<'reblog' | 'lg2'>('reblog')
  let panning = false
  let scrubbing = false
  let lastPanX = 0
  let hoverIdx = $state<number | null>(null)

  function vTotal() { return count() }
  function vLen() { const t = vTotal(); return viewLen > 0 ? Math.min(viewLen, t) : t }
  function vStart() {
    const t = vTotal(), len = vLen()
    if (mode === 'live' && follow) return Math.max(0, t - len)
    return Math.max(0, Math.min(Math.max(0, t - len), viewStart))
  }
  function fitAll() { viewLen = 0; viewStart = 0; if (mode === 'live') follow = true }
  // sample index under a screen x (in canvas-relative coordinates)
  function idxAtX(clientX: number): number {
    if (!canvas) return 0
    const rect = canvas.getBoundingClientRect()
    const frac = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width))
    const start = vStart(), len = vLen()
    return Math.max(0, Math.min(vTotal() - 1, Math.round(start + frac * Math.max(1, len - 1))))
  }
  function onWheel(e: WheelEvent) {
    e.preventDefault()
    const t = vTotal()
    if (t < 2 || !canvas) return
    const len = vLen(), start = vStart()
    const frac = e.offsetX / canvas.clientWidth
    const anchor = start + frac * (len - 1)
    const newLen = Math.max(10, Math.min(t, Math.round(len * (e.deltaY > 0 ? 1.25 : 0.8))))
    viewLen = newLen >= t ? 0 : newLen
    const eff = viewLen || t
    viewStart = Math.max(0, Math.min(t - eff, anchor - frac * (eff - 1)))
    if (mode === 'live') follow = false
  }
  function onCanvasDown(e: MouseEvent) {
    if (mode === 'review') {
      // place the playhead where you click, and scrub by dragging
      scrubbing = true; stopPlay(); scrubIdx = idxAtX(e.clientX)
    } else {
      panning = true; lastPanX = e.clientX; follow = false
    }
  }
  function onCanvasMove(e: MouseEvent) {
    hoverIdx = idxAtX(e.clientX)
    if (scrubbing) { scrubIdx = idxAtX(e.clientX); return }
    if (panning && canvas) {
      const len = vLen(), t = vTotal()
      const dxSamples = ((e.clientX - lastPanX) / canvas.clientWidth) * (len - 1)
      viewStart = Math.max(0, Math.min(Math.max(0, t - len), vStart() - dxSamples))
      lastPanX = e.clientX
    }
  }
  function onCanvasLeave() { hoverIdx = null }

  // available channels depend on the source (sim catalog vs the opened window's channels)
  let available = $derived(
    mode === 'review' && reviewWin
      ? reviewWin.channels.map((c) => ({ channel_id: c.channel_id, label: c.label, unit: c.unit, validity: c.validity, scale_status: c.scale_status }))
      : catalog,
  )
  // channel picker order: detected (live signal) channels first, then the rest
  let channelsSorted = $derived(
    [...available].sort((a, b) => (active.has(b.channel_id) ? 1 : 0) - (active.has(a.channel_id) ? 1 : 0)),
  )
  const meta = (id: number) => available.find((c) => c.channel_id === id)
  const fmt = (v: number | null | undefined) => (v == null ? '·' : Number.isInteger(v) ? String(v) : v.toFixed(2))

  function series(id: number): (number | null)[] {
    if (mode === 'review' && reviewWin) return reviewWin.channels.find((c) => c.channel_id === id)?.values ?? []
    return buffer.map((s) => s.v[id] ?? null)
  }
  function count(): number {
    return mode === 'review' && reviewWin ? reviewWin.sample_count : buffer.length
  }
  function value(id: number): number | null | undefined {
    if (mode === 'review' && reviewWin) return reviewWin.channels.find((c) => c.channel_id === id)?.values[scrubIdx]
    return latest?.v[id]
  }
  let stateNow = $derived(
    mode === 'review' ? reviewWin?.engine_state[scrubIdx] ?? '' : latest?.state ?? '',
  )

  function afColor(id: number, v: number | null | undefined): string {
    if (id !== 1141 || v == null) return 'var(--text-h)'
    if (v > 1.05) return 'var(--danger)'
    if (v < 0.8) return 'var(--accent)'
    return 'var(--ok)'
  }

  onMount(() => {
    api.telemetryCatalog().then((r) => (catalog = r.channels)).catch(() => {})
    // restore the user's persisted live channel selection (backend file — survives restarts)
    api.status().then((s) => {
      const saved = s.prefs?.logger_channels as unknown
      if (Array.isArray(saved) && saved.length) {
        liveSelected = saved.filter((n): n is number => typeof n === 'number')
        if (mode === 'live') selected = [...liveSelected]
      }
    }).catch(() => {}).finally(() => { prefsLoaded = true })
    // Resilient SSE: EventSource normally auto-reconnects, but it can land in a permanently
    // CLOSED state (and the live chart would freeze even though data still flows). Recreate it.
    let es: EventSource | null = null
    let reconnectT: ReturnType<typeof setTimeout> | null = null
    let stopped = false
    function connectSSE() {
      if (stopped) return
      es = new EventSource('/api/telemetry/live')
      es.onmessage = (e) => {
        try {
          const s = JSON.parse(e.data) as LiveSample
          buffer.push(s)
          if (buffer.length > 900) buffer.shift()
          if (mode === 'live') latest = s
          // detect channels that actually receive a real signal. A channel counts as active if
          // EITHER its raw is meaningful (not invalid -4096, not stuck at 0) OR its scaled value is
          // non-zero — the injection-adjustment channels only carry signal in the scaled value, and
          // only once the box starts applying (post throttle blip), so raw-only missed them.
          let changed = false
          const raw = s.raw ?? {}
          const vv = s.v ?? {}
          const ids = new Set<string>([...Object.keys(raw), ...Object.keys(vv)])
          for (const k of ids) {
            const id = +k
            if (active.has(id)) continue
            const r = raw[k as unknown as number]
            const val = vv[k as unknown as number]
            const rawSignal = r != null && r !== -4096 && r !== 0
            const valSignal = val != null && Math.abs(val) > 1e-6
            if (rawSignal || valSignal) { active.add(id); changed = true }
          }
          if (changed) active = new Set(active)  // trigger reactivity
        } catch {
          /* ignore */
        }
      }
      es.onerror = () => {
        // if the connection is permanently closed, drop it and reconnect shortly
        if (es && es.readyState === EventSource.CLOSED && !stopped) {
          es.close(); es = null
          if (reconnectT) clearTimeout(reconnectT)
          reconnectT = setTimeout(connectSSE, 1000)
        }
      }
    }
    connectSSE()
    const iv = setInterval(() => mode === 'live' && draw(), 80)
    const cv = setInterval(pollCapture, 1200)   // reflect AI/MCP recording state in the UI
    pollCapture()
    return () => {
      stopped = true
      es?.close()
      if (reconnectT) clearTimeout(reconnectT)
      clearInterval(iv)
      clearInterval(cv)
      if (playTimer) clearInterval(playTimer)
    }
  })

  function draw() {
    const cv = canvas
    if (!cv) return
    const ctx = cv.getContext('2d')
    if (!ctx) return
    const W = (cv.width = cv.clientWidth)
    const H = (cv.height = cv.clientHeight)
    ctx.clearRect(0, 0, W, H)
    const n = count()
    if (n < 2 || selected.length === 0) return
    const start = vStart(), len = vLen(), end = start + len
    const span = Math.max(1, len - 1)
    const xOf = (i: number) => ((i - start) / span) * W
    const i0 = Math.max(0, Math.floor(start))
    const i1 = Math.min(n - 1, Math.ceil(end))
    const cursor = mode === 'review' ? scrubIdx : null
    const bandH = H / selected.length
    selected.forEach((id, bi) => {
      const vals = series(id)
      // Y-range follows the VISIBLE window so zooming rescales vertically.
      const nums: number[] = []
      for (let i = i0; i <= i1; i++) { const v = vals[i]; if (v != null) nums.push(v) }
      if (!nums.length) return
      let lo = Math.min(...nums)
      let hi = Math.max(...nums)
      if (hi - lo < 1e-6) hi = lo + 1
      const y0 = bi * bandH
      ctx.strokeStyle = 'rgba(255,255,255,0.06)'
      ctx.strokeRect(0, y0, W, bandH)
      ctx.fillStyle = PALETTE[bi % PALETTE.length]
      ctx.font = '11px system-ui'
      ctx.fillText(`${meta(id)?.label ?? id} (${meta(id)?.unit ?? ''})`, 6, y0 + 13)
      ctx.beginPath()
      ctx.strokeStyle = PALETTE[bi % PALETTE.length]
      ctx.lineWidth = 1.5
      let started = false
      for (let i = i0; i <= i1; i++) {
        const v = vals[i]
        if (v == null) { started = false; continue }
        const x = xOf(i)
        const y = y0 + bandH - 6 - ((v - lo) / (hi - lo)) * (bandH - 16)
        if (!started) { ctx.moveTo(x, y); started = true } else ctx.lineTo(x, y)
      }
      ctx.stroke()
    })
    if (cursor != null && cursor >= start && cursor <= end) {
      const x = xOf(cursor)
      ctx.strokeStyle = 'rgba(255,255,255,0.6)'
      ctx.lineWidth = 1
      ctx.beginPath()
      ctx.moveTo(x, 0)
      ctx.lineTo(x, H)
      ctx.stroke()
    }
    // hover readout: a fainter line than the playhead, with the value of each channel
    if (hoverIdx != null && hoverIdx >= start && hoverIdx <= end && hoverIdx !== cursor) {
      const hx = xOf(hoverIdx)
      ctx.strokeStyle = 'rgba(255,255,255,0.2)'
      ctx.lineWidth = 1
      ctx.beginPath()
      ctx.moveTo(hx, 0)
      ctx.lineTo(hx, H)
      ctx.stroke()
      ctx.font = '10px system-ui'
      ctx.textBaseline = 'top'
      selected.forEach((id, bi) => {
        const v = series(id)[hoverIdx as number]
        if (v == null) return
        const txt = `${fmt(v)} ${meta(id)?.unit ?? ''}`.trim()
        const tw = ctx.measureText(txt).width
        const tx = hx + 6 + tw > W ? hx - 6 - tw : hx + 6
        const ty = bi * bandH + 3
        ctx.fillStyle = 'rgba(8,10,14,0.7)'
        ctx.fillRect(tx - 3, ty - 1, tw + 6, 14)
        ctx.fillStyle = PALETTE[bi % PALETTE.length]
        ctx.fillText(txt, tx, ty)
      })
    }
  }

  $effect(() => {
    // redraw review when scrub/selection/window changes
    void scrubIdx
    void selected
    void reviewWin
    void viewStart
    void viewLen
    void follow
    void hoverIdx
    if (mode === 'review') draw()
  })

  // persist the LIVE channel selection (backend file) whenever the user changes it
  $effect(() => {
    const sel = selected
    if (prefsLoaded && mode === 'live') {
      liveSelected = [...sel]
      void api.setPref('logger_channels', sel)
    }
  })

  function setMode(m: 'live' | 'review') {
    mode = m
    if (m === 'live') {
      stopPlay()
      if (offlineArmed) { void api.replayClear(); offlineArmed = false }  // resume the live sim
      selected = [...liveSelected]   // restore the user's saved live config (not a hard default)
      follow = true
      viewLen = 0
    }
  }

  async function pollCapture() {
    try {
      const s = await api.status()
      backendCapturing = !!s.capture?.capturing
      captureCount = s.capture?.count ?? 0
      const newDemo = !!s.demo
      if (demo && !newDemo) buffer = []   // demo just turned off -> drop stale fake samples
      demo = newDemo
      boxConnected = !!s.box?.connected
    } catch { /* ignore */ }
  }

  async function toggleCapture() {
    if (offlineArmed) { await api.replayClear(); offlineArmed = false }  // capture is always live
    if (!capturing) {
      await api.captureStart('passe')
      capturing = true
      canSave = false
    } else {
      const w = await api.captureStop()
      capturing = false
      canSave = w.sample_count > 0
      openReview(w)
      info = `Passe capturée : ${w.sample_count} échantillons`
    }
  }

  function openReview(w: TeleWindow) {
    reviewWin = w
    selected = w.channels.slice(0, 4).map((c) => c.channel_id)
    scrubIdx = Math.max(0, w.sample_count - 1)
    viewLen = 0
    viewStart = 0
    setMode('review')
  }

  function defaultPassName(ext: string): string {
    const d = new Date()
    const p = (n: number) => String(n).padStart(2, '0')
    const stamp = `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`
    return `${stamp}_passe${ext}`
  }

  async function savePass() {
    try {
      // "Enregistrer sous" natif à chaque fois. Le FORMAT est choisi dans l'app (saveFmt)
      // et imposé au backend via l'extension — le filtre natif seul n'est pas fiable.
      const ext = saveFmt === 'lg2' ? '.lg2' : '.reblog'
      const pw = (window as unknown as { pywebview?: { api?: { save_reblog?: (n: string, fmt: string) => Promise<string> } } }).pywebview
      let path: string | undefined
      if (pw?.api?.save_reblog) {
        path = await pw.api.save_reblog(defaultPassName(ext), ext)
        if (!path) return // annulé
      }
      const r = await api.captureSave('passe', path)
      info = `Enregistré : ${r.name}`
    } catch (e) {
      info = 'Erreur enregistrement : ' + String(e)
    }
  }

  async function openLogs() {
    // Native Open dialog (like Save-As); fall back to the in-app list in browser/dev.
    const pw = (window as unknown as { pywebview?: { api?: { open_log_file?: () => Promise<string> } } }).pywebview
    if (pw?.api?.open_log_file) {
      try {
        const path = await pw.api.open_log_file()
        if (!path) return // cancelled
        const w = await api.replayLoad(path)      // decode + arm backend replay (feeds the sampler)
        offlineArmed = true
        openReview(w)
        info = `${path.split(/[\\/]/).pop()} — ${w.sample_count} échantillons — ▶ pour rejouer (l'échantillonneur peut binner)`
      } catch (e) {
        info = 'Erreur ouverture : ' + String(e)
      }
      return
    }
    logsOpen = true
    try {
      logsList = (await api.logs()).logs
    } catch {
      logsList = []
    }
  }
  async function pickLog(l: LogEntry) {
    logsOpen = false
    try {
      const w = await api.replayLoad(l.path)      // decode + arm backend replay
      offlineArmed = true
      openReview(w)
      info = `${l.name} — ${w.sample_count} échantillons — ▶ pour rejouer (l'échantillonneur peut binner)`
    } catch (e) {
      info = 'Erreur ouverture : ' + String(e)
    }
  }

  async function play() {
    if (!reviewWin) return
    if (offlineArmed) { await api.replaySeek(scrubIdx); await api.replayPlay() }  // drive the shared stream
    playing = true
    playTimer = setInterval(() => {
      if (!reviewWin) return
      scrubIdx = scrubIdx + 1
      if (scrubIdx >= reviewWin.sample_count - 1) {
        scrubIdx = reviewWin.sample_count - 1
        stopPlay()
      }
    }, Math.max(16, 1000 / (reviewWin.sample_rate_hz || 20)))
  }
  function stopPlay() {
    playing = false
    if (offlineArmed) void api.replayPause()
    if (playTimer) { clearInterval(playTimer); playTimer = null }
  }

  function toggle(id: number) {
    selected = selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]
  }

  const STATE_FR: Record<string, string> = {
    idle: 'ralenti', accel: 'accélération', cruise: 'croisière',
    decel: 'décélération', fuel_cut: 'coupure injection',
  }
  const stateLabel = (s: string) => STATE_FR[s] ?? s
</script>

<svelte:window onmouseup={() => { if (scrubbing && offlineArmed) void api.replaySeek(scrubIdx); panning = false; scrubbing = false }} />

<div class="logger">
  <div class="bar">
    <div class="seg">
      <button class:on={mode === 'live'} type="button" onclick={() => setMode('live')}>Live</button>
      <button class:on={mode === 'review'} type="button" disabled={!reviewWin} onclick={() => setMode('review')}>Revue</button>
    </div>
    {#if mode === 'live'}
      <button class="cap" class:rec={capturing} type="button" onclick={toggleCapture}>
        {capturing ? '■ Arrêter' : '● Capturer une passe'}
      </button>
    {:else if reviewWin}
      <button type="button" onclick={() => (playing ? stopPlay() : play())}>{playing ? '⏸' : '▶'}</button>
      <input class="scrub" type="range" min="0" max={reviewWin.sample_count - 1} bind:value={scrubIdx} onchange={() => offlineArmed && api.replaySeek(scrubIdx)} />
      {#if offlineArmed}<span class="cap-info">⟳ rejeu → échantillonneur</span>{/if}
      <span class="cap-info">{scrubIdx + 1}/{reviewWin.sample_count}</span>
    {/if}
    {#if backendCapturing && !capturing}
      <span class="rec-badge">● ENREGISTREMENT IA · {captureCount} éch.</span>
    {/if}
    <select class="fmt" bind:value={saveFmt} title="Format d'enregistrement de la passe">
      <option value="reblog">.reblog</option>
      <option value="lg2">.lg2 (boîtier)</option>
    </select>
    <button type="button" disabled={!canSave} onclick={savePass} title="Enregistrer la passe sous… (format ci-contre)">Enregistrer sous…</button>
    <button type="button" onclick={openLogs}>Ouvrir un log</button>
    <button type="button" onclick={() => (channelsOpen = true)} title="Choisir les canaux à afficher">☑ Canaux ({selected.length})</button>
    <button type="button" onclick={fitAll} title="Voir tout (réinitialiser le zoom)">Tout</button>
    {#if mode === 'live'}
      <button type="button" class:follow-on={follow} onclick={() => (follow = true)} title="Revenir au temps réel">{follow ? '● Suivi' : 'Suivre'}</button>
    {/if}
    <span class="spacer"></span>
    {#if boxConnected}<span class="src ok">● boîtier</span>
    {:else if demo}<span class="src demo">● DÉMO</span>
    {:else}<span class="src none">⚠ pas de source</span>{/if}
    {#if info}<span class="info">{info}</span>{/if}
    {#if stateNow}<span class="state">état : <strong>{stateLabel(stateNow)}</strong></span>{/if}
  </div>

  <div class="gauges">
    {#each selected as id, i}
      <div class="gauge" class:big={BIG.has(id)} style="border-color:{PALETTE[i % PALETTE.length]}33">
        <div class="g-label">{meta(id)?.label ?? id}</div>
        <div class="g-val" style="color:{afColor(id, value(id))}">
          {fmt(value(id))}<span class="g-unit">{meta(id)?.unit ?? ''}</span>
        </div>
      </div>
    {/each}
  </div>

  <canvas bind:this={canvas} class="chart" class:review={mode === 'review'} onwheel={onWheel} onmousedown={onCanvasDown} onmousemove={onCanvasMove} onmouseleave={onCanvasLeave}></canvas>
</div>

{#if channelsOpen}
  <div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) (channelsOpen = false) }}>
    <div class="logs-dialog" role="dialog" aria-modal="true" aria-label="Canaux à afficher" tabindex="-1">
      <header><span>Canaux à afficher</span><button class="x" type="button" onclick={() => (channelsOpen = false)}>✕</button></header>
      <div class="ch-tools">
        <button type="button" onclick={() => (selected = available.filter((c) => active.has(c.channel_id)).map((c) => c.channel_id))}>● Cocher les détectés ({active.size})</button>
        <button type="button" onclick={() => (selected = available.map((c) => c.channel_id))}>Tout cocher</button>
        <button type="button" onclick={() => (selected = [])}>Tout décocher</button>
        <span class="muted">● = reçoit un signal du moteur</span>
      </div>
      <div class="ch-grid">
        {#each channelsSorted as c}
          <label class="ch-row" class:detected={active.has(c.channel_id)}>
            <input type="checkbox" checked={selected.includes(c.channel_id)} onchange={() => toggle(c.channel_id)} />
            <span class="dot" class:on={active.has(c.channel_id)}></span>
            <span class="ch-name">{c.label}</span>
            <span class="ch-unit">{c.unit}</span>
          </label>
        {/each}
      </div>
      <footer class="ch-foot"><button class="primary" type="button" onclick={() => (channelsOpen = false)}>OK</button></footer>
    </div>
  </div>
{/if}

{#if logsOpen}
  <div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) (logsOpen = false) }}>
    <div class="logs-dialog" role="dialog" aria-modal="true" aria-label="Ouvrir un log" tabindex="-1">
      <header><span>Ouvrir un log</span><button class="x" type="button" onclick={() => (logsOpen = false)}>✕</button></header>
      <div class="logs-body">
        {#if logsList.length === 0}
          <p class="muted">Aucun log. Capture une passe puis « Enregistrer la passe ».</p>
        {:else}
          {#each logsList as l}
            <button class="logrow" type="button" onclick={() => pickLog(l)}>
              <span class="kind {l.kind}">{l.kind === 'reborn' ? 'passe' : '.lg2'}</span>
              <span class="logname">{l.name}</span>
              <span class="muted">{Math.round(l.size / 1024)} ko</span>
            </button>
          {/each}
        {/if}
      </div>
    </div>
  </div>
{/if}

<style>
  .logger { flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0; gap: 8px; }
  .src { font-size: 12px; font-weight: 600; }
  .src.ok { color: var(--ok); }
  .src.demo { color: var(--warn, #fbbf24); }
  .src.none { color: var(--danger); }
  .bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .bar button { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); padding: 5px 12px; border-radius: 6px; cursor: pointer; }
  .bar button:hover:not(:disabled) { border-color: var(--accent); }
  .bar button:disabled { opacity: 0.45; cursor: default; }
  .seg { display: flex; border: 1px solid var(--border); border-radius: 7px; overflow: hidden; }
  .seg button { border: 0; border-radius: 0; }
  .seg button.on { background: var(--accent-weak); color: var(--text-h); }
  .cap.rec { background: var(--danger); border-color: var(--danger); color: #fff; }
  .rec-badge { display: inline-flex; align-items: center; gap: 5px; background: var(--danger); color: #fff; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 6px; animation: rec-blink 1.2s steps(2, start) infinite; }
  @keyframes rec-blink { 0%, 50% { opacity: 1; } 50.01%, 100% { opacity: 0.45; } }
  .scrub { flex: 0 1 240px; accent-color: var(--accent); }
  .cap-info, .info { color: var(--muted); font-size: 12px; }
  .spacer { flex: 1 1 auto; }
  .state { color: var(--muted); font-size: 13px; }
  .state strong { color: var(--accent); }
  .gauges { display: flex; gap: 8px; flex-wrap: wrap; }
  .gauge { border: 1px solid var(--border); border-radius: 8px; padding: 6px 12px; min-width: 92px; background: var(--panel); }
  .g-label { font-size: 11px; color: var(--muted); }
  .g-val { font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .g-unit { font-size: 12px; color: var(--muted); margin-left: 3px; font-weight: 400; }
  .gauge.big { min-width: 150px; padding: 8px 18px; border-width: 2px; background: var(--panel-2); }
  .gauge.big .g-label { font-size: 13px; }
  .gauge.big .g-val { font-size: 40px; }
  .gauge.big .g-unit { font-size: 16px; }
  canvas { flex: 1 1 auto; width: 100%; min-height: 200px; border: 1px solid var(--border); border-radius: 8px; background: var(--panel); cursor: grab; }
  canvas:active { cursor: grabbing; }
  canvas.review { cursor: crosshair; }
  .fmt { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 5px 6px; cursor: pointer; }
  .bar button.follow-on { background: var(--ok); border-color: var(--ok); color: #04221a; }
  .picker { display: flex; gap: 5px; flex-wrap: wrap; }
  .chip { background: var(--panel-2); border: 1px solid var(--border); color: var(--muted); padding: 4px 10px; border-radius: 999px; cursor: pointer; font-size: 12px; }
  .chip.on { background: var(--accent-weak); border-color: var(--accent); color: var(--text-h); }
  .chip.phantom { opacity: 0.7; }
  .muted { color: var(--muted); }
  .overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.55); display: grid; place-items: center; z-index: 60; }
  .logs-dialog { width: 560px; max-width: 92vw; max-height: 80vh; background: var(--panel); border: 1px solid var(--border-strong); border-radius: 12px; box-shadow: var(--shadow); display: flex; flex-direction: column; overflow: hidden; }
  .logs-dialog header { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; background: var(--panel-2); border-bottom: 1px solid var(--border); color: var(--text-h); font-weight: 600; }
  .x { background: none; border: 0; color: var(--muted); cursor: pointer; font-size: 16px; }
  .logs-body { padding: 8px; overflow: auto; display: flex; flex-direction: column; gap: 4px; }
  .logrow { display: flex; align-items: center; gap: 10px; background: var(--panel-2); border: 1px solid var(--border); border-radius: 7px; padding: 8px 12px; color: var(--text); cursor: pointer; text-align: left; }
  .logrow:hover { border-color: var(--accent); }
  .ch-tools { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
  .ch-tools button { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); padding: 4px 10px; border-radius: 6px; cursor: pointer; }
  .ch-tools button:hover { border-color: var(--accent); }
  .ch-grid { padding: 10px 12px; overflow: auto; display: grid; grid-template-columns: 1fr 1fr; gap: 4px 18px; }
  .ch-row { display: flex; align-items: center; gap: 8px; padding: 5px 6px; border-radius: 6px; color: var(--text); cursor: pointer; }
  .ch-row:hover { background: var(--panel-2); }
  .ch-row input { accent-color: var(--accent); cursor: pointer; }
  .ch-name { flex: 1 1 auto; }
  .ch-unit { color: var(--muted); font-size: 12px; }
  .ch-row .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--border-strong); flex: 0 0 auto; }
  .ch-row .dot.on { background: var(--ok); box-shadow: 0 0 5px var(--ok); }
  .ch-row.detected { background: var(--accent-weak); }
  .ch-row.detected .ch-name { color: var(--text-h); font-weight: 600; }
  .ch-warn { color: var(--warn, #fbbf24); }
  .ch-foot { display: flex; justify-content: flex-end; padding: 10px 12px; border-top: 1px solid var(--border); background: var(--panel-2); }
  .ch-foot .primary { background: var(--accent); border: 1px solid var(--accent); color: #fff; padding: 6px 18px; border-radius: 7px; cursor: pointer; }
  .kind { font-size: 10px; padding: 2px 7px; border-radius: 999px; flex: 0 0 auto; }
  .kind.reborn { background: var(--accent-weak); color: var(--accent); }
  .kind.box { background: var(--panel-3); color: var(--muted); }
  .logname { flex: 1 1 auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
