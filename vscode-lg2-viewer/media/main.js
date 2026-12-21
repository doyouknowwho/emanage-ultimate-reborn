// @ts-check
(function () {
  const vscode = acquireVsCodeApi();
  const app = document.getElementById('app');

  // Palette de couleurs distinctes pour les courbes.
  const COLORS = [
    '#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4', '#46f0f0',
    '#f032e6', '#bcf60c', '#fabebe', '#008080', '#9a6324', '#800000',
    '#808000', '#000075', '#e6beff', '#aaffc3',
  ];

  // Canaux mis en avant par défaut (mêmes IDs que le dashboard Python).
  const CORE_IDS = [1101, 1104, 1107, 1109, 1110, 1111, 1116, 1123, 1130, 1177, 1141];

  /** @type {any} */
  let state = null;
  /** @type {Set<number>} */
  let selected = new Set();
  let hoverSample = -1;
  // Fenêtre de visualisation en unités d'échantillon (zoom/pan sur l'axe X).
  /** @type {{start:number,end:number}} */
  let view = { start: 0, end: 0 };
  const MIN_SPAN = 3; // ne pas zoomer en deçà de ~3 échantillons

  vscode.postMessage({ type: 'ready' });
  window.addEventListener('message', (e) => {
    const msg = e.data;
    if (msg.type === 'data') {
      render(msg.payload);
    }
  });

  function render(payload) {
    if (!payload.ok) {
      app.innerHTML = `<div class="error"><h2>Impossible de lire le fichier</h2><pre></pre></div>`;
      app.querySelector('pre').textContent = payload.error;
      return;
    }
    state = payload;
    // recordIndex (slot) -> canal. `selected` contient des slots, pas des positions
    // de tableau : la liste ne contient que les canaux loggés (mapping header-driven).
    state.byIdx = new Map(state.channels.map((c) => [c.recordIndex, c]));
    view = { start: 0, end: Math.max(0, state.header.sampleCount - 1) };

    // Sélection initiale : d'abord les traces affichées par le logiciel d'origine
    // (visible_order de l'en-tête), puis repli sur des canaux core, puis les plus variables.
    const byId = new Map(state.channels.map((c) => [c.channelId, c]));
    const present = new Set(state.channels.map((c) => c.recordIndex));
    selected = new Set();
    for (const recordIndex of state.header.visibleOrder || []) {
      const c = state.channels.find((ch) => ch.recordIndex === recordIndex);
      if (c && c.graphable && present.has(recordIndex)) selected.add(recordIndex);
    }
    if (selected.size === 0) {
      for (const id of CORE_IDS) {
        const c = byId.get(id);
        if (c && c.graphable) selected.add(c.recordIndex);
      }
    }
    if (selected.size === 0) {
      // Repli : les canaux les plus variables.
      state.channels
        .filter((c) => c.graphable)
        .sort((a, b) => b.uniqueCount - a.uniqueCount)
        .slice(0, 6)
        .forEach((c) => selected.add(c.recordIndex));
    }

    app.innerHTML = '';
    app.appendChild(buildHeader(state.header, state.fileName));
    const main = el('div', 'layout');
    main.appendChild(buildSidebar());
    main.appendChild(buildChartPane());
    app.appendChild(main);
    drawChart();
  }

  function buildHeader(h, fileName) {
    const wrap = el('header', 'topbar');
    const title = el('div', 'title');
    title.innerHTML = `<h1></h1><span class="sub">LG2 v${h.version}</span>`;
    title.querySelector('h1').textContent = fileName || 'log.lg2';
    wrap.appendChild(title);

    const date = `${pad(h.day)}/${pad(h.month)}/${h.year} ${pad(h.hour)}:${pad(h.minute)}:${pad(h.second)}`;
    const facts = [
      ['Samples', String(h.sampleCount)],
      ['Cadence', `${h.cycleMs} ms (${h.sampleRateHz.toFixed(1)} Hz)`],
      ['Durée', `${h.durationSeconds.toFixed(2)} s`],
      ['Date', date],
      ['Canaux loggés', `${h.loggedChannelCount ?? '?'}`],
    ];
    const factWrap = el('div', 'facts');
    for (const [k, v] of facts) {
      const f = el('div', 'fact');
      const kk = el('span', 'k');
      kk.textContent = k;
      const vv = el('span', 'v');
      vv.textContent = v;
      f.appendChild(kk);
      f.appendChild(vv);
      factWrap.appendChild(f);
    }
    wrap.appendChild(factWrap);

    const exportBtn = el('button', 'export');
    exportBtn.textContent = 'Exporter CSV (canaux affichés)';
    exportBtn.onclick = exportCsv;
    wrap.appendChild(exportBtn);
    return wrap;
  }

  function buildSidebar() {
    const side = el('aside', 'sidebar');
    const search = el('input', 'search');
    search.setAttribute('type', 'text');
    search.setAttribute('placeholder', 'Filtrer les canaux…');
    side.appendChild(search);

    const list = el('div', 'channel-list');
    side.appendChild(list);

    const sorted = [...state.channels].sort((a, b) => {
      if (a.graphable !== b.graphable) return a.graphable ? -1 : 1;
      return a.recordIndex - b.recordIndex;
    });

    function renderList(filter) {
      list.innerHTML = '';
      const f = filter.trim().toLowerCase();
      for (const c of sorted) {
        if (f && !(`${c.label} ${c.channelId} ${c.unit}`.toLowerCase().includes(f))) continue;
        const row = el('label', 'ch-row' + (c.graphable ? '' : ' flat'));
        const cb = el('input');
        cb.setAttribute('type', 'checkbox');
        cb.checked = selected.has(c.recordIndex);
        cb.disabled = !c.graphable && !selected.has(c.recordIndex);
        cb.onchange = () => {
          if (cb.checked) selected.add(c.recordIndex);
          else selected.delete(c.recordIndex);
          drawChart();
          updateSwatches();
        };
        const swatch = el('span', 'swatch');
        swatch.dataset.idx = String(c.recordIndex);
        const txt = el('span', 'ch-text');
        const stat =
          c.min === null
            ? 'aucune donnée'
            : `${fmt(c.min)} … ${fmt(c.max)} ${c.unit}`;
        txt.innerHTML = `<span class="ch-label"></span><span class="ch-meta">id ${c.channelId} · ${stat}</span>`;
        txt.querySelector('.ch-label').textContent = c.label;
        row.appendChild(cb);
        row.appendChild(swatch);
        row.appendChild(txt);
        list.appendChild(row);
      }
      updateSwatches();
    }
    search.oninput = () => renderList(search.value);
    renderList('');
    return side;
  }

  function updateSwatches() {
    const order = [...selected];
    document.querySelectorAll('.swatch').forEach((sw) => {
      const idx = Number(sw.dataset.idx);
      const pos = order.indexOf(idx);
      if (pos >= 0) {
        sw.style.background = COLORS[pos % COLORS.length];
        sw.style.visibility = 'visible';
      } else {
        sw.style.visibility = 'hidden';
      }
    });
  }

  function buildChartPane() {
    const pane = el('div', 'chart-pane');
    const canvas = el('canvas', 'chart');
    canvas.id = 'chart';
    pane.appendChild(canvas);
    const legend = el('div', 'legend');
    legend.id = 'legend';
    pane.appendChild(legend);
    canvas.addEventListener('mousemove', onHover);
    canvas.addEventListener('mouseleave', () => {
      hoverSample = -1;
      drawChart();
    });
    canvas.addEventListener('wheel', onWheel, { passive: false });
    canvas.addEventListener('dblclick', () => {
      view = { start: 0, end: Math.max(0, state.header.sampleCount - 1) };
      drawChart();
    });
    const hint = el('div', 'chart-hint');
    hint.textContent = 'Molette : zoom · Ctrl+molette : défilement horizontal · double-clic : réinitialiser';
    pane.appendChild(hint);
    return pane;
  }

  // --- Tracé du graphique (canvas, séries normalisées chacune sur son min/max) ---

  const PAD = { left: 54, right: 16, top: 14, bottom: 30 };
  /** @type {{x0:number,x1:number,y0:number,y1:number}} */
  let plot = { x0: 0, x1: 0, y0: 0, y1: 0 };

  // Conversion échantillon -> pixel X selon la fenêtre de visualisation.
  function sampleToX(s) {
    const span = view.end - view.start || 1;
    return plot.x0 + ((s - view.start) / span) * (plot.x1 - plot.x0);
  }
  // Conversion pixel X -> échantillon (continu, non arrondi).
  function xToSample(x) {
    const span = view.end - view.start;
    const frac = (x - plot.x0) / ((plot.x1 - plot.x0) || 1);
    return view.start + frac * span;
  }

  function selectedChannels() {
    const order = [...selected];
    return order
      .map((idx) => state.byIdx.get(idx))
      .filter(Boolean)
      .map((ch, i) => ({ ch, color: COLORS[i % COLORS.length] }));
  }

  function drawChart() {
    const canvas = /** @type {HTMLCanvasElement} */ (document.getElementById('chart'));
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(300, rect.width) * dpr;
    canvas.height = Math.max(220, rect.height) * dpr;
    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);
    const W = rect.width;
    const H = rect.height;
    ctx.clearRect(0, 0, W, H);

    plot = { x0: PAD.left, x1: W - PAD.right, y0: PAD.top, y1: H - PAD.bottom };
    const n = state.header.sampleCount;
    const items = selectedChannels();

    // Grille + axes Y normalisés (0–100 %).
    const css = getComputedStyle(document.body);
    const fg = css.getPropertyValue('--vscode-foreground') || '#ccc';
    const gridCol = withAlpha(fg, 0.12);
    ctx.strokeStyle = gridCol;
    ctx.fillStyle = withAlpha(fg, 0.6);
    ctx.lineWidth = 1;
    ctx.font = '11px var(--vscode-font-family, sans-serif)';
    for (let r = 0; r <= 4; r++) {
      const y = plot.y0 + (r / 4) * (plot.y1 - plot.y0);
      ctx.beginPath();
      ctx.moveTo(plot.x0, y);
      ctx.lineTo(plot.x1, y);
      ctx.stroke();
      ctx.fillText(`${100 - r * 25}%`, 6, y + 4);
    }
    // Axe X temporel (sur la fenêtre visible).
    const cycleS = state.header.cycleMs / 1000;
    for (let r = 0; r <= 5; r++) {
      const x = plot.x0 + (r / 5) * (plot.x1 - plot.x0);
      const sampleAt = view.start + (r / 5) * (view.end - view.start);
      const t = sampleAt * cycleS;
      ctx.fillText(`${t.toFixed(2)}s`, x - 12, plot.y1 + 18);
    }

    if (items.length === 0) {
      ctx.fillStyle = withAlpha(fg, 0.5);
      ctx.fillText('Sélectionnez un ou plusieurs canaux à gauche.', plot.x0 + 20, (plot.y0 + plot.y1) / 2);
      renderLegend([]);
      return;
    }

    // Borne la boucle à la plage visible (+1 de marge pour les segments de bord).
    const i0 = Math.max(0, Math.floor(view.start) - 1);
    const i1 = Math.min(n - 1, Math.ceil(view.end) + 1);
    for (const { ch, color } of items) {
      const lo = ch.min;
      const hi = ch.max;
      const span = hi - lo || 1;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      let started = false;
      for (let s = i0; s <= i1; s++) {
        const v = ch.series[s];
        if (v === null) {
          started = false;
          continue;
        }
        const x = sampleToX(s);
        const norm = (v - lo) / span;
        const y = plot.y1 - norm * (plot.y1 - plot.y0);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
    }

    // Crosshair + valeurs.
    if (hoverSample >= 0 && hoverSample < n) {
      const x = sampleToX(hoverSample);
      ctx.strokeStyle = withAlpha(fg, 0.4);
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(x, plot.y0);
      ctx.lineTo(x, plot.y1);
      ctx.stroke();
      ctx.setLineDash([]);
      for (const { ch, color } of items) {
        const v = ch.series[hoverSample];
        if (v === null) continue;
        const lo = ch.min;
        const span = (ch.max - lo) || 1;
        const y = plot.y1 - ((v - lo) / span) * (plot.y1 - plot.y0);
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, 3, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    renderLegend(items);
  }

  function renderLegend(items) {
    const legend = document.getElementById('legend');
    if (!legend) return;
    legend.innerHTML = '';
    const t =
      hoverSample >= 0 ? ` @ ${(hoverSample * state.header.cycleMs / 1000).toFixed(3)}s` : '';
    for (const { ch, color } of items) {
      const row = el('div', 'legend-item');
      const dot = el('span', 'dot');
      dot.style.background = color;
      const label = el('span', 'lg-label');
      let val = '';
      if (hoverSample >= 0) {
        const v = ch.series[hoverSample];
        val = v === null ? ' — ' : ` ${fmt(v)} ${ch.unit}`;
      }
      label.textContent = `${ch.label}${hoverSample >= 0 ? ':' + val + t : ` (${ch.unit})`}`;
      row.appendChild(dot);
      row.appendChild(label);
      legend.appendChild(row);
    }
  }

  function onHover(e) {
    const canvas = /** @type {HTMLCanvasElement} */ (e.currentTarget);
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const n = state.header.sampleCount;
    if (x < plot.x0 || x > plot.x1 || n <= 1) {
      hoverSample = -1;
    } else {
      const s = Math.round(xToSample(x));
      hoverSample = Math.min(n - 1, Math.max(0, s));
    }
    drawChart();
  }

  // Molette : zoom centré sur le curseur. Ctrl+molette : défilement horizontal.
  function onWheel(e) {
    e.preventDefault();
    if (!state) return;
    const n = state.header.sampleCount;
    if (n <= 1) return;
    const maxEnd = n - 1;
    const rect = e.currentTarget.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const span = view.end - view.start;
    const delta = e.deltaY !== 0 ? e.deltaY : e.deltaX;

    if (e.ctrlKey || e.metaKey) {
      // Défilement horizontal : décalage proportionnel à la largeur visible.
      const shift = Math.sign(delta) * span * 0.15;
      let start = view.start + shift;
      let end = view.end + shift;
      if (start < 0) {
        end -= start;
        start = 0;
      }
      if (end > maxEnd) {
        start -= end - maxEnd;
        end = maxEnd;
      }
      view = { start: Math.max(0, start), end: Math.min(maxEnd, end) };
    } else {
      // Zoom : facteur < 1 si on remonte (zoom avant), > 1 sinon.
      const factor = delta < 0 ? 1 / 1.2 : 1.2;
      let newSpan = span * factor;
      newSpan = Math.min(maxEnd, Math.max(MIN_SPAN, newSpan));
      const cursor = Math.min(maxEnd, Math.max(0, xToSample(mouseX)));
      const ratio = span > 0 ? (cursor - view.start) / span : 0.5;
      let start = cursor - ratio * newSpan;
      let end = start + newSpan;
      if (start < 0) {
        end -= start;
        start = 0;
      }
      if (end > maxEnd) {
        start -= end - maxEnd;
        end = maxEnd;
      }
      view = { start: Math.max(0, start), end: Math.min(maxEnd, end) };
    }
    drawChart();
  }

  function exportCsv() {
    const items = selectedChannels();
    if (items.length === 0) {
      return;
    }
    const n = state.header.sampleCount;
    const cycle = state.header.cycleMs;
    const head = ['sample', 'time_s'];
    for (const { ch } of items) head.push(`id${ch.channelId}_${slug(ch.label)}_${ch.unit}`);
    const lines = [head.join(',')];
    for (let s = 0; s < n; s++) {
      const row = [String(s), (s * cycle / 1000).toFixed(3)];
      for (const { ch } of items) {
        const v = ch.series[s];
        row.push(v === null ? '' : String(v));
      }
      lines.push(row.join(','));
    }
    const base = (state.fileName || 'log').replace(/\.lg2$/i, '');
    vscode.postMessage({ type: 'saveCsv', filename: `${base}_channels.csv`, content: lines.join('\n') });
  }

  window.addEventListener('resize', () => state && drawChart());

  // --- helpers ---
  function el(tag, cls) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    return e;
  }
  function pad(n) {
    return String(n).padStart(2, '0');
  }
  function fmt(v) {
    if (v === null || v === undefined) return '—';
    if (Number.isInteger(v)) return String(v);
    return v.toFixed(Math.abs(v) < 10 ? 3 : 1);
  }
  function slug(s) {
    return s.replace(/[^A-Za-z0-9]+/g, '_').replace(/^_|_$/g, '').toLowerCase() || 'ch';
  }
  function withAlpha(color, a) {
    color = color.trim();
    if (color.startsWith('#')) {
      const r = parseInt(color.slice(1, 3), 16);
      const g = parseInt(color.slice(3, 5), 16);
      const b = parseInt(color.slice(5, 7), 16);
      return `rgba(${r},${g},${b},${a})`;
    }
    return color;
  }
})();
