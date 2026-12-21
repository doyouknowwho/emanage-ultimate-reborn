// Typed client for the Reborn backend (served same-origin in prod, via Vite proxy in dev).

export interface BoxStatus {
  connected: boolean
  live: boolean
  info: { model?: string | null; version?: number | null; import_error?: string }
}

export interface Status {
  loaded: boolean
  source: string | null
  connection: string
  file_size: number | null
  map_count: number
  box?: BoxStatus
  capture?: { capturing: boolean; label: string | null; count: number }
  demo?: boolean
  prefs?: { theme?: 'dark' | 'light'; [k: string]: unknown }
}

export interface MapTreeItem {
  id: string
  name: string
  group: string
  page_hex: string
  rowUnit: string
  valueUnit: string
  loaded: boolean
  filledCount: number | null
  software_only?: boolean
}

export interface MapTree {
  groups: { group: string; items: MapTreeItem[] }[]
}

export interface DecodedMap {
  id: string
  name: string
  group: string
  base: number
  page_hex: string
  rowUnit: string
  valueUnit: string
  valueScale: number
  colAxis: number[]
  rowAxis: number[]
  cells: (number | null)[][]
  min: number | null
  max: number | null
  filledCount: number
  measured?: boolean
  rows: number
  cols: number
  dirty?: boolean
  canUndo?: boolean
  canRedo?: boolean
  baseline?: (number | null)[][]
  note?: string
  box_write?: { ok: boolean; rows: number; frames_sent: number; error?: string }
}

export interface CellChange {
  row: number
  col: number
  value: number | null
}

export interface SettingsField {
  tab: string
  label: string
  offset: number
  value: string
  unit: string
  kind?: 'i16' | 'u8' | 'string' | 'enum'
  num?: number          // numeric value (i16/u8) for the input
  text?: string         // raw text (string fields)
  raw?: number          // index (enum)
  decimals?: number | null
  scale?: number
  maxlen?: number
  options?: { value: number | string; label: string }[]  // enum / list-string choices
}

export interface LoggerChannel {
  slot: number
  channel_id: number
  label: string
}

export interface Settings {
  tabs: Record<string, SettingsField[]>
  main_logger_channels: LoggerChannel[]
  loaded: boolean
  dirty?: boolean
}

export interface Sample {
  path: string
  name: string
  size: number
  valid: boolean
}

async function j<T>(url: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(url, opts)
  if (!res.ok) {
    let msg = `${res.status}`
    try {
      const body = await res.json()
      if (body?.error) msg = body.error
    } catch {
      /* ignore */
    }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}

export const api = {
  status: () => j<Status>('/api/status'),
  maps: () => j<MapTree>('/api/maps'),
  map: (id: string) => j<DecodedMap>(`/api/map?id=${encodeURIComponent(id)}`),
  settings: () => j<Settings>('/api/settings'),
  setSetting: (tab: string, label: string, value: number | string) =>
    post<Settings>('/api/setting', { tab, label, value }),
  setPref: (key: string, value: unknown) => post<{ ok: boolean }>('/api/pref', { key, value }),
  revertSettings: () => post<Settings>('/api/settings/revert', {}),
  samples: () => j<{ samples: Sample[] }>('/api/samples'),
  recent: () => j<{ recent: { path: string; name: string; exists: boolean }[] }>('/api/recent'),
  open: (path: string) =>
    j<Status>('/api/open', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path }),
    }),
  editMap: (id: string, changes: CellChange[]) => post<DecodedMap>('/api/map/edit', { id, changes }),
  undo: (id: string) => post<DecodedMap>('/api/map/undo', { id }),
  redo: (id: string) => post<DecodedMap>('/api/map/redo', { id }),
  revert: (id: string) => post<DecodedMap>('/api/map/revert', { id }),
  setNote: (id: string, text: string) => post<DecodedMap>('/api/map/note', { id, text }),
  save: (path?: string) => post<{ saved: string; size: number }>('/api/save', { path }),
  exportBox: () => post<{ status: string; reason?: string; sample_frame_hex?: string }>('/api/export-box', {}),
  connectBox: () => post<Status & { box?: BoxStatus }>('/api/box/connect', {}),
  disconnectBox: () => post<Status & { box?: BoxStatus }>('/api/box/disconnect', {}),
  importBox: () => post<Status & { box?: BoxStatus }>('/api/box/import', {}),
  telemetryCatalog: () => j<{ channels: TeleChannel[] }>('/api/telemetry/catalog'),
  telemetryWindow: (seconds: number) => j<TeleWindow>(`/api/telemetry/window?seconds=${seconds}`),
  captureStart: (label: string) => post<{ capturing: boolean }>('/api/capture/start', { label }),
  captureStop: () => post<TeleWindow>('/api/capture/stop', {}),
  captureSave: (label?: string, path?: string) =>
    post<{ saved: string; name: string; sample_count: number }>('/api/capture/save', { label, path }),
  logs: () => j<{ logs: LogEntry[] }>('/api/logs'),
  openLog: (path: string) => j<TeleWindow>(`/api/log?path=${encodeURIComponent(path)}`),
  replayLoad: (path: string) => post<TeleWindow>('/api/telemetry/replay/load', { path }),
  replayPlay: () => post<ReplayState>('/api/telemetry/replay/play', {}),
  replayPause: () => post<ReplayState>('/api/telemetry/replay/pause', {}),
  replaySeek: (idx: number) => post<ReplayState>('/api/telemetry/replay/seek', { idx }),
  replayClear: () => post<ReplayState>('/api/telemetry/replay/clear', {}),
  replayState: () => j<ReplayState>('/api/telemetry/replay/state'),
  setDemo: (on: boolean) => post<{ demo: boolean }>('/api/telemetry/demo', { on }),
  autoCorrect: (map_id: string, target?: number, gain?: number) =>
    post<{ status: string; reason?: string; proposal_id?: string; change_count?: number }>(
      '/api/auto-correct', { map_id, target, gain }),
  pending: () => j<{ pending: Proposal[] }>('/api/pending'),
  decide: (id: string, decision: 'accept' | 'reject', changes?: CellChange[]) =>
    post<{ status: string; applied: unknown[] }>('/api/decide', { id, decision, changes }),
  samplingState: () => j<SamplingState>('/api/sampling/state'),
  samplingStart: (label?: string) => post<SamplingState>('/api/sampling/start', { label }),
  samplingStop: () => post<SamplingState>('/api/sampling/stop', {}),
  samplingClear: () => post<SamplingState>('/api/sampling/clear', {}),
  samplingConfig: (cfg: Partial<SamplingGate>) => post<SamplingState>('/api/sampling/config', cfg),
  samplingError: (target = 'sw_lambda_target') =>
    j<ErrorGrid>(`/api/sampling/error?target=${encodeURIComponent(target)}`),
  samplingFromLog: (path: string, label?: string) =>
    post<SamplingState>('/api/sampling/from-log', { path, label }),
  samplingSnapshot: (label?: string) =>
    post<{ id: string; label: string; coverage_pct: number; cells_hit: number }>(
      '/api/sampling/snapshot', { label }),
  samplingSnapshots: () => j<{ snapshots: { id: string; label: string }[] }>('/api/sampling/snapshots'),
  samplingCompare: (a: string, b: string) =>
    j<CompareGrid>(`/api/sampling/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  samplingBaseline: (set: boolean) => post<{ baseline_set: boolean }>('/api/sampling/baseline', { set }),
  samplingCorrect: (opts: { map_id?: string; target_id?: string; gain?: number; min_count?: number; max_step?: number }) =>
    post<{ status: string; reason?: string; proposal_id?: string; change_count?: number }>(
      '/api/sampling/correct', opts),
  fillTarget: (map_id = 'sw_lambda_target') => post<DecodedMap>('/api/target/fill', { map_id }),
}

export interface ErrorGrid {
  colAxis: number[]
  rowAxis: number[]
  valueUnit: string
  cells: (number | null)[][]
  count: number[][]
  target: string
}

export interface CompareGrid {
  a: { id: string; label: string }
  b: { id: string; label: string }
  colAxis: number[]
  rowAxis: number[]
  diff: (number | null)[][]
  changed: number
}

export interface SamplingGate {
  exclude_states: string[]
  lambda_min: number
  lambda_max: number
  max_rpm_per_s: number
  sensor_delay_ms: number
  min_count_display: number
}

export interface SamplingTotals {
  seen: number
  accepted: number
  dropped_state: number
  dropped_lambda: number
  dropped_transient: number
  dropped_nodata: number
}

export interface SamplingState {
  active: boolean
  label: string | null
  axis_source: string | null
  colAxis: number[]
  rowAxis: number[]
  rowUnit: string
  valueUnit: string
  rows: number
  cols: number
  gate: SamplingGate
  totals: SamplingTotals
  channels: { lambda: number; rpm: number; load: number }
  cells: (number | null)[][]
  std: (number | null)[][]
  min: (number | null)[][]
  max: (number | null)[][]
  count: number[][]
  last_ts: (number | null)[][]
  cells_hit: number
  cells_total: number
  coverage_pct: number
  snapshots: { id: string; label: string }[]
  drift: { threshold: number; count: number; cells: { row: number; col: number; now: number; baseline: number; delta: number }[] } | null
}

export interface DiffEntry {
  row?: number
  col?: number
  label?: string
  before: number | string | null
  after: number | string | null
}

export interface Proposal {
  id: string
  kind: 'map' | 'settings'
  target: string
  target_name: string
  rationale: string
  diff: DiffEntry[]
  status: string
  change_count: number
}

export interface TeleChannel {
  channel_id: number
  label: string
  unit: string
  scale_status: string
  validity: string
}

export interface TeleWindow {
  label: string
  sample_rate_hz: number
  sample_count: number
  timestamps_ms: number[]
  engine_state: string[]
  channels: (TeleChannel & { values: number[]; raw: number[]; scale: number })[]
}

export interface ReplayState {
  active: boolean
  playing: boolean
  idx: number
  count: number
  rate_hz: number
}

export interface LogEntry {
  path: string
  name: string
  size: number
  kind: 'reborn' | 'box'
}

// live SSE sample shape: { t, state, v: {channel_id: value}, raw: {...} }
export interface LiveSample {
  t: number
  state: string
  v: Record<number, number>
  raw: Record<number, number>
}

function post<T>(url: string, body: unknown): Promise<T> {
  return j<T>(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}
