<script lang="ts">
  import { api, type Settings, type SettingsField } from './api'

  // "Parameter Setting" dialog — editable engine config, written back to the .EM2 on save.
  let { open = false, onClose, onChanged }: { open?: boolean; onClose: () => void; onChanged?: () => void } = $props()

  // `name` is a STABLE KEY (matches the backend decode_settings tab keys); `label` is FR display.
  type Tab = { name: string; label: string; note: string; hints: string[] }
  const tabs: Tab[] = [
    { name: 'Vehicle', label: 'Véhicule', note: 'Moteur & acquisition régime/vitesse', hints: ['Code moteur', 'Cylindrée', 'Nb de cylindres', 'Spéc. débitmètre', 'Type capteur PMH'] },
    { name: 'Throttle', label: 'Papillon', note: 'Calibration papillon (TPS)', hints: ['NORMAL/INVERSÉ', 'ACTUEL/MIN/MAX'] },
    { name: 'CH Setting', label: 'Réglage CH', note: 'Capteurs & entrées/sorties', hints: ['Temp. eau/admission', 'Cliquetis', 'Entrées/sorties analog.'] },
    { name: 'Front Panel', label: 'Façade', note: 'Options façade & calibration A/F', hints: ['OPTION1 (A/F OTHER)', "Régime d'alerte", 'DIP SWITCH'] },
    { name: 'A/F Target', label: 'Cible A/F', note: 'Boucle fermée A/F (Ultimate)', hints: ['Map affectée', 'Rétroaction'] },
    { name: 'I/J', label: 'Injecteurs', note: 'Injection — canaux & injecteurs', hints: ['Taille inj. avant/après', 'Temps de latence'] },
    { name: 'IGN', label: 'Allumage', note: 'Allumage — canaux & coupure', hints: ['Coupure allumage', 'Passage supérieur'] },
    { name: 'Trace', label: 'Affichage', note: 'Affichage logiciel (curseur & couleurs)', hints: ['Curseur 1/4 cellule', 'Couleurs'] },
    { name: 'Map Select', label: 'Sélection map', note: 'Maps actives / verrous (Map Select natif)', hints: ['Cases maps actives', 'Mot de passe'] },
    { name: 'Main Logger', label: 'Logger principal', note: 'Config du logger embarqué', hints: ['Cycle', 'Canaux loggés'] },
    { name: 'A/T Shift', label: 'Passages A/T', note: 'Passage de rapports (boîte auto)', hints: ['Montée/rétrogradage'] },
  ]
  // Tabs whose state is NOT persisted in the .EM2 (app/registry) — show an explicit note.
  const NOT_IN_FILE = new Set(['Trace', 'Map Select'])

  let active = $state(tabs[0].name)
  let current = $derived(tabs.find((t) => t.name === active) ?? tabs[0])
  let settings = $state<Settings | null>(null)
  let err = $state<string | null>(null)
  let lastOpen = false

  $effect(() => {
    if (open && !lastOpen) {
      settings = null
      err = null
      api.settings().then((s) => (settings = s)).catch((e) => (err = String(e)))
    }
    lastOpen = open
  })

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape') onClose()
  }
  let fields = $derived(settings?.tabs?.[current.name] ?? [])
  let saving = $state(false)

  async function edit(f: SettingsField, value: number | string) {
    saving = true
    try {
      settings = await api.setSetting(f.tab, f.label, value)
      onChanged?.()
    } catch (e) {
      err = String(e)
    } finally {
      saving = false
    }
  }
  async function revertAndClose() {
    try { settings = await api.revertSettings(); onChanged?.() } catch { /* ignore */ }
    onClose()
  }
</script>

<svelte:window onkeydown={onKey} />

{#if open}
  <div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) onClose() }}>
    <div class="dialog" role="dialog" aria-modal="true" aria-label="Parameter Setting" tabindex="-1">
      <header class="dlg-head">
        <span>Réglages moteur — <em>configuration</em></span>
        <button class="x" type="button" onclick={onClose} aria-label="Fermer">✕</button>
      </header>

      <div class="dlg-body">
        <nav class="tabs">
          {#each tabs as t}
            <button class="tab" class:active={active === t.name} type="button" onclick={() => (active = t.name)}>
              {t.label}
            </button>
          {/each}
        </nav>

        <div class="content">
          <h3>{current.label} <small>· {current.note}</small></h3>

          {#if err}
            <p class="err">Erreur: {err}</p>
          {:else if fields.length > 0}
            <dl class="kv">
              {#each fields as f}
                <div class="kv-row">
                  <dt>{f.label}</dt>
                  <dd>
                    {#if f.options}
                      <select class="f-sel" value={f.kind === 'enum' ? String(f.raw) : f.text}
                              onchange={(e) => edit(f, f.kind === 'enum' ? Number(e.currentTarget.value) : e.currentTarget.value)}>
                        {#each f.options as o}<option value={String(o.value)}>{o.label}</option>{/each}
                      </select>
                    {:else if f.kind === 'string'}
                      <input class="f-txt" type="text" maxlength={f.maxlen ?? 16} value={f.text ?? ''}
                             onchange={(e) => edit(f, e.currentTarget.value)} />
                    {:else}
                      <input class="f-num" type="number" step={f.decimals ? 1 / Math.pow(10, f.decimals) : 1}
                             value={f.num ?? 0} onchange={(e) => edit(f, Number(e.currentTarget.value))} />
                    {/if}
                    <span class="unit">{f.unit}</span>
                  </dd>
                </div>
              {/each}
            </dl>
            {#if current.name === 'Main Logger' && settings?.main_logger_channels?.length}
              <h4>Canaux loggés</h4>
              <ol class="chan">
                {#each settings.main_logger_channels as c}
                  <li>{c.label} <span class="muted">#{c.channel_id}</span></li>
                {/each}
              </ol>
            {/if}
          {:else}
            <ul class="hints">
              {#each current.hints as h}<li>{h}</li>{/each}
            </ul>
            {#if NOT_IN_FILE.has(current.name)}
              <p class="muted">Non stocké dans le .EM2 (état app/registre) — édité plus tard.</p>
            {:else}
              <p class="muted">{settings ? 'Champs non encore décodés pour cet onglet.' : 'Chargement…'}</p>
            {/if}
          {/if}
        </div>
      </div>

      <footer class="dlg-foot">
        {#if settings?.dirty}<span class="foot-hint">● Modifié — enregistre le fichier (Fichier ▸ Enregistrer)</span>{/if}
        <span class="foot-sp"></span>
        <button type="button" onclick={revertAndClose} title="Annuler les modifications de réglages">Annuler</button>
        <button class="primary" type="button" onclick={onClose}>OK</button>
      </footer>
    </div>
  </div>
{/if}

<style>
  .overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.55); display: grid; place-items: center; z-index: 50; }
  .dialog { width: 780px; max-width: 94vw; max-height: 88vh; background: var(--panel); border: 1px solid var(--border-strong); border-radius: 12px; box-shadow: var(--shadow); display: flex; flex-direction: column; overflow: hidden; }
  .dlg-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; background: var(--panel-2); border-bottom: 1px solid var(--border); color: var(--text-h); font-weight: 600; }
  .dlg-head em { color: var(--muted); font-style: normal; font-weight: 400; }
  .x { background: none; border: 0; color: var(--muted); cursor: pointer; font-size: 16px; }
  .x:hover { color: var(--text-h); }
  .dlg-body { display: flex; min-height: 340px; }
  .tabs { width: 150px; flex: 0 0 auto; border-right: 1px solid var(--border); padding: 8px; overflow: auto; }
  .tab { display: block; width: 100%; text-align: left; background: none; border: 0; padding: 8px 10px; border-radius: 7px; color: var(--text); cursor: pointer; }
  .tab:hover { background: var(--panel-3); }
  .tab.active { background: var(--accent-weak); color: var(--text-h); box-shadow: inset 2px 0 0 var(--accent); }
  .content { flex: 1 1 auto; padding: 16px 20px; overflow: auto; }
  .content h3 { margin: 0 0 14px; color: var(--text-h); font-size: 16px; font-weight: 600; }
  .content h3 small { color: var(--muted); font-weight: 400; font-size: 13px; }
  .content h4 { margin: 18px 0 8px; color: var(--text-h); font-size: 13px; }
  .kv { margin: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; }
  .kv-row { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; background: var(--panel-2); border: 1px solid var(--border); border-radius: 7px; padding: 7px 12px; }
  .kv dt { color: var(--muted); font-size: 13px; }
  .kv dd { margin: 0; color: var(--text-h); font-weight: 600; font-variant-numeric: tabular-nums; }
  .unit { color: var(--muted); font-weight: 400; font-size: 12px; margin-left: 3px; }
  .f-num, .f-txt, .f-sel { background: var(--bg); border: 1px solid var(--border); color: var(--text-h); border-radius: 6px; padding: 4px 7px; font-size: 13px; font-weight: 600; text-align: right; max-width: 130px; }
  .f-sel { text-align: left; max-width: 150px; cursor: pointer; }
  .f-txt { text-align: left; }
  .f-num:focus, .f-txt:focus, .f-sel:focus { border-color: var(--accent); outline: none; }
  .foot-hint { color: var(--accent); font-size: 12px; }
  .foot-sp { flex: 1 1 auto; }
  .chan { margin: 0; padding-left: 20px; color: var(--text); }
  .chan .muted { color: var(--muted); font-size: 12px; }
  .hints { margin: 0; padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 8px; }
  .hints li { background: var(--panel-2); border: 1px solid var(--border); border-radius: 7px; padding: 6px 12px; color: var(--text); font-size: 13px; }
  .muted { color: var(--muted); font-size: 12px; margin-top: 14px; }
  .err { color: var(--danger); }
  .dlg-foot { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 16px; border-top: 1px solid var(--border); background: var(--panel-2); }
  .dlg-foot button { background: var(--panel-3); border: 1px solid var(--border); color: var(--text); padding: 6px 16px; border-radius: 7px; cursor: pointer; }
  .dlg-foot button:disabled { opacity: 0.45; cursor: default; }
  .dlg-foot .primary { background: var(--accent); border-color: var(--accent); color: #fff; }
</style>
