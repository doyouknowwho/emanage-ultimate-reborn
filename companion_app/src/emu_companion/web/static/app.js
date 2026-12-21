const state = {
    shell: null,
    meta: null,
    lastRefreshedAt: null,
    ui: loadUiState(),
    streamingBuffer: new Map(),
    eventSource: null,
    selectedActionId: null,
    selectedActionDetail: null,
};

const PAGE_DEFINITIONS = {
    map_tree: {
        label: 'Map Tree',
        kicker: 'Map Tree',
        title: 'Session Navigator',
        copy: 'Browse sessions, current operator state, and safe navigation surfaces for the observed legacy runtime.',
        defaultBenchSection: 'context',
    },
    map_trace: {
        label: 'MAP Trace',
        kicker: 'MAP Trace',
        title: 'Live Trace Surface',
        copy: 'Review signal values, transport state, and trace-oriented evidence without leaving the main workspace.',
        defaultBenchSection: 'recommendations',
    },
    parameter_setting: {
        label: 'Parameter Setting',
        kicker: 'Parameter Setting',
        title: 'Engine Operating Surface',
        copy: 'Inspect calibration context, navigation hints, and visible constants for the active legacy page.',
        defaultBenchSection: 'context',
    },
    import_data: {
        label: 'Import Data',
        kicker: 'Import Data',
        title: 'Intake Readiness',
        copy: 'See import state, missing measurements, and safe intake steps before requesting or trusting additional data.',
        defaultBenchSection: 'recommendations',
    },
    compare_data: {
        label: 'Compare Data',
        kicker: 'Compare Data',
        title: 'Comparison Workspace',
        copy: 'Inspect pending deltas, staged comparisons, and the currently selected approval detail in one dedicated page.',
        defaultBenchSection: 'approvals',
    },
    export_data: {
        label: 'Export Data',
        kicker: 'Export Data',
        title: 'Session Handoff',
        copy: 'Review summary, transcript, and outbound session context before handing off or exporting findings.',
        defaultBenchSection: 'recommendations',
    },
};

async function boot() {
    const response = await fetch('/api/bootstrap');
    const payload = await response.json();
    state.meta = payload.meta || null;
    state.shell = payload.shell;
    state.lastRefreshedAt = payload.meta?.generated_at || new Date().toISOString();
    renderShell();
    wireEvents();
    bindActions();
    syncSelectedActionDetail().catch(console.error);
}

function bindActions() {
    document.querySelectorAll('.menu-item').forEach((item) => {
        item.addEventListener('click', () => {
            void handleMenuCommand(item.dataset.menuKey || 'parameter_setting');
        });
    });

    document.getElementById('sidebar-context').addEventListener('click', () => {
        toggleBench('context');
    });

    document.getElementById('toggle-sidebar').addEventListener('click', () => {
        toggleBench();
    });

    document.getElementById('close-sidebar').addEventListener('click', () => {
        closeBench();
    });

    document.getElementById('sidebar-recommendations').addEventListener('click', () => {
        toggleBench('recommendations');
    });

    document.getElementById('sidebar-approvals').addEventListener('click', () => {
        toggleBench('approvals');
    });

    window.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && state.ui.benchOpen) {
            closeBench();
        }
    });

    document.getElementById('new-session').addEventListener('click', async () => {
        const response = await fetch('/api/sessions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: `Workshop ${new Date().toLocaleTimeString()}` }),
        });
        if (response.ok) {
            refreshShell();
        }
    });

    document.getElementById('apply-selection').addEventListener('click', async () => {
        const payload = {
            provider: document.getElementById('provider-select').value,
            agent_id: document.getElementById('agent-select').value,
            persona_id: document.getElementById('persona-select').value,
            session_id: state.shell?.chat?.active_session_id || null,
        };
        await fetch('/api/selection', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        refreshShell();
    });

    document.getElementById('chat-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const input = document.getElementById('chat-input');
        const text = input.value.trim();
        if (!text) {
            return;
        }
        const payload = {
            session_id: state.shell?.chat?.active_session_id || null,
            text,
            provider: document.getElementById('provider-select').value,
            agent_id: document.getElementById('agent-select').value,
            persona_id: document.getElementById('persona-select').value,
        };
        input.value = '';
        await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        refreshShell();
    });
}

function wireEvents() {
    if (state.eventSource) {
        state.eventSource.close();
    }
    const eventSource = new EventSource('/api/events');
    state.eventSource = eventSource;

    eventSource.addEventListener('snapshot', (event) => {
        state.shell = JSON.parse(event.data);
        state.lastRefreshedAt = new Date().toISOString();
        state.streamingBuffer.clear();
        renderShell();
        syncSelectedActionDetail().catch(console.error);
    });

    eventSource.addEventListener('assistant_state', (event) => {
        const payload = JSON.parse(event.data);
        if (state.shell) {
            state.shell.presence.state = payload.state;
            state.shell.presence.detail = payload.detail;
            renderPresence(state.shell.presence);
        }
    });

    eventSource.addEventListener('chat_delta', (event) => {
        const payload = JSON.parse(event.data);
        const current = state.streamingBuffer.get(payload.message_id) || '';
        state.streamingBuffer.set(payload.message_id, current + payload.text);
        renderChat();
    });

    eventSource.addEventListener('chat_completed', () => refreshShell());
    eventSource.addEventListener('chat_failed', () => refreshShell());
    eventSource.addEventListener('action_preview', (event) => syncActionEvent(event).catch(console.error));
    eventSource.addEventListener('action_decision', (event) => syncActionEvent(event).catch(console.error));
    eventSource.addEventListener('action_execution', (event) => syncActionEvent(event).catch(console.error));
}

async function refreshShell() {
    const response = await fetch('/api/state');
    state.shell = await response.json();
    state.lastRefreshedAt = new Date().toISOString();
    renderShell();
    await syncSelectedActionDetail();
}

async function syncActionEvent(event) {
    const payload = JSON.parse(event.data);
    if (!payload.action_id) {
        return;
    }
    if (state.selectedActionId === null || state.selectedActionId === payload.action_id) {
        await loadActionDetail(payload.action_id);
    }
}

async function syncSelectedActionDetail() {
    const approvals = state.shell?.approvals || [];
    if (state.selectedActionId !== null) {
        await loadActionDetail(state.selectedActionId);
        return;
    }
    if (approvals.length) {
        await loadActionDetail(approvals[0].action_id);
        return;
    }
    renderActionDetail();
}

async function loadActionDetail(actionId) {
    const response = await fetch(`/api/action?action_id=${encodeURIComponent(actionId)}`);
    if (response.status === 404) {
        if (state.selectedActionId === actionId) {
            state.selectedActionId = null;
            state.selectedActionDetail = null;
            renderActionDetail();
        }
        return null;
    }
    if (!response.ok) {
        throw new Error(`Action detail request failed with status ${response.status}.`);
    }
    const detail = await response.json();
    setSelectedActionDetail(detail);
    return detail;
}

function setSelectedActionDetail(detail) {
    state.selectedActionDetail = detail;
    state.selectedActionId = detail?.action?.action_id || null;
    if (detail?.action?.action_id) {
        openBench('approvals');
    }
    renderActionDetail();
    renderPageView();
}

async function postJson(path, payload) {
    const response = await fetch(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    const raw = await response.text();
    const parsed = raw ? JSON.parse(raw) : {};
    if (!response.ok) {
        throw new Error(parsed.error || `Request failed with status ${response.status}.`);
    }
    return parsed;
}

function renderShell() {
    if (!state.shell) {
        return;
    }
    renderChrome();
    renderBench();
    renderPresence(state.shell.presence);
    renderSelectors(state.shell.selectors);
    renderSessions(state.shell.sessions);
    renderChat();
    renderTelemetry(state.shell.telemetry);
    renderSoftwareContext(state.shell.software_context);
    renderRecommendations(state.shell.recommendations);
    renderApprovals(state.shell.approvals);
    renderActionDetail();
    renderPageView();
}

function renderChrome() {
    const mode = formatModeLabel(state.meta?.mode || 'demo');
    const activePage = state.shell?.software_context?.active_page_label || state.shell?.software_context?.active_page_key || 'unknown';
    const viewKey = getActiveMenuKey(activePage);
    const definition = PAGE_DEFINITIONS[viewKey] || PAGE_DEFINITIONS.parameter_setting;
    setText('runtime-mode', mode);
    setText('runtime-mode-banner', mode);
    setText('generated-at', formatTimestamp(state.lastRefreshedAt) || '--');
    setText('toolbar-active-page', definition.label);
    setText('status-session-count', String(state.shell?.sessions?.length || 0));
    highlightMenuForContext(activePage);
}

async function handleMenuCommand(menuKey) {
    const resolved = getActiveMenuKey(menuKey);
    state.ui.menuKey = resolved;
    state.ui.benchSection = (PAGE_DEFINITIONS[resolved] || PAGE_DEFINITIONS.parameter_setting).defaultBenchSection;
    persistUiState();

    if (resolved === 'compare_data') {
        await syncSelectedActionDetail();
    }

    renderChrome();
    renderBench();
    renderPageView();
}

function revealMenuTarget(selector, delayMs) {
    window.setTimeout(() => {
        const rawTarget = document.querySelector(selector);
        if (!rawTarget) {
            return;
        }

        const target = rawTarget.closest('.context-card, .telemetry-stack, .session-panel, .approval-panel, .approval-detail-panel') || rawTarget;
        target.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
        target.classList.remove('menu-target-flash');
        void target.offsetWidth;
        target.classList.add('menu-target-flash');
        window.setTimeout(() => {
            target.classList.remove('menu-target-flash');
        }, 900);
    }, delayMs);
}

function renderBench() {
    const shellNode = document.querySelector('.shell');
    const host = document.getElementById('secondary-sidebar-host');
    if (!shellNode || !host) {
        return;
    }

    const activeSection = state.ui.benchSection || 'context';
    const contextCount = state.shell?.telemetry?.length || 0;
    const recommendationCount = state.shell?.recommendations?.length || 0;
    const approvalCount = state.shell?.approvals?.length || 0;
    let config;
    if (activeSection === 'approvals') {
        config = {
            kicker: 'Approval Center',
            title: 'Guarded Actions',
            toggleLabel: state.ui.benchOpen ? 'Hide actions' : 'Show actions',
        };
    } else if (activeSection === 'recommendations') {
        config = {
            kicker: 'Advisor',
            title: 'Tuning Recommendation',
            toggleLabel: state.ui.benchOpen ? 'Hide advisor' : 'Show advisor',
        };
    } else {
        config = {
            kicker: 'Operating Context',
            title: 'Parameter Setting',
            toggleLabel: state.ui.benchOpen ? 'Hide context' : 'Show context',
        };
    }

    shellNode.classList.toggle('bench-open', state.ui.benchOpen);
    host.dataset.open = state.ui.benchOpen ? 'true' : 'false';
    host.dataset.section = activeSection;

    const sidebar = document.getElementById('secondary-sidebar');
    const toggle = document.getElementById('toggle-sidebar');
    const context = document.getElementById('sidebar-context');
    const recommendations = document.getElementById('sidebar-recommendations');
    const approvals = document.getElementById('sidebar-approvals');

    sidebar?.setAttribute('aria-hidden', state.ui.benchOpen ? 'false' : 'true');
    if (toggle) {
        toggle.textContent = config.toggleLabel;
        toggle.setAttribute('aria-expanded', state.ui.benchOpen ? 'true' : 'false');
    }

    setText('secondary-sidebar-kicker', config.kicker);
    setText('secondary-sidebar-title', config.title);
    setText('sidebar-context-count', String(contextCount));
    setText('sidebar-recommendation-count', String(recommendationCount));
    setText('sidebar-approval-count', String(approvalCount));

    context?.classList.toggle('active', activeSection === 'context');
    context?.setAttribute('aria-pressed', activeSection === 'context' ? 'true' : 'false');
    recommendations?.classList.toggle('active', activeSection === 'recommendations');
    recommendations?.setAttribute('aria-pressed', activeSection === 'recommendations' ? 'true' : 'false');
    approvals?.classList.toggle('active', activeSection === 'approvals');
    approvals?.setAttribute('aria-pressed', activeSection === 'approvals' ? 'true' : 'false');
}

function renderPresence(presence) {
    document.getElementById('presence-label').textContent = presence.label;
    document.getElementById('presence-detail').textContent = presence.detail || 'Waiting for telemetry and operator input.';
    const node = document.getElementById('presence-state');
    node.textContent = presence.state;
    node.className = `presence-state ${presence.tone}`;
}

function renderSelectors(selectors) {
    renderSelect('provider-select', selectors.provider_options, selectors.current_provider);
    renderSelect('agent-select', selectors.agent_options, selectors.current_agent_id);
    renderSelect('persona-select', selectors.persona_options, selectors.current_persona_id);
    document.getElementById('model-readout').textContent = selectors.current_model || 'no model';
}

function renderSelect(id, options, currentValue) {
    const select = document.getElementById(id);
    select.innerHTML = '';
    options.forEach((option) => {
        const element = document.createElement('option');
        element.value = option.identifier;
        element.textContent = option.label;
        if (option.identifier === currentValue) {
            element.selected = true;
        }
        select.appendChild(element);
    });
}

function renderSessions(sessions) {
    const container = document.getElementById('sessions-list');
    container.innerHTML = '';
    setText('status-session-count', String(sessions.length));
    sessions.forEach((session) => {
        const row = document.createElement('div');
        row.className = `session-item ${session.active ? 'active' : ''}`;
        const button = document.createElement('button');
        button.innerHTML = `<strong>${escapeHtml(session.title)}</strong><div class="session-meta">${formatTimestamp(session.updated_at)}</div>`;
        button.addEventListener('click', async () => {
            await fetch('/api/selection', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ session_id: session.session_id }),
            });
            refreshShell();
        });
        row.appendChild(button);
        container.appendChild(row);
    });
}

function renderChat() {
    const chat = state.shell.chat;
    document.getElementById('chat-title').textContent = chat.session_title || 'No active session';
    document.getElementById('chat-summary').textContent = chat.rolling_summary || chat.handoff_synopsis || 'No summary yet.';
    const container = document.getElementById('chat-messages');
    container.innerHTML = '';
    chat.messages.forEach((message) => {
        const node = document.createElement('article');
        node.className = `message ${message.role}`;
        const buffered = state.streamingBuffer.get(message.message_id);
        const content = buffered ? `${message.content}${buffered}` : message.content;
        node.innerHTML = `
            <div class="message-meta">${escapeHtml(message.role)}${message.model ? ` · ${escapeHtml(message.model)}` : ''} · ${escapeHtml(message.state)}</div>
            <div>${escapeHtml(content || '(no content yet)')}</div>
        `;
        container.appendChild(node);
    });
    state.streamingBuffer.forEach((text, messageId) => {
        const exists = chat.messages.some((message) => message.message_id === messageId);
        if (!exists) {
            const node = document.createElement('article');
            node.className = 'message assistant';
            node.innerHTML = `<div class="message-meta">assistant · streaming</div><div>${escapeHtml(text)}</div>`;
            container.appendChild(node);
        }
    });
    container.scrollTop = container.scrollHeight;
}

function renderTelemetry(constants) {
    setText('sidebar-context-count', String(constants.length));
    const body = document.getElementById('telemetry-body');
    body.innerHTML = '';
    if (!constants.length) {
        const row = document.createElement('tr');
        row.className = 'empty-row';
        row.innerHTML = '<td colspan="4">No live constants yet.</td>';
        body.appendChild(row);
        return;
    }
    constants.forEach((entry) => {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td>${escapeHtml(entry.label)}</td>
            <td>${escapeHtml(formatValue(entry.display_value, entry.display_unit))}</td>
            <td><span class="pill">${escapeHtml(entry.origin)}</span></td>
            <td><span class="pill">${escapeHtml(entry.evidence_level)}</span></td>
        `;
        body.appendChild(row);
    });
}

function renderSoftwareContext(context) {
    const boxConnection = context.box_connection || 'unknown';
    const legacyConnection = context.original_software_connection || 'unknown';
    const sessionPhase = context.session_phase || 'idle';
    const activePage = context.active_page_label || context.active_page_key || 'unknown';
    const importPhase = context.import_phase ? `${context.import_phase}${context.import_running ? ' · running' : ''}` : 'idle';

    setStatusChip('box-status', boxConnection, toneForConnection(boxConnection));
    setStatusChip('legacy-status', legacyConnection, toneForConnection(legacyConnection));
    setStatusChip('phase-status', sessionPhase, toneForPhase(sessionPhase));
    setText('status-box', boxConnection);
    setText('status-legacy', legacyConnection);
    setText('status-phase', sessionPhase);
    setText('status-transport', context.transport_message || 'none');

    const contextNode = document.getElementById('software-context');
    contextNode.innerHTML = buildDefinitionRows([
        ['USB link', context.transport_message || 'idle'],
        ['Frame count', context.sample_count ?? 'unknown'],
        ['Import cycle', importPhase],
        ['Import note', context.import_message || 'none'],
        ['Map page', activePage],
        ['Modal state', context.modal_dialog || 'none'],
        ['Safety gate', context.blocking_state],
        ['Gate reason', context.blocking_reason || 'none'],
        ['Selected pane', context.selected_panel || 'none'],
    ]);

    const navNode = document.getElementById('navigation-list');
    navNode.innerHTML = '';
    if (!context.navigation_primitives.length && !context.fragile_areas.length) {
        navNode.classList.add('empty');
        return;
    }
    navNode.classList.remove('empty');
    context.navigation_primitives.forEach((primitive) => {
        navNode.appendChild(buildNavigationPrimitiveCard(primitive));
    });
    context.fragile_areas.forEach((area) => {
        navNode.appendChild(buildNoticeCard('Fragile area', area));
    });
}

function renderPageView() {
    const body = document.getElementById('workspace-page-body');
    if (!body || !state.shell) {
        return;
    }

    const activePage = state.shell?.software_context?.active_page_label || state.shell?.software_context?.active_page_key || 'unknown';
    const viewKey = getActiveMenuKey(activePage);
    const definition = PAGE_DEFINITIONS[viewKey] || PAGE_DEFINITIONS.parameter_setting;

    setText('workspace-page-kicker', definition.kicker);
    setText('workspace-page-title', definition.title);
    setText('workspace-page-copy', definition.copy);

    body.innerHTML = '';
    let content;
    if (viewKey === 'map_tree') {
        content = buildMapTreePage();
    } else if (viewKey === 'map_trace') {
        content = buildMapTracePage();
    } else if (viewKey === 'import_data') {
        content = buildImportDataPage();
    } else if (viewKey === 'compare_data') {
        content = buildCompareDataPage();
    } else if (viewKey === 'export_data') {
        content = buildExportDataPage();
    } else {
        content = buildParameterSettingPage();
    }
    body.appendChild(content);
}

function buildMapTreePage() {
    const grid = createPageGrid('two-col');

    const sessionsCard = createPageCard('Session Directory', 'Open workshops and recent operator activity.');
    sessionsCard.appendChild(buildSessionDirectoryNode(state.shell.sessions));
    grid.appendChild(sessionsCard);

    const snapshotCard = createPageCard('Workshop Snapshot', 'Active session, routing, and current legacy observation state.');
    snapshotCard.appendChild(createDefinitionListNode([
        ['Active session', state.shell.chat.session_title || 'none'],
        ['Messages', String(state.shell.chat.messages.length)],
        ['Provider', humanizeKey(state.shell.selectors.current_provider || 'unknown')],
        ['Agent', state.shell.selectors.current_agent_id || 'unknown'],
        ['Persona', state.shell.selectors.current_persona_id || 'unknown'],
        ['Legacy page', state.shell.software_context.active_page_label || state.shell.software_context.active_page_key || 'unknown'],
    ], true));
    grid.appendChild(snapshotCard);

    const navCard = createPageCard('Navigation Surface', 'Current legacy page, fragile areas, and reversible navigation previews.', 'wide');
    const stack = document.createElement('div');
    stack.className = 'page-stack-list';
    if (state.shell.software_context.navigation_primitives.length) {
        state.shell.software_context.navigation_primitives.forEach((primitive) => {
            stack.appendChild(buildNavigationPrimitiveCard(primitive));
        });
    }
    if (state.shell.software_context.fragile_areas.length) {
        state.shell.software_context.fragile_areas.forEach((area) => {
            stack.appendChild(buildNoticeCard('Fragile area', area));
        });
    }
    if (!stack.childElementCount) {
        stack.appendChild(buildEmptyState('No navigation hints are currently available.'));
    }
    navCard.appendChild(stack);
    grid.appendChild(navCard);
    return grid;
}

function buildMapTracePage() {
    const grid = createPageGrid('two-col');
    const context = state.shell.software_context;

    const traceCard = createPageCard('Trace Status', 'Transport, sampling, and runtime observation state for the current stream.');
    traceCard.appendChild(createDefinitionListNode([
        ['Box', context.box_connection || 'unknown'],
        ['Original', context.original_software_connection || 'unknown'],
        ['Phase', context.session_phase || 'idle'],
        ['Transport', context.transport_message || 'none'],
        ['Samples', String(context.sample_count ?? 'unknown')],
        ['Evidence', state.shell.telemetry.length ? 'live visible' : 'no constants'],
    ], true));
    grid.appendChild(traceCard);

    const legacyCard = createPageCard('Legacy Observation', 'Observed page identity and current runtime guardrail state.');
    legacyCard.appendChild(createDefinitionListNode([
        ['Legacy page', context.active_page_label || context.active_page_key || 'unknown'],
        ['Selected pane', context.selected_panel || 'none'],
        ['Blocking state', context.blocking_state || 'unknown'],
        ['Blocking reason', context.blocking_reason || 'none'],
        ['Modal', context.modal_dialog || 'none'],
        ['Import cycle', context.import_phase ? `${context.import_phase}${context.import_running ? ' · running' : ''}` : 'idle'],
    ], true));
    grid.appendChild(legacyCard);

    const constantsCard = createPageCard('Live Constants', 'Current signal values, origin path, and evidence floor.', 'wide');
    constantsCard.appendChild(buildTelemetryTableNode(state.shell.telemetry));
    grid.appendChild(constantsCard);
    return grid;
}

function buildParameterSettingPage() {
    const grid = createPageGrid('two-col');
    const context = state.shell.software_context;
    const importPhase = context.import_phase ? `${context.import_phase}${context.import_running ? ' · running' : ''}` : 'idle';

    const contextCard = createPageCard('Calibration Context', 'Observed legacy page, safety gate, and runtime transport state.');
    contextCard.appendChild(createDefinitionListNode([
        ['USB link', context.transport_message || 'idle'],
        ['Frame count', String(context.sample_count ?? 'unknown')],
        ['Import cycle', importPhase],
        ['Import note', context.import_message || 'none'],
        ['Map page', context.active_page_label || context.active_page_key || 'unknown'],
        ['Modal state', context.modal_dialog || 'none'],
        ['Safety gate', context.blocking_state || 'unknown'],
        ['Gate reason', context.blocking_reason || 'none'],
        ['Selected pane', context.selected_panel || 'none'],
    ]));
    grid.appendChild(contextCard);

    const navCard = createPageCard('Navigation Previews', 'Reversible focus and page hints exposed by the current runtime state.');
    const navStack = document.createElement('div');
    navStack.className = 'page-stack-list';
    if (context.navigation_primitives.length) {
        context.navigation_primitives.forEach((primitive) => {
            navStack.appendChild(buildNavigationPrimitiveCard(primitive));
        });
    }
    if (context.fragile_areas.length) {
        context.fragile_areas.forEach((area) => {
            navStack.appendChild(buildNoticeCard('Fragile area', area));
        });
    }
    if (!navStack.childElementCount) {
        navStack.appendChild(buildEmptyState('No navigation previews are available on the current legacy page.'));
    }
    navCard.appendChild(navStack);
    grid.appendChild(navCard);

    const constantsCard = createPageCard('Live Constants', 'Signal values visible while the current parameter page is observed.', 'wide');
    constantsCard.appendChild(buildTelemetryTableNode(state.shell.telemetry));
    grid.appendChild(constantsCard);
    return grid;
}

function buildImportDataPage() {
    const grid = createPageGrid('two-col');
    const context = state.shell.software_context;
    const gaps = collectMeasurementGaps(state.shell.recommendations);
    const missingData = collectRecommendationStrings(state.shell.recommendations, 'missing_data_requests');
    const nextSteps = collectRecommendationStrings(state.shell.recommendations, 'suggested_next_steps');

    const importCard = createPageCard('Import State', 'Current intake posture and runtime import observations.');
    importCard.appendChild(createDefinitionListNode([
        ['Import cycle', context.import_phase ? `${context.import_phase}${context.import_running ? ' · running' : ''}` : 'idle'],
        ['Import note', context.import_message || 'none'],
        ['Transport', context.transport_message || 'none'],
        ['Frame count', String(context.sample_count ?? 'unknown')],
        ['Legacy page', context.active_page_label || context.active_page_key || 'unknown'],
        ['Blocking state', context.blocking_state || 'unknown'],
    ], true));
    grid.appendChild(importCard);

    const measurementsCard = createPageCard('Required Measurements', 'Inputs still required before intake can be considered reliable.');
    measurementsCard.appendChild(gaps.length ? buildGapList(gaps) : buildEmptyState('No additional measurement gaps are flagged right now.'));
    grid.appendChild(measurementsCard);

    const intakeCard = createPageCard('Intake Checklist', 'Missing requests and safe next steps consolidated from the current advisor output.', 'wide');
    const intakeStack = document.createElement('div');
    intakeStack.className = 'page-stack-list';
    if (missingData.length) {
        const missingBlock = document.createElement('section');
        missingBlock.className = 'detail-block';
        missingBlock.innerHTML = '<h4>Missing Requests</h4>';
        missingBlock.appendChild(buildStringList(missingData, 'recommendation-list'));
        intakeStack.appendChild(missingBlock);
    }
    if (nextSteps.length) {
        const stepsBlock = document.createElement('section');
        stepsBlock.className = 'detail-block';
        stepsBlock.innerHTML = '<h4>Safe Next Steps</h4>';
        stepsBlock.appendChild(buildStringList(nextSteps, 'recommendation-list'));
        intakeStack.appendChild(stepsBlock);
    }
    if (!intakeStack.childElementCount) {
        intakeStack.appendChild(buildEmptyState('No intake checklist items are currently available.'));
    }
    intakeCard.appendChild(intakeStack);
    grid.appendChild(intakeCard);
    return grid;
}

function buildCompareDataPage() {
    const grid = createPageGrid('two-col');

    const listCard = createPageCard('Pending Comparisons', 'Previewed actions, staged deltas, and current comparison candidates.');
    listCard.appendChild(buildApprovalSummaryListNode(state.shell.approvals));
    grid.appendChild(listCard);

    const detailCard = createPageCard('Selected Comparison', 'Current detail, known unknowns, and audit trail for the selected action.');
    const detailHost = document.createElement('div');
    detailHost.className = 'page-action-detail';
    if (state.selectedActionDetail?.action) {
        detailHost.innerHTML = buildActionDetailMarkup(state.selectedActionDetail);
    } else {
        detailHost.appendChild(buildEmptyState('No comparison is selected yet. Choose one from the list to inspect its detail.'));
    }
    detailCard.appendChild(detailHost);
    grid.appendChild(detailCard);
    return grid;
}

function buildExportDataPage() {
    const grid = createPageGrid('two-col');
    const chat = state.shell.chat;

    const handoffCard = createPageCard('Session Handoff', 'Summary and outbound context for the active workshop session.');
    handoffCard.appendChild(createDefinitionListNode([
        ['Session', chat.session_title || 'none'],
        ['Messages', String(chat.messages.length)],
        ['Summary', chat.rolling_summary || 'none'],
        ['Handoff', chat.handoff_synopsis || 'none'],
        ['Provider', humanizeKey(state.shell.selectors.current_provider || 'unknown')],
        ['Agent', state.shell.selectors.current_agent_id || 'unknown'],
        ['Persona', state.shell.selectors.current_persona_id || 'unknown'],
    ]));
    grid.appendChild(handoffCard);

    const summaryCard = createPageCard('Export Readiness', 'Current conversation and context signals that can be handed off or summarized externally.');
    summaryCard.appendChild(buildStringList([
        chat.rolling_summary || 'No rolling summary recorded yet.',
        chat.handoff_synopsis || 'No handoff synopsis recorded yet.',
        state.shell.software_context.transport_message || 'No transport message available.',
    ], 'recommendation-list'));
    grid.appendChild(summaryCard);

    const transcriptCard = createPageCard('Conversation Transcript', 'Operator and companion exchange captured in the current session.', 'wide');
    transcriptCard.appendChild(buildChatTranscriptNode(chat.messages));
    grid.appendChild(transcriptCard);
    return grid;
}

function createPageGrid(layout = 'two-col') {
    const grid = document.createElement('div');
    grid.className = `page-grid ${layout}`;
    return grid;
}

function createPageCard(title, subtitle, extraClass = '') {
    const card = document.createElement('article');
    card.className = ['context-card', 'page-card', extraClass].filter(Boolean).join(' ');
    const heading = document.createElement('h3');
    heading.textContent = title;
    card.appendChild(heading);
    if (subtitle) {
        const copy = document.createElement('p');
        copy.className = 'muted';
        copy.textContent = subtitle;
        card.appendChild(copy);
    }
    return card;
}

function createDefinitionListNode(rows, compact = false) {
    const node = document.createElement('dl');
    node.className = compact ? 'definition-grid compact' : 'definition-grid';
    node.innerHTML = buildDefinitionRows(rows);
    return node;
}

function buildSessionDirectoryNode(sessions) {
    const container = document.createElement('div');
    container.className = 'page-session-list';
    if (!sessions.length) {
        container.appendChild(buildEmptyState('No workshop sessions are available yet.'));
        return container;
    }

    sessions.forEach((session) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = `page-session-button ${session.active ? 'active' : ''}`;
        button.innerHTML = `<strong>${escapeHtml(session.title)}</strong><div class="session-meta">${escapeHtml(formatTimestamp(session.updated_at))}</div>`;
        button.addEventListener('click', async () => {
            await fetch('/api/selection', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ session_id: session.session_id }),
            });
            refreshShell();
        });
        container.appendChild(button);
    });
    return container;
}

function buildTelemetryTableNode(constants) {
    const wrap = document.createElement('div');
    wrap.className = 'table-wrap';
    const table = document.createElement('table');
    table.innerHTML = `
        <thead>
            <tr>
                <th>Signal</th>
                <th>Value</th>
                <th>Origin</th>
                <th>Evidence</th>
            </tr>
        </thead>
    `;
    const body = document.createElement('tbody');
    if (!constants.length) {
        const row = document.createElement('tr');
        row.className = 'empty-row';
        row.innerHTML = '<td colspan="4">No live constants yet.</td>';
        body.appendChild(row);
    } else {
        constants.forEach((entry) => {
            const row = document.createElement('tr');
            row.innerHTML = `
                <td>${escapeHtml(entry.label)}</td>
                <td>${escapeHtml(formatValue(entry.display_value, entry.display_unit))}</td>
                <td><span class="pill">${escapeHtml(entry.origin)}</span></td>
                <td><span class="pill">${escapeHtml(entry.evidence_level)}</span></td>
            `;
            body.appendChild(row);
        });
    }
    table.appendChild(body);
    wrap.appendChild(table);
    return wrap;
}

function buildApprovalSummaryListNode(items) {
    const list = document.createElement('div');
    list.className = 'page-action-list';
    if (!items.length) {
        list.appendChild(buildEmptyState('No comparison candidates are available right now.'));
        return list;
    }

    items.forEach((item) => {
        const card = buildApprovalCard(item);
        if (item.action_id === state.selectedActionId) {
            card.classList.add('selected');
        }
        card.addEventListener('click', async () => {
            await loadActionDetail(item.action_id);
            renderPageView();
            openBench('approvals');
        });
        list.appendChild(card);
    });
    return list;
}

function buildChatTranscriptNode(messages) {
    const transcript = document.createElement('div');
    transcript.className = 'page-transcript';
    if (!messages.length) {
        transcript.appendChild(buildEmptyState('No transcript is available for the active session yet.'));
        return transcript;
    }

    messages.forEach((message) => {
        const node = document.createElement('article');
        node.className = `message ${message.role}`;
        node.innerHTML = `
            <div class="message-meta">${escapeHtml(message.role)}${message.model ? ` · ${escapeHtml(message.model)}` : ''} · ${escapeHtml(message.state)}</div>
            <div>${escapeHtml(message.content || '(no content yet)')}</div>
        `;
        transcript.appendChild(node);
    });
    return transcript;
}

function collectMeasurementGaps(recommendations) {
    const gaps = new Map();
    recommendations.forEach((item) => {
        item.measurement_gaps.forEach((gap) => {
            if (!gaps.has(gap.label)) {
                gaps.set(gap.label, gap);
            }
        });
    });
    return Array.from(gaps.values());
}

function collectRecommendationStrings(recommendations, field) {
    const values = new Set();
    recommendations.forEach((item) => {
        const entries = Array.isArray(item[field]) ? item[field] : [];
        entries.forEach((entry) => {
            if (entry) {
                values.add(entry);
            }
        });
    });
    return Array.from(values.values());
}

function buildEmptyState(label) {
    const node = document.createElement('p');
    node.className = 'page-empty';
    node.textContent = label;
    return node;
}

function renderRecommendations(items) {
    const node = document.getElementById('recommendation-list');
    setText('sidebar-recommendation-count', String(items.length));
    node.innerHTML = '';
    if (!items.length) {
        node.classList.add('empty');
        return;
    }
    node.classList.remove('empty');
    items.forEach((item) => {
        node.appendChild(buildRecommendationCard(item));
    });
}

function buildRecommendationCard(item) {
    const card = document.createElement('article');
    card.className = 'card recommendation-card';

    const meta = document.createElement('div');
    meta.className = 'recommendation-meta';
    if (item.certainty_label) {
        meta.appendChild(buildRecommendationBadge(item.certainty_label, toneForCertainty(item.certainty_label)));
    }
    meta.appendChild(buildRecommendationBadge(humanizeKey(item.kind), 'kind'));
    if (item.confidence_label) {
        meta.appendChild(buildRecommendationBadge(`Confidence ${item.confidence_label}`, 'info'));
    }
    card.appendChild(meta);

    const title = document.createElement('h3');
    title.className = 'recommendation-title';
    title.textContent = item.rationale;
    card.appendChild(title);

    const rail = [
        item.guardrail_state ? `Guardrail: ${humanizeKey(item.guardrail_state)}` : null,
        item.next_allowed_mode ? `Next mode: ${humanizeKey(item.next_allowed_mode)}` : null,
    ].filter(Boolean);
    if (rail.length) {
        const limit = document.createElement('p');
        limit.className = 'recommendation-rail';
        limit.textContent = rail.join(' · ');
        card.appendChild(limit);
    }

    if (item.measurement_gaps.length) {
        card.appendChild(buildRecommendationSection('What blocks action', buildGapList(item.measurement_gaps)));
    }

    if (item.risks.length) {
        card.appendChild(buildRecommendationSection('Risks to watch', buildRiskList(item.risks)));
    }

    const additionalMissingData = item.missing_data_requests.filter(
        (entry) => !item.measurement_gaps.some((gap) => gap.label === entry),
    );
    if (additionalMissingData.length) {
        card.appendChild(buildRecommendationSection('Additional inputs', buildStringList(additionalMissingData, 'recommendation-list')));
    }

    if (item.suggested_next_steps.length) {
        card.appendChild(buildRecommendationSection('Safe next steps', buildStringList(item.suggested_next_steps, 'recommendation-list')));
    }

    if (item.navigation_targets.length) {
        card.appendChild(buildRecommendationSection('Navigation targets', buildNavigationTargetList(item)));
    }

    const details = document.createElement('details');
    details.className = 'recommendation-details';
    details.innerHTML = `
        <summary>Technical details</summary>
        <dl class="definition-grid compact">${buildDefinitionRows([
        ['Recommendation id', item.recommendation_id],
        ['Evidence floor', item.evidence_floor || 'unavailable'],
        ['Guardrail state', item.guardrail_state || 'unavailable'],
        ['Next allowed mode', item.next_allowed_mode || 'unavailable'],
        ['Missing data count', String(item.missing_data_requests.length)],
    ])}</dl>
    `;
    card.appendChild(details);

    return card;
}

function buildRecommendationSection(title, contentNode) {
    const section = document.createElement('section');
    section.className = 'recommendation-section';
    const heading = document.createElement('h4');
    heading.textContent = title;
    section.appendChild(heading);
    section.appendChild(contentNode);
    return section;
}

function buildGapList(gaps) {
    const list = document.createElement('ul');
    list.className = 'recommendation-list';
    gaps.forEach((gap) => {
        const item = document.createElement('li');
        item.className = 'recommendation-item';

        const head = document.createElement('div');
        head.className = 'recommendation-item-head';

        const label = document.createElement('strong');
        label.className = 'recommendation-item-label';
        label.textContent = gap.label;
        head.appendChild(label);

        const tags = document.createElement('div');
        tags.className = 'mini-pills';
        tags.appendChild(buildRecommendationBadge(gap.priority, toneForPriority(gap.priority)));
        tags.appendChild(buildRecommendationBadge(gap.status, toneForStatus(gap.status)));
        head.appendChild(tags);
        item.appendChild(head);

        const why = document.createElement('p');
        why.className = 'recommendation-item-copy';
        why.textContent = gap.why_needed;
        item.appendChild(why);

        list.appendChild(item);
    });
    return list;
}

function buildRiskList(risks) {
    const list = document.createElement('ul');
    list.className = 'recommendation-list';
    risks.forEach((risk) => {
        const item = document.createElement('li');
        item.className = 'recommendation-item';

        const head = document.createElement('div');
        head.className = 'recommendation-item-head';

        const summary = document.createElement('strong');
        summary.className = 'recommendation-item-label';
        summary.textContent = risk.summary;
        head.appendChild(summary);

        const tags = document.createElement('div');
        tags.className = 'mini-pills';
        tags.appendChild(buildRecommendationBadge(risk.severity, toneForSeverity(risk.severity)));
        if (risk.blocks_escalation) {
            tags.appendChild(buildRecommendationBadge('Blocks escalation', 'danger'));
        }
        head.appendChild(tags);
        item.appendChild(head);

        if (risk.mitigation) {
            const mitigation = document.createElement('p');
            mitigation.className = 'recommendation-item-copy';
            mitigation.textContent = risk.mitigation;
            item.appendChild(mitigation);
        }

        list.appendChild(item);
    });
    return list;
}

function buildNavigationTargetList(item) {
    const list = document.createElement('div');
    list.className = 'recommendation-targets';
    item.navigation_targets.forEach((target) => {
        const row = document.createElement('div');
        row.className = 'recommendation-target';

        const body = document.createElement('div');
        body.className = 'recommendation-target-body';

        const label = document.createElement('strong');
        label.className = 'recommendation-item-label';
        label.textContent = target.label;
        body.appendChild(label);

        const reason = document.createElement('p');
        reason.className = 'recommendation-item-copy';
        reason.textContent = target.reason;
        body.appendChild(reason);

        const availability = document.createElement('div');
        availability.className = 'mini-pills';
        availability.appendChild(buildRecommendationBadge(target.available ? 'Available' : 'Unavailable', target.available ? 'good' : 'warn'));
        body.appendChild(availability);

        row.appendChild(body);

        const button = createActionButton(
            `Preview`,
            'primary',
            async () => {
                try {
                    const detail = await postJson('/api/actions/preview', {
                        recommendation_id: item.recommendation_id,
                        primitive_id: target.primitive_id,
                        primitive_key: target.key,
                        session_id: state.shell?.chat?.active_session_id || null,
                        actor: 'assistant',
                    });
                    setSelectedActionDetail(detail);
                    await refreshShell();
                } catch (error) {
                    handleClientError(error);
                }
            },
            !target.available,
        );
        if (!target.available) {
            button.title = target.reason || 'This preview is currently unavailable.';
        }
        row.appendChild(button);

        list.appendChild(row);
    });
    return list;
}

function buildStringList(items, className) {
    const list = document.createElement('ul');
    list.className = className;
    items.forEach((item) => {
        const entry = document.createElement('li');
        entry.className = 'recommendation-item simple';
        entry.textContent = item;
        list.appendChild(entry);
    });
    return list;
}

function buildRecommendationBadge(label, tone = 'info') {
    const node = document.createElement('span');
    node.className = `pill recommendation-badge ${tone}`;
    node.textContent = humanizeKey(label);
    return node;
}

function toneForCertainty(label) {
    const normalized = String(label).toLowerCase();
    if (normalized.includes('certifie')) {
        return 'good';
    }
    if (normalized.includes('fortement probable')) {
        return 'info';
    }
    if (normalized.includes('a mesurer') || normalized.includes('valider')) {
        return 'warn';
    }
    return 'muted';
}

function toneForSeverity(severity) {
    if (severity === 'critical' || severity === 'high') {
        return 'danger';
    }
    if (severity === 'medium') {
        return 'warn';
    }
    return 'info';
}

function toneForPriority(priority) {
    if (priority === 'blocking') {
        return 'danger';
    }
    if (priority === 'important') {
        return 'warn';
    }
    return 'info';
}

function toneForStatus(status) {
    if (status === 'missing' || status === 'operator_input_required') {
        return 'warn';
    }
    if (status === 'stale' || status === 'unavailable_live') {
        return 'danger';
    }
    return 'good';
}

function renderApprovals(items) {
    const node = document.getElementById('approval-list');
    setText('sidebar-approval-count', String(items.length));
    node.innerHTML = '';
    if (!items.length) {
        node.classList.add('empty');
        return;
    }
    node.classList.remove('empty');
    if (state.selectedActionId === null && state.selectedActionDetail === null && items.length) {
        loadActionDetail(items[0].action_id).catch(console.error);
    }
    items.forEach((item) => {
        const card = buildApprovalCard(item);
        if (item.action_id === state.selectedActionId) {
            card.classList.add('selected');
        }
        card.addEventListener('click', () => {
            openBench('approvals');
            loadActionDetail(item.action_id).catch(handleClientError);
        });

        const pills = document.createElement('div');
        pills.className = 'mini-pills';
        [item.risk_label, item.executor_status, item.decision_by ? `by ${item.decision_by}` : null]
            .filter(Boolean)
            .forEach((label) => pills.appendChild(buildPill(label)));
        if (pills.childElementCount) {
            card.appendChild(pills);
        }

        const actions = document.createElement('div');
        actions.className = 'action-row';
        if (item.can_request) {
            actions.appendChild(createActionButton('Request approval', 'primary', async () => {
                const note = window.prompt('Approval request note (optional). Leave blank to continue.', '');
                if (note === null) {
                    return;
                }
                try {
                    const detail = await postJson('/api/actions/request', {
                        action_id: item.action_id,
                        actor: 'operator',
                        note: note || undefined,
                    });
                    setSelectedActionDetail(detail);
                    await refreshShell();
                } catch (error) {
                    handleClientError(error);
                }
            }));
        }
        if (item.can_allow) {
            actions.appendChild(createActionButton('Allow once', 'success', async () => {
                const reason = window.prompt('Approval note (optional). This action will remain single-use.', '');
                if (reason === null) {
                    return;
                }
                try {
                    const detail = await postJson('/api/actions/decide', {
                        action_id: item.action_id,
                        decision: 'allow_once',
                        actor: 'operator',
                        reason: reason || undefined,
                    });
                    setSelectedActionDetail(detail);
                    await refreshShell();
                } catch (error) {
                    handleClientError(error);
                }
            }));
            actions.appendChild(createActionButton('Deny', 'danger', async () => {
                const reason = window.prompt('Reason for denial (optional).', '');
                if (reason === null) {
                    return;
                }
                try {
                    const detail = await postJson('/api/actions/decide', {
                        action_id: item.action_id,
                        decision: 'deny',
                        actor: 'operator',
                        reason: reason || undefined,
                    });
                    setSelectedActionDetail(detail);
                    await refreshShell();
                } catch (error) {
                    handleClientError(error);
                }
            }));
        }
        if (item.can_execute) {
            actions.appendChild(createActionButton('Execute now', 'warn', async () => {
                if (!window.confirm('Execute this allow-once action now?')) {
                    return;
                }
                try {
                    const detail = await postJson('/api/actions/execute', {
                        action_id: item.action_id,
                        actor: 'operator',
                    });
                    setSelectedActionDetail(detail);
                    await refreshShell();
                } catch (error) {
                    handleClientError(error);
                }
            }));
        }
        if (!actions.childElementCount && item.lifecycle_state === 'allowed-once' && item.executor_status !== 'ready') {
            actions.appendChild(createActionButton('Execution unavailable in lot 09', 'danger', () => { }, true));
        }
        if (actions.childElementCount) {
            card.appendChild(actions);
        }
        node.appendChild(card);
    });
}

function renderActionDetail() {
    const node = document.getElementById('approval-detail');
    const detail = state.selectedActionDetail;
    if (!detail || !detail.action) {
        node.classList.add('empty');
        node.innerHTML = '';
        return;
    }
    node.classList.remove('empty');
    node.innerHTML = buildActionDetailMarkup(detail);
}

function buildActionDetailMarkup(detail) {
    const action = detail.action;
    const payload = isPlainObject(action.preview_payload) ? action.preview_payload : {};
    const comparisonRows = Array.isArray(payload.comparison_rows) ? payload.comparison_rows : [];
    const currentContext = isPlainObject(payload.current_context) ? payload.current_context : {};
    const knownUnknowns = Array.isArray(payload.known_unknowns) ? payload.known_unknowns : [];
    const auditEvents = Array.isArray(detail.audit_events) ? detail.audit_events : [];

    return `
        <div class="detail-top">
            <div>
                <p class="eyebrow">${escapeHtml(action.action_id)}</p>
                <h3>${escapeHtml(`${action.action_class} · ${action.lifecycle_state}`)}</h3>
            </div>
            <div class="mini-pills">
                ${renderPillHtml(action.risk_label || 'risk unknown')}
                ${renderPillHtml(action.executor_status || 'executor unknown')}
            </div>
        </div>
        <p class="muted">${escapeHtml(action.justification || 'No justification recorded.')}</p>
        <dl class="definition-grid compact">${buildDefinitionRows([
        ['Intent', stringifyValue(payload.intent || payload.label || 'unknown')],
        ['Target', stringifyValue(payload.target_ref || payload.primitive_key || 'unknown')],
        ['Source', stringifyValue(action.source_kind || action.source_ref || 'manual')],
        ['Requested', formatTimestamp(action.requested_at) || 'not requested'],
        ['Decision', action.decision_by ? `${action.decision_by}${action.decision_reason ? ` · ${action.decision_reason}` : ''}` : 'pending'],
        ['Updated', formatTimestamp(action.updated_at) || formatTimestamp(action.created_at) || 'unknown'],
    ])}</dl>
        <section class="detail-block">
            <h4>Current Context</h4>
            ${Object.keys(currentContext).length
            ? `<dl class="definition-grid compact">${buildDefinitionRows(
                Object.entries(currentContext).map(([label, value]) => [humanizeKey(label), stringifyValue(value)]),
            )}</dl>`
            : '<p class="muted">No current context captured.</p>'}
        </section>
        <section class="detail-block">
            <h4>Comparison</h4>
            ${buildComparisonHtml(comparisonRows)}
        </section>
        <div class="detail-columns">
            <section class="detail-block">
                <h4>Known Unknowns</h4>
                ${buildListHtml(knownUnknowns, 'No unknowns captured for this preview.')}
            </section>
            <section class="detail-block">
                <h4>Audit Trail</h4>
                ${buildAuditHtml(auditEvents)}
            </section>
        </div>
        ${action.execution_result ? `<section class="detail-block"><h4>Execution Result</h4><pre>${escapeHtml(JSON.stringify(action.execution_result, null, 2))}</pre></section>` : ''}
    `;
}

function buildCard(title, subtitle, payload = null, extraClass = '') {
    const node = document.createElement('article');
    node.className = ['card', extraClass].filter(Boolean).join(' ');
    const payloadHtml = payload ? `<pre>${escapeHtml(JSON.stringify(payload, null, 2))}</pre>` : '';
    node.innerHTML = `<strong>${escapeHtml(title)}</strong><p class="muted">${escapeHtml(subtitle)}</p>${payloadHtml}`;
    return node;
}

function buildNavigationPrimitiveCard(primitive) {
    const node = document.createElement('article');
    node.className = 'card navigation-card';
    const payload = isPlainObject(primitive.preview_payload) ? primitive.preview_payload : {};
    const reason = primitive.blocked_reason || payload.intent || 'Reversible navigation preview available.';
    node.innerHTML = `
        <strong>${escapeHtml(primitive.label || primitive.key || 'Navigation preview')}</strong>
        <p class="muted">${escapeHtml(reason)}</p>
    `;

    const pills = document.createElement('div');
    pills.className = 'mini-pills';
    pills.appendChild(buildPill(primitive.executable ? 'Executable' : 'Preview only'));
    if (primitive.reversible) {
        pills.appendChild(buildPill('Reversible'));
    }
    if (primitive.blocked_reason) {
        pills.appendChild(buildPill('Blocked'));
    }
    node.appendChild(pills);

    const strip = buildKvStrip([
        ['Primitive', primitive.key || primitive.primitive_id || 'unknown'],
        ['Target', payload.target_ref || payload.primitive_key || payload.target_label || 'operator surface'],
    ]);
    if (strip.childElementCount) {
        node.appendChild(strip);
    }
    return node;
}

function buildNoticeCard(title, copy) {
    const node = document.createElement('article');
    node.className = 'card notice-card';
    node.innerHTML = `<strong>${escapeHtml(title)}</strong><p class="muted">${escapeHtml(copy)}</p>`;
    return node;
}

function buildApprovalCard(item) {
    const node = document.createElement('article');
    node.className = 'card approval-card';
    const payload = isPlainObject(item.preview_payload) ? item.preview_payload : {};
    const title = payload.intent || payload.label || `${item.action_class} · ${item.lifecycle_state}`;
    node.innerHTML = `
        <strong>${escapeHtml(title)}</strong>
        <p class="muted">${escapeHtml(item.justification || 'No justification recorded.')}</p>
    `;
    const strip = buildKvStrip([
        ['Target', payload.target_ref || payload.primitive_key || 'preview'],
        ['Mode', payload.comparison_mode || item.lifecycle_state || 'preview'],
    ]);
    if (strip.childElementCount) {
        node.appendChild(strip);
    }
    return node;
}

function buildKvStrip(entries) {
    const strip = document.createElement('div');
    strip.className = 'kv-strip';
    entries
        .filter(([, value]) => value !== null && value !== undefined && value !== '')
        .forEach(([label, value]) => {
            const item = document.createElement('div');
            item.className = 'kv-item';
            item.innerHTML = `<span class="signal-label">${escapeHtml(label)}</span><strong>${escapeHtml(stringifyValue(value))}</strong>`;
            strip.appendChild(item);
        });
    return strip;
}

function buildPill(label) {
    const node = document.createElement('span');
    node.className = 'pill';
    node.textContent = label;
    return node;
}

function renderPillHtml(label) {
    return `<span class="pill">${escapeHtml(label)}</span>`;
}

function createActionButton(label, tone, handler, disabled = false) {
    const button = document.createElement('button');
    button.className = `action-button ${tone}`;
    button.textContent = label;
    button.disabled = disabled;
    button.addEventListener('click', (event) => {
        event.stopPropagation();
        handler();
    });
    return button;
}

function buildComparisonHtml(rows) {
    if (!rows.length) {
        return '<p class="muted">No comparison rows were captured for this action.</p>';
    }
    const body = rows.map((row) => `
        <tr>
            <td>${escapeHtml(stringifyValue(row.label || 'Field'))}</td>
            <td>${escapeHtml(stringifyValue(row.before || 'unchanged'))}</td>
            <td>${escapeHtml(stringifyValue(row.after || 'unchanged'))}</td>
            <td>${escapeHtml(stringifyValue(row.change || 'observe'))}</td>
        </tr>
    `).join('');
    return `
        <div class="comparison-wrap">
            <table class="comparison-table">
                <thead>
                    <tr>
                        <th>Field</th>
                        <th>Before</th>
                        <th>After</th>
                        <th>Change</th>
                    </tr>
                </thead>
                <tbody>${body}</tbody>
            </table>
        </div>
    `;
}

function buildListHtml(items, emptyLabel) {
    if (!items.length) {
        return `<p class="muted">${escapeHtml(emptyLabel)}</p>`;
    }
    return `<ul class="plain-list">${items.map((item) => `<li>${escapeHtml(stringifyValue(item))}</li>`).join('')}</ul>`;
}

function buildAuditHtml(events) {
    if (!events.length) {
        return '<p class="muted">No audit events recorded yet.</p>';
    }
    return `
        <ol class="audit-list">
            ${events.map((event) => `
                <li class="audit-item">
                    <strong>${escapeHtml(stringifyValue(event.event_type))}</strong>
                    <span class="audit-time">${escapeHtml(formatTimestamp(event.created_at) || event.created_at || '')}</span>
                    <div class="muted">${escapeHtml([event.actor, event.note].filter(Boolean).join(' · ') || 'system')}</div>
                </li>
            `).join('')}
        </ol>
    `;
}

function compactObject(payload) {
    const compact = {};
    Object.entries(payload).forEach(([key, value]) => {
        if (value !== null && value !== undefined && value !== '') {
            compact[key] = value;
        }
    });
    return Object.keys(compact).length ? compact : null;
}

function buildDefinitionRows(rows) {
    return rows.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd>`).join('');
}

function humanizeKey(value) {
    return String(value)
        .replace(/[_-]/g, ' ')
        .replace(/\b\w/g, (match) => match.toUpperCase());
}

function formatModeLabel(value) {
    return String(value || 'demo')
        .replace(/[_-]/g, ' ')
        .toUpperCase();
}

function loadUiState() {
    try {
        const raw = window.localStorage.getItem('emu-companion-ui');
        if (!raw) {
            return { benchOpen: false, benchSection: 'context', menuKey: 'parameter_setting' };
        }
        const parsed = JSON.parse(raw);
        const benchSection = ['context', 'recommendations', 'approvals'].includes(parsed?.benchSection)
            ? parsed.benchSection
            : 'context';
        const menuKey = ['map_tree', 'map_trace', 'parameter_setting', 'import_data', 'compare_data', 'export_data'].includes(parsed?.menuKey)
            ? parsed.menuKey
            : 'parameter_setting';
        return {
            benchOpen: Boolean(parsed?.benchOpen),
            benchSection,
            menuKey,
        };
    } catch {
        return { benchOpen: false, benchSection: 'context', menuKey: 'parameter_setting' };
    }
}

function persistUiState() {
    try {
        window.localStorage.setItem('emu-companion-ui', JSON.stringify(state.ui));
    } catch {
        // Ignore storage failures for local-only UI preferences.
    }
}

function openBench(section = state.ui.benchSection || 'context') {
    state.ui.benchOpen = true;
    state.ui.benchSection = section;
    persistUiState();
    renderBench();
}

function closeBench() {
    state.ui.benchOpen = false;
    persistUiState();
    renderBench();
}

function toggleBench(section = state.ui.benchSection || 'context') {
    if (state.ui.benchOpen && state.ui.benchSection === section) {
        closeBench();
        return;
    }
    openBench(section);
}

function setText(id, value) {
    const node = document.getElementById(id);
    if (node) {
        node.textContent = value;
    }
}

function setStatusChip(id, label, tone) {
    const node = document.getElementById(id);
    if (!node) {
        return;
    }
    node.textContent = label;
    node.className = `status-chip ${tone}`;
}

function toneForConnection(value) {
    const normalized = String(value || '').toLowerCase();
    if (!normalized || normalized === 'unknown') {
        return 'neutral';
    }
    if (normalized.includes('connected')) {
        return 'good';
    }
    if (normalized.includes('error') || normalized.includes('disconnected') || normalized.includes('not found')) {
        return 'error';
    }
    return 'warn';
}

function toneForPhase(value) {
    const normalized = String(value || '').toLowerCase();
    if (!normalized || normalized === 'idle') {
        return 'neutral';
    }
    if (normalized.includes('error') || normalized.includes('failed')) {
        return 'error';
    }
    if (normalized.includes('import') || normalized.includes('start') || normalized.includes('sync')) {
        return 'thinking';
    }
    if (normalized.includes('observe') || normalized.includes('stream') || normalized.includes('run')) {
        return 'observing';
    }
    return 'warn';
}

function highlightMenuForContext(activePage) {
    const target = getActiveMenuKey(activePage);
    document.querySelectorAll('.menu-item').forEach((item) => {
        item.classList.toggle('active', item.dataset.menuKey === target);
    });
}

function getActiveMenuKey(activePage) {
    if (PAGE_DEFINITIONS[activePage]) {
        return activePage;
    }
    if (state.ui.menuKey && PAGE_DEFINITIONS[state.ui.menuKey]) {
        return state.ui.menuKey;
    }

    const normalized = String(activePage || '').toLowerCase();
    if (normalized.includes('trace')) {
        return 'map_trace';
    }
    if (normalized.includes('compare')) {
        return 'compare_data';
    }
    if (normalized.includes('import')) {
        return 'import_data';
    }
    if (normalized.includes('export')) {
        return 'export_data';
    }
    if (normalized.includes('tree')) {
        return 'map_tree';
    }
    return 'parameter_setting';
}

function stringifyValue(value) {
    if (value === null || value === undefined || value === '') {
        return 'unavailable';
    }
    if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
        return String(value);
    }
    return JSON.stringify(value);
}

function isPlainObject(value) {
    return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}

function formatTimestamp(value) {
    if (!value) {
        return '';
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
        return value;
    }
    return date.toLocaleString();
}

function formatValue(value, unit) {
    if (value === null || value === undefined || value === '') {
        return 'unavailable';
    }
    return unit ? `${value} ${unit}` : `${value}`;
}

function escapeHtml(value) {
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function handleClientError(error) {
    console.error(error);
    window.alert(error instanceof Error ? error.message : 'Request failed.');
}

boot().catch((error) => {
    console.error(error);
});