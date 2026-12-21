<script lang="ts">
  import { onMount } from 'svelte'
  import { api, type MapTree, type Status, type DecodedMap, type Sample, type Proposal } from './lib/api'
  import MapGrid from './lib/MapGrid.svelte'
  import MapSurface3D from './lib/MapSurface3D.svelte'
  import ParameterDialog from './lib/ParameterDialog.svelte'
  import ApprovalDialog from './lib/ApprovalDialog.svelte'
  import LoggerView from './lib/LoggerView.svelte'
  import SamplingView from './lib/SamplingView.svelte'

  const menus = ['Fichier', 'Édition', 'Affichage', 'Unité', 'Logger', 'Communication', 'Aide']

  let theme = $state<'dark' | 'light'>(
    (typeof localStorage !== 'undefined' && localStorage.getItem('reborn-theme') === 'light') ? 'light' : 'dark',
  )
  let status = $state<Status | null>(null)
  let tree = $state<MapTree | null>(null)
  let paramOpen = $state(false)
  let samplesOpen = $state(false)
  let samples = $state<Sample[]>([])
  let recentList = $state<{ path: string; name: string; exists: boolean }[]>([])
  let viewModeByKey = $state<Record<string, '2d' | '3d'>>({})
  const vmode = (k: string): '2d' | '3d' => viewModeByKey[k] ?? '2d'
  function setVmode(k: string, m: '2d' | '3d') { viewModeByKey = { ...viewModeByKey, [k]: m } }
  let openMenu = $state<string | null>(null)
  let pressureUnit = $state('PSI')
  let activeProposal = $state<Proposal | null>(null)
  let toast = $state<string | null>(null)

  // --- VS Code-style editor: a recursive grid of split panes (row/col, nested, in-app) ---
  type Tab = { id: string; kind: 'map' | 'logger' | 'sampling'; mapId?: string; title: string }
  type Group = { id: number; tabs: string[]; active: string | null }
  type Leaf = { kind: 'leaf'; nid: number; group: Group }
  type Split = { kind: 'split'; nid: number; dir: 'row' | 'col'; sizes: number[]; children: LayoutNode[] }
  type LayoutNode = Leaf | Split

  let nextNid = 1
  let nextGid = 2
  function newLeaf(group: Group): Leaf {
    return { kind: 'leaf', nid: nextNid++, group }
  }

  let tabsById = $state<Record<string, Tab>>({})
  let mapCache = $state<Record<string, DecodedMap>>({})
  let root = $state<LayoutNode>(newLeaf({ id: 1, tabs: [], active: null }))
  let activeGroupId = $state(1)
  let dockWidth = $state(270)
  let dragTab = $state<{ tabId: string } | null>(null)
  let dropHint = $state<{ gid: number; side: string } | null>(null)

  function* leaves(n: LayoutNode): Generator<Group> {
    if (n.kind === 'leaf') yield n.group
    else for (const c of n.children) yield* leaves(c)
  }
  function findGroup(gid: number): Group | undefined {
    for (const g of leaves(root)) if (g.id === gid) return g
    return undefined
  }
  function activeTab(): Tab | null {
    const g = findGroup(activeGroupId)
    return g?.active ? tabsById[g.active] ?? null : null
  }
  function activeMap(): DecodedMap | null {
    const t = activeTab()
    return t?.kind === 'map' && t.mapId ? mapCache[t.mapId] ?? null : null
  }
  let selectedId = $derived.by(() => {
    const t = activeTab()
    return t?.kind === 'map' ? t.mapId ?? null : null
  })

  function replaceLeafNode(n: LayoutNode, gid: number, repl: LayoutNode): LayoutNode {
    if (n.kind === 'leaf') return n.group.id === gid ? repl : n
    return { ...n, children: n.children.map((c) => replaceLeafNode(c, gid, repl)) }
  }
  function prune() {
    const rec = (n: LayoutNode): LayoutNode | null => {
      if (n.kind === 'leaf') return n.group.tabs.length > 0 ? n : null
      const kids = n.children.map(rec).filter(Boolean) as LayoutNode[]
      if (kids.length === 0) return null
      if (kids.length === 1) return kids[0]
      return { ...n, children: kids, sizes: kids.map(() => 100 / kids.length) }
    }
    root = rec(root) ?? newLeaf({ id: nextGid++, tabs: [], active: null })
    if (!findGroup(activeGroupId)) {
      const first = [...leaves(root)][0]
      if (first) activeGroupId = first.id
    }
  }

  function focusOrAdd(tabId: string) {
    for (const g of leaves(root)) {
      if (g.tabs.includes(tabId)) { activeGroupId = g.id; g.active = tabId; root = root; return }
    }
    const g = findGroup(activeGroupId) ?? [...leaves(root)][0]
    if (g) { if (!g.tabs.includes(tabId)) g.tabs = [...g.tabs, tabId]; g.active = tabId; activeGroupId = g.id; root = root }
  }
  async function openMap(mapId: string) {
    if (!mapCache[mapId]) {
      try { mapCache = { ...mapCache, [mapId]: await api.map(mapId) } }
      catch (e) { flash('Erreur map : ' + String(e)); return }
    }
    const tabId = 'map:' + mapId
    if (!tabsById[tabId]) tabsById = { ...tabsById, [tabId]: { id: tabId, kind: 'map', mapId, title: mapCache[mapId]?.name ?? mapId } }
    focusOrAdd(tabId)
  }
  function openLogger() {
    if (!tabsById.logger) tabsById = { ...tabsById, logger: { id: 'logger', kind: 'logger', title: 'Logger' } }
    focusOrAdd('logger')
  }
  async function toggleDemo() {
    try { await api.setDemo(!status?.demo); await refreshStatusTree() }
    catch (e) { flash('Démo : ' + String(e)) }
  }
  function openSampling() {
    if (!tabsById.sampling) tabsById = { ...tabsById, sampling: { id: 'sampling', kind: 'sampling', title: 'Échantillonnage A/F' } }
    focusOrAdd('sampling')
  }
  function setActive(gid: number, tabId: string) {
    const g = findGroup(gid)
    if (g) { activeGroupId = gid; g.active = tabId; root = root }
  }
  function closeTab(gid: number, tabId: string) {
    const g = findGroup(gid)
    if (!g) return
    const i = g.tabs.indexOf(tabId)
    g.tabs = g.tabs.filter((t) => t !== tabId)
    if (g.active === tabId) g.active = g.tabs[Math.max(0, i - 1)] ?? g.tabs[0] ?? null
    prune()
  }
  function moveTab(tabId: string, toGid: number) {
    for (const g of [...leaves(root)]) {
      if (g.tabs.includes(tabId)) { g.tabs = g.tabs.filter((t) => t !== tabId); if (g.active === tabId) g.active = g.tabs[0] ?? null }
    }
    const tg = findGroup(toGid)
    if (tg) { if (!tg.tabs.includes(tabId)) tg.tabs = [...tg.tabs, tabId]; tg.active = tabId; activeGroupId = toGid }
    prune()
  }
  // VS Code-style edge drop: dropping a dragged tab on a group edge splits in that direction.
  function dropSplit(targetGid: number, side: string) {
    const tabId = dragTab?.tabId
    dragTab = null
    dropHint = null
    if (!tabId) return
    if (side === 'center') { moveTab(tabId, targetGid); return }
    const dir: 'row' | 'col' = side === 'left' || side === 'right' ? 'row' : 'col'
    const before = side === 'left' || side === 'top'
    for (const g of [...leaves(root)]) {
      if (g.tabs.includes(tabId)) { g.tabs = g.tabs.filter((t) => t !== tabId); if (g.active === tabId) g.active = g.tabs[0] ?? null }
    }
    const target = findGroup(targetGid)
    if (!target) { prune(); return }
    const ng: Group = { id: nextGid++, tabs: [tabId], active: tabId }
    const split: Split = {
      kind: 'split', nid: nextNid++, dir, sizes: [50, 50],
      children: before ? [newLeaf(ng), newLeaf(target)] : [newLeaf(target), newLeaf(ng)],
    }
    root = replaceLeafNode(root, targetGid, split)
    activeGroupId = ng.id
    prune()
  }

  function startDockResize(e: MouseEvent) {
    e.preventDefault()
    const move = (ev: MouseEvent) => (dockWidth = Math.min(480, Math.max(180, ev.clientX)))
    const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up) }
    window.addEventListener('mousemove', move)
    window.addEventListener('mouseup', up)
  }
  function startResize(e: MouseEvent, split: Split, i: number) {
    e.preventDefault()
    const container = (e.currentTarget as HTMLElement).parentElement!
    const move = (ev: MouseEvent) => {
      const r = container.getBoundingClientRect()
      const total = split.dir === 'row' ? r.width : r.height
      const posPx = split.dir === 'row' ? ev.clientX - r.left : ev.clientY - r.top
      const before = split.sizes.slice(0, i).reduce((a, b) => a + b, 0)
      const pair = split.sizes[i] + split.sizes[i + 1]
      let a = Math.max(10, Math.min(pair - 10, (posPx / total) * 100 - before))
      split.sizes[i] = a
      split.sizes[i + 1] = pair - a
      root = root
    }
    const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up) }
    window.addEventListener('mousemove', move)
    window.addEventListener('mouseup', up)
  }

  type MenuItem = { label: string; run?: () => void; disabled?: boolean; sep?: boolean }
  function menuItems(name: string): MenuItem[] {
    switch (name) {
      case 'Fichier':
        return [
          { label: 'Ouvrir .EM2…', run: openSamples },
          { label: 'Enregistrer  (Ctrl+S)', run: saveFile, disabled: !status?.dirty },
          { label: 'Enregistrer sous…  (Ctrl+Maj+S)', run: saveAsFile, disabled: !status?.source },
          { sep: true, label: '' },
          { label: 'Exporter vers le boîtier', run: exportBox, disabled: !status?.dirty },
        ]
      case 'Édition':
        return [
          { label: 'Annuler', run: menuUndo, disabled: !activeMap()?.canUndo },
          { label: 'Refaire', run: menuRedo, disabled: !activeMap()?.canRedo },
        ]
      case 'Affichage':
        return [
          { label: 'Ouvrir le Logger', run: openLogger },
          { label: 'Échantillonnage A/F', run: openSampling },
          { sep: true, label: '' },
          { label: theme === 'dark' ? '☀ Thème clair' : '☾ Thème sombre', run: () => (theme = theme === 'dark' ? 'light' : 'dark') },
        ]
      case 'Unité':
        return ['x100 kPa', 'kg/cm²', 'mmHg', 'PSI'].map((u) => ({
          label: (pressureUnit === u ? '● ' : '    ') + u,
          run: () => (pressureUnit = u),
        }))
      case 'Logger':
        return [
          { label: 'Ouvrir le Logger', run: openLogger },
          { sep: true, label: '' },
          { label: (status?.demo ? '● ' : '○ ') + 'Démo (simulation)', run: toggleDemo },
        ]
      case 'Communication':
        return status?.box?.connected
          ? [
              { label: 'Ré-importer du boîtier', run: importBox },
              { label: 'Déconnecter le boîtier', run: disconnectBox },
              { sep: true, label: '' },
              { label: 'Exporter vers le boîtier', run: exportBox, disabled: !status?.dirty },
            ]
          : [
              { label: 'Connecter le boîtier (import direct)', run: connectBox },
              { sep: true, label: '' },
              { label: 'Exporter vers le boîtier', run: exportBox, disabled: !status?.dirty },
            ]
      case 'Aide':
        return [{ label: 'À propos', run: about }]
      default:
        return []
    }
  }

  function flash(msg: string) {
    toast = msg
    setTimeout(() => (toast = null), 4500)
  }
  // pretty file size (octets -> ko / Mo, French decimal comma) and short path (parent folder only)
  function fmtSize(b: number | null): string {
    if (b == null) return ''
    if (b < 1024) return `${b} o`
    if (b < 1024 * 1024) return `${(b / 1024).toFixed(1).replace('.', ',')} ko`
    return `${(b / (1024 * 1024)).toFixed(1).replace('.', ',')} Mo`
  }
  function shortPath(p: string): string {
    const parts = p.split(/[\\/]/).filter(Boolean)
    return parts.length >= 2 ? `…/${parts[parts.length - 2]}` : p
  }
  function onMapUpdate(m: DecodedMap) {
    mapCache = { ...mapCache, [m.id]: m }
    // confirm (or surface failure of) the live write to the box, so an edit is never ambiguous
    const bw = m.box_write
    if (bw) {
      if (bw.ok) flash(`✍ ${bw.rows} ligne(s) → boîtier (${bw.frames_sent} trame(s))`)
      else flash(`⚠ Écriture boîtier échouée : ${bw.error ?? 'inconnue'}`)
    }
    void api.status().then((s) => (status = s)).catch(() => {})
    void api.maps().then((t) => (tree = t)).catch(() => {})
  }
  let lastEm2Path: string | null = null
  function defaultEm2Name(): string {
    const src = status?.source
    if (src) {
      const base = (src.split(/[\\/]/).pop() ?? 'tune').replace(/\.(EM2|em2)$/, '')
      return base.endsWith('_reborn') ? base + '.EM2' : base + '_reborn.EM2'
    }
    return 'tune_reborn.EM2'
  }
  async function saveAsFile() {
    const pw = (window as unknown as { pywebview?: { api?: { save_em2?: (n: string) => Promise<string> } } }).pywebview
    try {
      if (pw?.api?.save_em2) {
        const path = await pw.api.save_em2(defaultEm2Name())
        if (!path) return // cancelled
        const r = await api.save(path)
        lastEm2Path = r.saved
        await refreshStatusTree(); flash(`Enregistré : ${r.saved}`)
      } else {
        const r = await api.save(); lastEm2Path = r.saved
        await refreshStatusTree(); flash(`Enregistré : ${r.saved}`)
      }
    } catch (e) { flash('Erreur sauvegarde : ' + String(e)) }
  }
  async function saveFile() {
    // "Enregistrer": quick-save to the last chosen file; first time falls back to Save-As.
    if (!lastEm2Path) { await saveAsFile(); return }
    try { const r = await api.save(lastEm2Path); await refreshStatusTree(); flash(`Enregistré : ${r.saved}`) }
    catch (e) { flash('Erreur sauvegarde : ' + String(e)) }
  }
  async function exportBox() {
    try { const r = await api.exportBox(); flash(r.reason || `Export : ${r.status}`) }
    catch (e) { flash('Erreur export : ' + String(e)) }
  }
  let boxBusy = $state(false)
  async function connectBox() {
    if (boxBusy) return
    boxBusy = true; flash('Connexion au boîtier…')
    try { await api.connectBox(); await refreshAll(); flash('Boîtier connecté — configuration importée, télémétrie live') }
    catch (e) { flash('Boîtier : ' + String(e)) }
    finally { boxBusy = false }
  }
  // Auto-connect: try silently on startup and keep retrying while disconnected (hot-plug).
  // No error flash when absent — the app simply stays offline until a box appears.
  async function autoConnect() {
    if (boxBusy || status?.box?.connected) return
    boxBusy = true
    try { await api.connectBox(); await refreshAll(); flash('Boîtier détecté — connecté, configuration importée, télémétrie live') }
    catch { /* no box present — stay offline, retry later */ }
    finally { boxBusy = false }
  }
  async function importBox() {
    boxBusy = true
    try { await api.importBox(); await refreshAll(); flash('Configuration ré-importée du boîtier') }
    catch (e) { flash('Import boîtier : ' + String(e)) }
    finally { boxBusy = false }
  }
  async function disconnectBox() {
    try { await api.disconnectBox(); await refreshAll(); flash('Boîtier déconnecté') }
    catch (e) { flash('Boîtier : ' + String(e)) }
  }
  async function menuUndo() { const m = activeMap(); if (m?.canUndo) onMapUpdate(await api.undo(m.id)) }
  async function menuRedo() { const m = activeMap(); if (m?.canRedo) onMapUpdate(await api.redo(m.id)) }
  function about() { flash('E-Manage Ultimate Reborn v1.2 — éditeur de tuning pour boîtier piggyback GReddy EMU') }

  function onGlobalKey(e: KeyboardEvent) {
    // Ctrl+S = Enregistrer, Ctrl+Shift+S = Enregistrer sous (block the WebView "save page" default)
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault()
      if (!status?.loaded) return
      if (e.shiftKey) saveAsFile()
      else saveFile()
    }
  }

  // frameless window controls (pywebview js_api) — no-op in a plain browser/dev
  const pyApi = () => (window as unknown as { pywebview?: { api?: Record<string, () => void> } }).pywebview?.api
  let isMax = $state(true)  // window opens maximized (see shell/main.py maximized=True)
  function winMin() { pyApi()?.minimize?.() }
  function winToggleMax() {
    const a = pyApi(); if (!a) return
    if (isMax) { a.restore?.(); isMax = false } else { a.maximize?.(); isMax = true }
  }
  function winClose() { pyApi()?.close?.() }

  let themeLoaded = false
  $effect(() => {
    document.documentElement.dataset.theme = theme
    if (themeLoaded) { void api.setPref('theme', theme) }  // persist to backend file (localStorage doesn't stick in WebView2)
  })

  onMount(() => {
    // load the persisted theme once (backend file), then start saving on changes
    api.status().then((s) => {
      const t = s.prefs?.theme
      if (t === 'light' || t === 'dark') theme = t
    }).catch(() => {}).finally(() => { themeLoaded = true })
    refreshAll().then(autoConnect)  // try the box right after the first load
    const iv = setInterval(pollPending, 1500)
    const ac = setInterval(() => { if (!status?.box?.connected) autoConnect() }, 5000)  // hot-plug retry
    return () => { clearInterval(iv); clearInterval(ac) }
  })

  async function refreshStatusTree() {
    try { status = await api.status(); tree = await api.maps() } catch { /* ignore */ }
  }
  async function refreshAll() {
    await refreshStatusTree()
    const anyTabs = [...leaves(root)].some((g) => g.tabs.length)
    // auto-open the first real calibration map only — never a software-only map (sw_lambda_target),
    // otherwise it pops open on startup even with no .EM2 loaded.
    if (!anyTabs && tree && status?.loaded) {
      const first = tree.groups.flatMap((g) => g.items).find((i) => i.loaded && (i.filledCount ?? 0) > 0 && !i.software_only)
      if (first) openMap(first.id)
    }
  }
  function selectMap(id: string) { openMap(id) }

  async function pollPending() {
    if (activeProposal) return
    try { const r = await api.pending(); if (r.pending.length) activeProposal = r.pending[0] } catch { /* ignore */ }
  }
  async function decideProposal(decision: 'accept' | 'reject') {
    const p = activeProposal
    if (!p) return
    activeProposal = null
    try {
      await api.decide(p.id, decision)
      await refreshStatusTree()
      if (p.kind === 'map') { try { mapCache = { ...mapCache, [p.target]: await api.map(p.target) } } catch { /* */ } openMap(p.target) }
      flash(decision === 'accept' ? `Proposition acceptée — ${p.target_name}` : 'Proposition refusée')
    } catch (e) { flash('Erreur décision : ' + String(e)) }
  }

  async function openSamples() {
    samplesOpen = true
    try { samples = (await api.samples()).samples } catch { samples = [] }
    try { recentList = (await api.recent()).recent } catch { recentList = [] }
  }
  async function openFilePath(path: string) {
    samplesOpen = false
    try {
      await api.open(path)
      root = newLeaf({ id: 1, tabs: [], active: null })
      activeGroupId = 1
      nextGid = 2
      tabsById = {}
      mapCache = {}
      await refreshAll()
    } catch (e) { flash('Erreur ouverture : ' + String(e)) }
  }
  function pickSample(s: Sample) { openFilePath(s.path) }
  async function browse() {
    const w = (window as unknown as { pywebview?: { api?: { pick_em2?: () => Promise<string> } } }).pywebview
    if (w?.api?.pick_em2) {
      try { const path = await w.api.pick_em2(); if (path) openFilePath(path) } catch (e) { flash('Explorateur : ' + String(e)) }
    } else {
      flash('Explorateur natif indisponible ici — choisis un récent ou un exemple.')
    }
  }
</script>

<svelte:window onclick={() => (openMenu = null)} onkeydown={onGlobalKey} />

{#snippet mapPane(m: DecodedMap, vkey: string)}
  <div class="map-head">
    <h2>{m.name}</h2>
    <span class="pill">{m.page_hex}</span>
    <span class="pill muted">ligne: {m.rowUnit} · valeur: {m.valueUnit}</span>
    {#if m.filledCount}<span class="pill muted">{m.filledCount} cellules · min {m.min} · max {m.max}</span>{/if}
    <span class="vtoggle">
      <button class:on={vmode(vkey) === '2d'} type="button" onclick={() => setVmode(vkey, '2d')}>2D</button>
      <button class:on={vmode(vkey) === '3d'} type="button" onclick={() => setVmode(vkey, '3d')}>3D</button>
    </span>
  </div>
  {#if m.filledCount}
    {#if vmode(vkey) === '3d'}<MapSurface3D map={m} {onMapUpdate} />{:else}<MapGrid map={m} {onMapUpdate} live={!!status?.box?.live} />{/if}
  {:else}
    <div class="empty"><p>Map vide</p><p class="muted">Cette map n'est pas utilisée dans ce fichier.</p></div>
  {/if}
{/snippet}

{#snippet groupView(g: Group)}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <section class="egroup" class:focused={activeGroupId === g.id} role="group" onmousedown={() => (activeGroupId = g.id)}>
    {#if g.tabs.length}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div class="tabbar" ondragover={(e) => e.preventDefault()} ondrop={() => { if (dragTab) moveTab(dragTab.tabId, g.id); dragTab = null; dropHint = null }}>
        {#each g.tabs as tid (tid)}
          <!-- svelte-ignore a11y_no_static_element_interactions -->
          <div class="tab" class:on={g.active === tid} draggable="true" onclick={() => setActive(g.id, tid)} ondragstart={() => (dragTab = { tabId: tid })} ondragend={() => { dragTab = null; dropHint = null }}>
            <span class="tab-title">{tabsById[tid]?.title}</span>
            <button class="tab-x" type="button" onclick={(e) => { e.stopPropagation(); closeTab(g.id, tid) }}>×</button>
          </div>
        {/each}
      </div>
    {/if}
    <div class="group-body">
      {#if g.active && tabsById[g.active]}
        {#if tabsById[g.active].kind === 'logger'}
          <LoggerView />
        {:else if tabsById[g.active].kind === 'sampling'}
          <SamplingView onOpenMap={openMap} onToast={flash} />
        {:else if mapCache[tabsById[g.active].mapId ?? '']}
          {@render mapPane(mapCache[tabsById[g.active].mapId ?? ''], g.id + ':' + g.active)}
        {:else}
          <div class="empty"><p class="muted">Chargement…</p></div>
        {/if}
      {:else}
        <div class="empty">
          <div class="empty-icon">▦</div>
          <p>Groupe vide</p>
          <p class="muted">Ouvre une map (à gauche) ou le Logger · glisse un onglet ici</p>
        </div>
      {/if}
      {#if dragTab}
        <div class="dropzones">
          {#each ['left', 'right', 'top', 'bottom', 'center'] as side}
            <!-- svelte-ignore a11y_no_static_element_interactions -->
            <div
              class="dz {side}"
              class:hot={dropHint?.gid === g.id && dropHint?.side === side}
              role="presentation"
              ondragover={(e) => { e.preventDefault(); dropHint = { gid: g.id, side } }}
              ondrop={() => dropSplit(g.id, side)}
            ></div>
          {/each}
        </div>
      {/if}
    </div>
  </section>
{/snippet}

{#snippet pane(node: LayoutNode)}
  {#if node.kind === 'leaf'}
    {@render groupView(node.group)}
  {:else}
    <div class="split {node.dir}">
      {#each node.children as child, c (child.nid)}
        {#if c > 0}
          <!-- svelte-ignore a11y_no_static_element_interactions -->
          <div class="rsz {node.dir}" role="separator" tabindex="-1" onmousedown={(e) => startResize(e, node, c - 1)}></div>
        {/if}
        <div class="split-cell" style="flex:0 0 {node.sizes[c]}%">{@render pane(child)}</div>
      {/each}
    </div>
  {/if}
{/snippet}

<header class="titlebar">
  <div class="brand pywebview-drag-region">
    <img class="brand-logo" src="/brand.png" alt="e-manage Reborn" draggable="false" />
  </div>
  <nav class="menus">
    {#each menus as m}
      <div class="menu">
        <button class="menu-item" class:open={openMenu === m} type="button" onclick={(e) => { e.stopPropagation(); openMenu = openMenu === m ? null : m }}>{m}</button>
        {#if openMenu === m}
          <div class="dropdown">
            {#each menuItems(m) as it}
              {#if it.sep}<div class="md-sep"></div>{:else}
                <button class="md-item" type="button" disabled={it.disabled} onclick={() => { it.run?.(); openMenu = null }}>{it.label}</button>
              {/if}
            {/each}
          </div>
        {/if}
      </div>
    {/each}
  </nav>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="drag-spacer pywebview-drag-region" ondblclick={winToggleMax}></div>
  <div class="win-controls">
    <button class="win-btn" type="button" aria-label="Réduire" title="Réduire" onclick={winMin}>
      <svg width="10" height="10" viewBox="0 0 10 10"><line x1="1" y1="5" x2="9" y2="5" stroke="currentColor" stroke-width="1"/></svg>
    </button>
    <button class="win-btn" type="button" aria-label={isMax ? 'Restaurer' : 'Agrandir'} title={isMax ? 'Restaurer' : 'Agrandir'} onclick={winToggleMax}>
      {#if isMax}
        <svg width="10" height="10" viewBox="0 0 10 10"><rect x="1" y="2.5" width="5.5" height="5.5" fill="none" stroke="currentColor" stroke-width="1"/><path d="M3 2.5 V1 H8.5 V6.5 H7" fill="none" stroke="currentColor" stroke-width="1"/></svg>
      {:else}
        <svg width="10" height="10" viewBox="0 0 10 10"><rect x="1" y="1" width="8" height="8" fill="none" stroke="currentColor" stroke-width="1"/></svg>
      {/if}
    </button>
    <button class="win-btn win-close" type="button" aria-label="Fermer" title="Fermer" onclick={winClose}>
      <svg width="10" height="10" viewBox="0 0 10 10"><line x1="1" y1="1" x2="9" y2="9" stroke="currentColor" stroke-width="1.2"/><line x1="9" y1="1" x2="1" y2="9" stroke="currentColor" stroke-width="1.2"/></svg>
    </button>
  </div>
</header>

<div class="toolbar">
  <div class="tool-group">
    <button type="button" onclick={openSamples}>Ouvrir .EM2</button>
    <button type="button" onclick={saveFile} disabled={!status?.dirty}>Enregistrer</button>
    <button type="button" onclick={saveAsFile} disabled={!status?.source}>Enregistrer sous…</button>
    {#if status?.box?.connected}
      <button type="button" onclick={importBox} disabled={boxBusy}>↻ Ré-importer</button>
    {:else}
      <button type="button" onclick={connectBox} disabled={boxBusy} title="Connecter le boîtier et importer sa configuration">🔌 Connecter le boîtier</button>
    {/if}
    <button type="button" onclick={exportBox} disabled={!status?.dirty}>Exporter</button>
  </div>
  <span class="sep"></span>
  <div class="tool-group">
    <button type="button" class:active={paramOpen} disabled={!status?.loaded} onclick={() => (paramOpen = true)}>⚙ Réglages moteur</button>
  </div>
  <span class="sep"></span>
  <div class="tool-group">
    <button type="button" onclick={openLogger}>Logger</button>
    <button type="button" onclick={openSampling} title="Échantillonnage A/F live → corrections I/J">📊 Échantillonnage A/F</button>
    <span class="hint-split">Astuce : glisse un onglet sur un bord pour scinder</span>
  </div>
</div>

<main class="workspace">
  <aside class="dock-left" style="width:{dockWidth}px">
    <div class="dock-head">Arbre des maps</div>
    <div class="tree">
      {#if tree && status?.loaded}
        {#each tree.groups as node}
          <div class="tree-group">{node.group}</div>
          {#each node.items as item}
            <button class="tree-item" class:active={selectedId === item.id} class:empty={!item.filledCount} type="button" onclick={() => selectMap(item.id)}>
              <span class="tree-name">{item.name}</span>
              {#if item.filledCount}<span class="badge">{item.filledCount}</span>{/if}
            </button>
          {/each}
        {/each}
      {:else if tree}
        <p class="muted pad">Aucun fichier chargé.<br><br>Ouvre un <strong>.EM2</strong> (bouton « Ouvrir .EM2 »), ou — boîtier branché — importe directement sa configuration.</p>
      {:else}
        <p class="muted pad">Chargement…</p>
      {/if}
    </div>
  </aside>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="dock-resizer" role="separator" aria-orientation="vertical" tabindex="-1" onmousedown={startDockResize}></div>
  <div class="editor-area">{@render pane(root)}</div>
</main>

<footer class="statusbar">
  <span class="conn" class:online={status?.box?.connected}>
    <span class="dot"></span>{status?.box?.connected ? `BOÎTIER${status.box.live ? ' · live' : ''}` : 'HORS LIGNE'}
  </span>
  {#if status?.source}<span class="status-info">📄 {status.source}</span>{/if}
  <span class="status-info">· {pressureUnit}</span>
  <span class="spacer"></span>
  <button class="ghost" type="button" onclick={() => (theme = theme === 'dark' ? 'light' : 'dark')}>
    {theme === 'dark' ? '☾ Sombre' : '☀ Clair'}
  </button>
  <span class="ver">v1.2 · L1–L9</span>
</footer>

{#if toast}<div class="toast">{toast}</div>{/if}

{#if activeProposal}
  <ApprovalDialog proposal={activeProposal} onDecide={decideProposal} />
{/if}

<ParameterDialog open={paramOpen} onClose={() => (paramOpen = false)} onChanged={refreshStatusTree} />

{#if samplesOpen}
  <div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) (samplesOpen = false) }}>
    <div class="picker" role="dialog" aria-modal="true" aria-label="Ouvrir un fichier .EM2" tabindex="-1">
      <header class="dlg-head"><span>Ouvrir un fichier .EM2</span><button class="x" type="button" onclick={() => (samplesOpen = false)}>✕</button></header>
      <div class="picker-body">
        <button class="browse" type="button" onclick={browse}>📁 Parcourir… (explorateur de fichiers)</button>
        {#if recentList.length}
          <div class="pick-sec">Derniers chargés</div>
          {#each recentList as r}
            <button class="sample" type="button" disabled={!r.exists} onclick={() => openFilePath(r.path)} title={r.path}>
              <span class="sample-name">{r.name}</span>
              <span class="muted">{r.exists ? shortPath(r.path) : 'introuvable'}</span>
            </button>
          {/each}
        {/if}
        {#if samples.length}
          <div class="pick-sec">Exemples</div>
          {#each samples as s}
            <button class="sample" type="button" disabled={!s.valid} onclick={() => pickSample(s)} title={s.path}>
              <span class="sample-name">{s.name}</span>
              <span class="muted">{s.valid ? fmtSize(s.size) : 'taille inattendue'}</span>
            </button>
          {/each}
        {/if}
        {#if !recentList.length && !samples.length}
          <p class="muted">Aucun récent ni exemple — utilise « Parcourir… ».</p>
        {/if}
      </div>
    </div>
  </div>
{/if}

<style>
  .titlebar { display: flex; align-items: center; gap: 24px; height: 44px; padding: 0 0 0 12px; background: var(--panel); border-bottom: 1px solid var(--border); flex: 0 0 auto; }
  .drag-spacer { flex: 1 1 auto; align-self: stretch; min-width: 24px; }
  .win-controls { display: flex; align-self: stretch; }
  .win-btn { display: grid; place-items: center; width: 46px; align-self: stretch; background: none; border: 0; color: var(--muted); cursor: pointer; }
  .win-btn:hover { background: var(--panel-3); color: var(--text-h); }
  .win-close:hover { background: #e81123; color: #fff; }
  .brand { display: flex; align-items: center; }
  .brand-logo { height: 30px; width: auto; object-fit: contain; -webkit-user-select: none; user-select: none; pointer-events: none; }
  .menus { display: flex; gap: 2px; }
  .menu-item { background: none; border: 0; padding: 6px 10px; border-radius: 6px; color: var(--muted); cursor: pointer; }
  .menu-item:hover { background: var(--panel-3); color: var(--text-h); }
  .menu { position: relative; }
  .menu-item.open { background: var(--panel-3); color: var(--text-h); }
  .dropdown { position: absolute; top: 100%; left: 0; margin-top: 3px; min-width: 230px; background: var(--panel); border: 1px solid var(--border-strong); border-radius: 8px; box-shadow: var(--shadow); padding: 4px; z-index: 80; }
  .md-item { display: block; width: 100%; text-align: left; background: none; border: 0; padding: 7px 12px; border-radius: 6px; color: var(--text); cursor: pointer; white-space: nowrap; font-size: 13px; }
  .md-item:hover:not(:disabled) { background: var(--accent-weak); color: var(--text-h); }
  .md-item:disabled { opacity: 0.4; cursor: default; }
  .md-sep { height: 1px; background: var(--border); margin: 4px 6px; }

  .toolbar { display: flex; align-items: center; gap: 10px; height: 40px; padding: 0 12px; background: var(--panel-2); border-bottom: 1px solid var(--border); flex: 0 0 auto; overflow-x: auto; }
  .tool-group { display: flex; gap: 4px; }
  .toolbar button { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); padding: 5px 12px; border-radius: 6px; cursor: pointer; white-space: nowrap; }
  .toolbar button:disabled { opacity: 0.45; cursor: default; }
  .toolbar button:not(:disabled):hover { border-color: var(--accent); }
  .toolbar button.accent { border-color: var(--accent); color: var(--text-h); background: var(--accent-weak); }
  .toolbar button.active { border-color: var(--accent); color: var(--text-h); background: var(--accent-weak); }
  .sep { width: 1px; height: 22px; background: var(--border); flex: 0 0 auto; }

  .workspace { flex: 1 1 auto; display: flex; min-height: 0; }
  .dock-resizer { flex: 0 0 5px; cursor: col-resize; background: transparent; }
  .dock-resizer:hover { background: var(--accent); }
  .dock-left { flex: 0 0 auto; background: var(--panel); border-right: 1px solid var(--border); display: flex; flex-direction: column; overflow: auto; }
  .dock-head { padding: 9px 12px; font-size: 12px; text-transform: uppercase; letter-spacing: 0.6px; color: var(--muted); border-bottom: 1px solid var(--border); }
  .tree { padding: 6px; overflow: auto; }
  .pad { padding: 10px; }
  .tree-group { padding: 8px 8px 4px; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; color: var(--muted); }
  .tree-item { display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%; text-align: left; background: none; border: 0; padding: 6px 10px 6px 18px; border-radius: 6px; color: var(--text); cursor: pointer; }
  .tree-item:hover { background: var(--panel-3); }
  .tree-item.active { background: var(--accent-weak); color: var(--text-h); box-shadow: inset 2px 0 0 var(--accent); }
  .tree-item.empty .tree-name { color: var(--muted); }
  .tree-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .badge { font-size: 10px; color: var(--muted); background: var(--panel-3); border-radius: 999px; padding: 1px 7px; flex: 0 0 auto; }

  .editor-area { flex: 1 1 auto; display: flex; min-width: 0; min-height: 0; }
  .split { flex: 1 1 0; display: flex; min-width: 0; min-height: 0; }
  .split.row { flex-direction: row; }
  .split.col { flex-direction: column; }
  .split-cell { display: flex; min-width: 0; min-height: 0; overflow: hidden; }
  .rsz { flex: 0 0 5px; background: var(--border); }
  .rsz.row { cursor: col-resize; }
  .rsz.col { cursor: row-resize; }
  .rsz:hover { background: var(--accent); }
  .egroup { flex: 1 1 0; display: flex; flex-direction: column; min-width: 0; min-height: 0; overflow: hidden; }
  .egroup.focused { box-shadow: inset 0 2px 0 var(--accent); }
  .tabbar { display: flex; align-items: stretch; gap: 2px; background: var(--panel-2); border-bottom: 1px solid var(--border); padding: 4px 4px 0; overflow-x: auto; flex: 0 0 auto; }
  .tab { display: flex; align-items: center; gap: 8px; padding: 6px 10px; border-radius: 7px 7px 0 0; color: var(--muted); cursor: pointer; background: transparent; border: 1px solid transparent; border-bottom: none; white-space: nowrap; }
  .tab:hover { background: var(--panel-3); }
  .tab.on { background: var(--bg); color: var(--text-h); border-color: var(--border); }
  .tab-title { font-size: 13px; }
  .tab-x { background: none; border: 0; color: var(--muted); cursor: pointer; font-size: 14px; line-height: 1; border-radius: 4px; padding: 0 3px; }
  .tab-x:hover { background: var(--panel-3); color: var(--text-h); }
  .tab-spacer { flex: 1 1 auto; }
  .tab-split { background: none; border: 0; color: var(--muted); cursor: pointer; padding: 0 8px; align-self: center; font-size: 14px; }
  .tab-split:hover { color: var(--accent); }
  .group-body { position: relative; flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0; padding: 14px; overflow: auto; }
  .dropzones { position: absolute; inset: 0; z-index: 40; }
  .dz { position: absolute; transition: background 0.08s; }
  .dz.left { left: 0; top: 0; bottom: 0; width: 25%; }
  .dz.right { right: 0; top: 0; bottom: 0; width: 25%; }
  .dz.top { top: 0; left: 25%; right: 25%; height: 30%; }
  .dz.bottom { bottom: 0; left: 25%; right: 25%; height: 30%; }
  .dz.center { left: 25%; right: 25%; top: 30%; bottom: 30%; }
  .dz.hot { background: var(--accent-weak); box-shadow: inset 0 0 0 2px var(--accent); }
  .hint-split { color: var(--muted); font-size: 11px; align-self: center; margin-left: 8px; }

  .map-head { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
  .map-head h2 { margin: 0; font-size: 18px; color: var(--text-h); font-weight: 600; }
  .pill { font-size: 12px; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); color: var(--text); }
  .pill.muted { color: var(--muted); }
  .auto { background: var(--accent-weak); border: 1px solid var(--accent); color: var(--text-h); padding: 3px 12px; border-radius: 999px; cursor: pointer; font-size: 12px; }
  .auto:hover { filter: brightness(1.1); }
  .vtoggle { display: inline-flex; border: 1px solid var(--border); border-radius: 7px; overflow: hidden; }
  .vtoggle button { background: var(--panel-3); border: 0; color: var(--muted); padding: 3px 11px; cursor: pointer; font-size: 12px; }
  .vtoggle button.on { background: var(--accent-weak); color: var(--text-h); }
  .empty { flex: 1 1 auto; display: grid; place-content: center; text-align: center; gap: 6px; }
  .empty-icon { font-size: 40px; color: var(--border-strong); }
  .muted { color: var(--muted); }

  .statusbar { display: flex; align-items: center; gap: 14px; height: 28px; padding: 0 12px; background: var(--panel); border-top: 1px solid var(--border); font-size: 12px; flex: 0 0 auto; }
  .conn { display: inline-flex; align-items: center; gap: 6px; color: var(--danger); font-weight: 600; letter-spacing: 0.4px; }
  .conn.online { color: var(--ok); }
  .conn .dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; }
  .status-info { color: var(--muted); }
  .spacer { flex: 1 1 auto; }
  .ghost { background: none; border: 1px solid var(--border); padding: 2px 10px; border-radius: 6px; color: var(--text); cursor: pointer; }
  .ghost:hover { border-color: var(--accent); }
  .ver { color: var(--muted); }

  .overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.55); display: grid; place-items: center; z-index: 50; }
  .picker { width: 560px; max-width: 92vw; max-height: 80vh; background: var(--panel); border: 1px solid var(--border-strong); border-radius: 12px; box-shadow: var(--shadow); display: flex; flex-direction: column; overflow: hidden; }
  .dlg-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; background: var(--panel-2); border-bottom: 1px solid var(--border); color: var(--text-h); font-weight: 600; }
  .x { background: none; border: 0; color: var(--muted); cursor: pointer; font-size: 16px; }
  .picker-body { padding: 8px; overflow: auto; display: flex; flex-direction: column; gap: 4px; }
  .sample { display: flex; align-items: center; justify-content: space-between; gap: 10px; background: var(--panel-2); border: 1px solid var(--border); border-radius: 7px; padding: 8px 12px; color: var(--text); cursor: pointer; text-align: left; }
  .sample:hover:not(:disabled) { border-color: var(--accent); }
  .sample:disabled { opacity: 0.5; cursor: default; }
  .sample-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .browse { width: 100%; background: var(--accent-weak); border: 1px solid var(--accent); color: var(--text-h); border-radius: 7px; padding: 9px 12px; cursor: pointer; font-weight: 600; margin-bottom: 4px; }
  .browse:hover { filter: brightness(1.1); }
  .pick-sec { padding: 8px 4px 2px; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; color: var(--muted); }

  .toast { position: fixed; bottom: 40px; left: 50%; transform: translateX(-50%); background: var(--panel-3); border: 1px solid var(--accent); color: var(--text-h); padding: 8px 16px; border-radius: 8px; box-shadow: var(--shadow); z-index: 60; font-size: 13px; max-width: 70vw; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
