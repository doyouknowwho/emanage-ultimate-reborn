// @ts-check
(function () {
  const vscode = acquireVsCodeApi();
  const app = document.getElementById('app');

  /** @type {any} */
  let state = null;
  let currentMapId = null;

  vscode.postMessage({ type: 'ready' });
  window.addEventListener('message', (e) => {
    if (e.data.type === 'data') render(e.data.payload);
  });

  function render(payload) {
    if (!payload.ok) {
      app.innerHTML = `<div class="error"><h2>Impossible de lire le fichier .EM2</h2><pre></pre></div>`;
      app.querySelector('pre').textContent = payload.error;
      return;
    }
    state = payload;
    currentMapId = (state.maps.find((m) => m.filledCount > 0) || state.maps[0]).id;

    app.innerHTML = '';
    app.appendChild(buildHeader());
    const layout = el('div', 'layout');
    layout.appendChild(buildSidebar());
    const mapPane = el('div', 'map-pane');
    mapPane.id = 'map-pane';
    layout.appendChild(mapPane);
    app.appendChild(layout);
    drawMap();
  }

  function buildHeader() {
    const wrap = el('header', 'topbar');
    const title = el('div', 'title');
    title.innerHTML = `<h1></h1><span class="sub">cartographie EMU · ${state.fileSize} octets</span>`;
    title.querySelector('h1').textContent = state.fileName || 'carto.EM2';
    wrap.appendChild(title);
    const exportBtn = el('button', 'export');
    exportBtn.textContent = 'Exporter la carte en CSV';
    exportBtn.onclick = exportCsv;
    wrap.appendChild(exportBtn);
    return wrap;
  }

  function buildSidebar() {
    const side = el('aside', 'sidebar');

    // Entrée Paramètres en tête.
    const pgroup = el('div', 'map-group');
    const pitem = el('button', 'map-item param-item');
    pitem.dataset.id = '__params__';
    const pn = el('span', 'mi-name');
    pn.textContent = '⚙ Paramètres';
    const pm = el('span', 'mi-meta');
    pm.textContent = `${state.params.length} champs · tous onglets`;
    pitem.appendChild(pn);
    pitem.appendChild(pm);
    pitem.onclick = () => {
      currentMapId = '__params__';
      updateActive();
      drawMap();
    };
    pgroup.appendChild(pitem);
    side.appendChild(pgroup);

    const groups = {};
    for (const m of state.maps) {
      (groups[m.group] = groups[m.group] || []).push(m);
    }
    for (const group of Object.keys(groups)) {
      const g = el('div', 'map-group');
      const h = el('div', 'group-title');
      h.textContent = group;
      g.appendChild(h);
      for (const m of groups[group]) {
        const item = el('button', 'map-item' + (m.filledCount === 0 ? ' empty' : ''));
        item.dataset.id = m.id;
        const name = el('span', 'mi-name');
        name.textContent = m.name;
        const meta = el('span', 'mi-meta');
        meta.textContent = m.filledCount === 0 ? 'vide / non utilisée' : `${m.filledCount} cellules · ${m.valueUnit}`;
        item.appendChild(name);
        item.appendChild(meta);
        item.onclick = () => {
          currentMapId = m.id;
          updateActive();
          drawMap();
        };
        g.appendChild(item);
      }
      side.appendChild(g);
    }
    return side;
  }

  function updateActive() {
    document.querySelectorAll('.map-item').forEach((it) => {
      it.classList.toggle('active', it.dataset.id === currentMapId);
    });
  }

  function currentMap() {
    return state.maps.find((m) => m.id === currentMapId);
  }

  // Couleur heatmap : bleu (bas) -> vert -> rouge (haut), comme un dégradé de carte.
  function heat(v, lo, hi) {
    if (lo === hi) return 'hsl(140, 45%, 55%)';
    const t = Math.max(0, Math.min(1, (v - lo) / (hi - lo)));
    const hue = 220 - t * 220; // 220 (bleu) -> 0 (rouge)
    return `hsl(${hue}, 70%, 52%)`;
  }

  function drawMap() {
    updateActive();
    const pane = document.getElementById('map-pane');
    pane.innerHTML = '';

    if (currentMapId === '__params__') {
      drawParams(pane);
      return;
    }

    const m = currentMap();

    const info = el('div', 'map-info');
    const stat =
      m.filledCount === 0
        ? 'Carte vide (toutes cellules non utilisées)'
        : `min ${fmt(m.min)} · max ${fmt(m.max)} · ${m.valueUnit}`;
    info.innerHTML = `<h2></h2><span class="mi2"></span>`;
    info.querySelector('h2').textContent = m.name;
    const rowDesc = m.rowUnit === 'V' ? 'tension (V)' : m.rowUnit === 'PSI' ? 'pression (PSI)' : 'charge (%)';
    info.querySelector('.mi2').textContent =
      `Colonnes : rpm · Lignes : ${rowDesc} · Valeurs : ${m.valueUnit} · ${stat}`;
    pane.appendChild(info);

    const wrap = el('div', 'table-wrap');
    const table = el('table', 'map-table');

    // En-tête : coin + colonnes rpm.
    const thead = el('thead');
    const htr = el('tr');
    const corner = el('th', 'corner');
    corner.textContent = `${m.rowUnit} \\ rpm`;
    htr.appendChild(corner);
    for (const c of m.colAxis) {
      const th = el('th', 'col-head');
      th.textContent = String(c);
      htr.appendChild(th);
    }
    thead.appendChild(htr);
    table.appendChild(thead);

    const lo = m.min ?? 0;
    const hi = m.max ?? 0;
    const tbody = el('tbody');
    for (let r = 0; r < m.cells.length; r++) {
      const tr = el('tr');
      const rh = el('th', 'row-head');
      rh.textContent =
        m.rowUnit === 'V' ? m.rowAxis[r].toFixed(2) : m.rowUnit === 'PSI' ? m.rowAxis[r].toFixed(1) : String(m.rowAxis[r]);
      tr.appendChild(rh);
      for (let c = 0; c < m.cells[r].length; c++) {
        const v = m.cells[r][c];
        const td = el('td', 'cell');
        if (v === null) {
          td.textContent = '-';
          td.classList.add('empty-cell');
        } else {
          td.textContent = fmt(v);
          td.style.background = heat(v, lo, hi);
          td.style.color = '#0b0b0b';
        }
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    pane.appendChild(wrap);
  }

  function drawParams(pane) {
    const info = el('div', 'map-info');
    info.innerHTML = `<h2>Paramètres</h2><span class="mi2">Valeurs scalaires confirmées (page 0x01). Onglets non décodés : index d'énumération renvoyant aux tables de l'exe.</span>`;
    pane.appendChild(info);

    const groups = {};
    for (const p of state.params) (groups[p.tab] = groups[p.tab] || []).push(p);

    const wrap = el('div', 'params-wrap');
    for (const tab of Object.keys(groups)) {
      const card = el('div', 'param-card');
      const h = el('div', 'param-tab');
      h.textContent = tab;
      card.appendChild(h);
      const table = el('table', 'param-table');
      for (const p of groups[tab]) {
        const tr = el('tr');
        const k = el('td', 'pk');
        k.textContent = p.label;
        const v = el('td', 'pv');
        v.textContent = p.unit ? `${p.value} ${p.unit}` : p.value;
        const o = el('td', 'po');
        o.textContent = '0x' + p.offset.toString(16).toUpperCase().padStart(4, '0');
        tr.appendChild(k);
        tr.appendChild(v);
        tr.appendChild(o);
        table.appendChild(tr);
      }
      card.appendChild(table);
      wrap.appendChild(card);
    }
    pane.appendChild(wrap);
  }

  function exportCsv() {
    if (currentMapId === '__params__') {
      const lines = ['tab,parameter,value,unit,offset'];
      for (const p of state.params) {
        lines.push([p.tab, p.label, p.value, p.unit, '0x' + p.offset.toString(16)].join(','));
      }
      const base = (state.fileName || 'carto').replace(/\.em2$/i, '');
      vscode.postMessage({ type: 'saveCsv', filename: `${base}_params.csv`, content: lines.join('\n') });
      return;
    }
    const m = currentMap();
    const lines = [];
    lines.push([`${m.rowUnit}\\rpm`, ...m.colAxis.map(String)].join(','));
    for (let r = 0; r < m.cells.length; r++) {
      const head =
        m.rowUnit === 'V' ? m.rowAxis[r].toFixed(2) : m.rowUnit === 'PSI' ? m.rowAxis[r].toFixed(1) : String(m.rowAxis[r]);
      const row = [head];
      for (const v of m.cells[r]) row.push(v === null ? '' : String(v));
      lines.push(row.join(','));
    }
    const base = (state.fileName || 'carto').replace(/\.em2$/i, '');
    vscode.postMessage({ type: 'saveCsv', filename: `${base}_${m.id}.csv`, content: lines.join('\n') });
  }

  // helpers
  function el(tag, cls) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    return e;
  }
  function fmt(v) {
    if (v === null || v === undefined) return '-';
    return Number.isInteger(v) ? String(v) : v.toFixed(1);
  }
})();
