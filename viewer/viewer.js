// second-brain-system viewer: the day view
(() => {
  const state = {
    currentDate: todayISO(), // the day on screen
    target: todayISO(),      // the last one requested, which may still be loading
    plan: null,
    log: null,
    dates: { plans: [], logs: [] },
    expanded: null, // task_id of the expanded card (to show the logging form)
    loading: 0,     // number of the last load requested; an earlier one that arrives late is discarded
    busy: false,    // loading or saving: the board can't be touched
    logError: null,
  };

  function nowBA() { return new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 19); } // Buenos Aires
  function todayISO() { return nowBA().slice(0, 10); }

  function timeStrToMin(t) { const [h, m] = t.split(':').map(Number); return h * 60 + m; }
  function minToStr(m) { const h = Math.floor(m / 60) % 24; return `${String(h).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; }
  function shiftDate(iso, days) {
    const d = new Date(iso + 'T12:00:00-03:00');
    d.setDate(d.getDate() + days);
    return d.toISOString().slice(0, 10);
  }
  const DOW_NAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  function dowName(iso) { return DOW_NAMES[new Date(iso + 'T12:00:00-03:00').getDay()]; }

  async function api(path, opts) {
    const res = await fetch(path, opts);
    const data = await res.json().catch(() => null);
    if (!res.ok && res.status !== 404) throw new Error(data?.error || `${path}: ${res.status}`);
    return { ok: res.ok, data };
  }

  async function loadDates() {
    const r = await api('/api/dates');
    state.dates = r.data || { plans: [], logs: [] };
    // A viewer left running since before an update gives this page less than it needs, and the board would come out short without saying so.
    document.getElementById('old-server').hidden = state.dates.format >= 2;
  }

  async function loadDay(date) {
    if (state.saving || (!state.busy && !discardChanges())) {
      document.getElementById('date-picker').value = state.currentDate;
      return;
    }
    const turn = ++state.loading;
    state.target = date;
    setBusy(true);
    // The date only changes once the day is on screen: what gets saved goes to the day being shown.
    try {
      const [planR, logR] = await Promise.all([api(`/api/plan/${date}`), api(`/api/log/${date}`).catch((e) => ({ data: null, error: e.message }))]);
      if (turn !== state.loading) return;
      Object.assign(state, { currentDate: date, expanded: null, plan: planR.ok ? planR.data : null, log: logR.data, logError: logR.error });
      render();
    } catch (e) {
      if (turn !== state.loading) return;
      Object.assign(state, { currentDate: date, expanded: null, plan: null, log: null });
      document.getElementById('date-picker').value = date;
      document.getElementById('brief').innerHTML = `<div class="error">Could not show ${escapeHtml(date)}: ${escapeHtml(e.message)}</div>`;
    }
    setBusy(false);
  }

  function setBusy(busy) {
    state.busy = busy;
    document.getElementById('brief').inert = busy;
  }

  // does the form have something written that was not saved?
  function formDirty(form) {
    const e = entryByTaskId()[form.dataset.taskId];
    const { time_spent_min: time, status, notes } = form.elements;
    return time.value !== time.defaultValue || time.validity.badInput
      || notes.value !== notes.defaultValue || status.value !== String(e?.status || 'done');
  }
  const hasChanges = () => [...document.querySelectorAll('.tl-form')].some(formDirty);
  function discardChanges() {
    return !hasChanges() || window.confirm('There are unsaved changes. Discard them?');
  }
  window.addEventListener('beforeunload', (ev) => { if (state.saving || hasChanges()) ev.preventDefault(); });

  function actualByTaskId() {
    const map = {};
    for (const e of (state.log?.entries || [])) {
      map[e.task_id] = (map[e.task_id] || 0) + (Number(e.time_spent_min) || 0);
    }
    return map;
  }

  function entryByTaskId() {
    const map = {};
    for (const e of (state.log?.entries || [])) map[e.task_id] ??= e; // the same one upsertEntry updates
    return map;
  }

  function render() {
    document.getElementById('date-picker').value = state.currentDate;
    renderBrief();
    if (state.logError) document.getElementById('brief').insertAdjacentHTML('afterbegin', `<div class="error">Could not read what was logged: ${escapeHtml(state.logError)}. To log time, reload the page.</div>`);
  }

  // helper: category color from plan.categories
  function catColor(cat) { return (state.plan?.categories || {})[cat] || '#64748b'; }
  // helper: days until an ISO date (from currentDate)
  function daysUntil(iso) {
    if (!iso) return null;
    const a = new Date(state.currentDate + 'T12:00:00-03:00');
    const b = new Date(iso + 'T12:00:00-03:00');
    return Math.round((b - a) / 86400000);
  }

  const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  function longDate(iso) {
    const d = new Date(iso + 'T12:00:00-03:00');
    return `${dowName(iso)}, ${MONTHS[d.getMonth()]} ${d.getDate()}`;
  }
  function sectionLabel(text) { return `<h2 class="brief-section">${escapeHtml(text)}</h2>`; }

  // the day in one line, the way an assistant would write it
  function buildLead(fixed, must) {
    const bits = [];
    if (fixed.length) bits.push(`${fixed.length} fixed ${fixed.length === 1 ? 'thing' : 'things'} on the calendar`);
    if (must.length) bits.push(`${must.length} that ${must.length === 1 ? 'matters' : 'matter'}`);
    let s = bits.length ? bits.join(' · ') + '.' : '';
    if (must[0]) s += ` Focus: ${must[0].title}.`;
    return s;
  }

  // Editorial render: the brief for the day (one column, like a document)
  function renderBrief() {
    const el = document.getElementById('brief');
    const isToday = state.currentDate === todayISO();
    const kicker = isToday ? 'today' : 'your day';
    let head = `<header class="brief-head"><p class="brief-kicker">${kicker}</p><h1 class="brief-date">${escapeHtml(longDate(state.currentDate))}</h1>`;

    if (!state.plan) {
      el.innerHTML = head + `<p class="brief-lead">There is no plan for this date. Create it with <code>/plan-today</code>.</p></header>`;
      return;
    }
    const p = state.plan;
    const must = p.must_dos || [];
    const lanes = p.lanes || [];
    const fixed = (p.blocks || []).slice().sort((a, b) => timeStrToMin(a.start || '00:00') - timeStrToMin(b.start || '00:00'));
    const alerts = p.alerts || [];
    const upcoming = p.upcoming || [];
    const entries = entryByTaskId();
    const titleByBlockId = {};
    for (const b of p.blocks || []) if (b.id) titleByBlockId[b.id] = b.title;

    const recs = p.strategic_recommendations || [];
    const lead = recs[0] || buildLead(fixed, must);
    let html = head + (lead ? `<p class="brief-lead">${escapeHtml(lead)}</p>` : '') + '</header>';

    // Your day (fixed calendar): the frame of the day goes first
    if (fixed.length) {
      html += sectionLabel('Your day');
      html += '<div class="agenda">';
      for (const b of fixed) {
        const att = (b.attention && b.attention !== 'full') ? `<span class="ag-att">${escapeHtml(b.attention)}</span>` : '';
        html += `<div class="agenda-row">
          <span class="ag-time">${escapeHtml([b.start, b.end].filter(Boolean).join('-'))}</span>
          <span class="ag-dot" style="background:${catColor(b.category)}"></span>
          <span class="ag-title">${escapeHtml(b.title)}${att}</span>
        </div>`;
      }
      html += '</div>';
    }

    // What matters (must-do), loggable. The description (why + tactic) shows up when the item is opened.
    if (must.length) {
      html += sectionLabel('What matters');
      html += '<ol class="item-list">';
      for (const m of must) {
        const d = daysUntil(m.deadline);
        const urgency = (m.deadline && d != null && d <= 1) ? 'urgent' : (m.deadline && d != null && d <= 3) ? 'soon' : '';
        const when = m.deadline ? (d < 0 ? `was due ${m.deadline}` : d === 0 ? 'due today' : d === 1 ? 'due tomorrow' : `due ${m.deadline}`) : '';
        const can = !!m.task_id;
        const exp = can && state.expanded === m.task_id;
        const attrs = can ? ` data-task-id="${escapeHtml(m.task_id)}" tabindex="0" role="button" aria-expanded="${exp}"` : '';
        const descHtml = `${m.why ? `<p class="item-why">${escapeHtml(m.why)}</p>` : ''}${m.tactical ? `<p class="item-tactic">${escapeHtml(m.tactical)}</p>` : ''}`;
        const body = can ? (exp ? `<div class="item-desc">${descHtml}</div>${renderLogForm(m.task_id, entries[m.task_id])}` : '') : descHtml;
        html += `<li class="item-card${can ? ' loggable' : ''}"${attrs}>
          <div class="item-row">
            <span class="item-title">${escapeHtml(m.title)}</span>
            ${when ? `<span class="item-when ${urgency}">${escapeHtml(when)}</span>` : ''}
            ${can ? loggedBadge(m.task_id) : ''}
            ${can ? `<span class="item-toggle" aria-hidden="true">${exp ? '−' : '+'}</span>` : ''}
          </div>
          ${body}
        </li>`;
      }
      html += '</ol>';
    }

    // In parallel (the lanes), loggable
    if (lanes.length) {
      html += sectionLabel('In parallel');
      html += '<ul class="par-list">';
      for (const c of lanes) {
        const laneColor = LANE_COLORS[slug(c.lane)] || 'var(--text-mut)';
        const exp = c.task_id && state.expanded === c.task_id;
        const attrs = c.task_id ? ` data-task-id="${escapeHtml(c.task_id)}" tabindex="0" role="button" aria-expanded="${exp}"` : '';
        const can = !!c.task_id;
        const conc = c.concurrent_with ? `alongside ${escapeHtml(titleByBlockId[c.concurrent_with] || c.concurrent_with)}` : '';
        const noteHtml = (c.note || conc) ? `<p class="par-note">${escapeHtml(c.note || '')}${c.note && conc ? ' · ' : ''}${conc}</p>` : '';
        const body = can ? (exp ? `<div class="item-desc">${noteHtml}</div>${renderLogForm(c.task_id, entries[c.task_id])}` : '') : noteHtml;
        html += `<li class="par-item${can ? ' loggable' : ''}"${attrs}>
          <div class="par-row">
            <span class="par-lane" style="color:${laneColor}">${escapeHtml(c.lane || '')}</span>
            <span class="par-title">${escapeHtml(c.title)}</span>
            ${can ? loggedBadge(c.task_id) : ''}
            ${can ? `<span class="item-toggle" aria-hidden="true">${exp ? '−' : '+'}</span>` : ''}
          </div>
          ${body}
        </li>`;
      }
      html += '</ul>';
    }

    // Watch out for (the alerts): a plain dot by severity
    if (alerts.length) {
      html += sectionLabel('Watch out for');
      html += '<ul class="watch-list">';
      for (const a of alerts) {
        html += `<li class="watch-item"><span class="watch-dot watch--${slug(a.kind)}"></span><span><span class="watch-kind">${escapeHtml(a.kind || '')}</span>${escapeHtml(a.text)}</span></li>`;
      }
      html += '</ul>';
    }

    // Coming up
    if (upcoming.length) {
      html += sectionLabel('Coming up');
      html += '<ul class="upcoming-list">';
      for (const x of upcoming) html += `<li><span class="upcoming-when">${escapeHtml(x.date)}</span><span>${escapeHtml(x.text)}</span></li>`;
      html += '</ul>';
    }

    // Footnotes: the remaining recommendations, what was deferred, calibration, summary of the log
    const restRecs = recs.slice(1);
    const deferred = p.deferred || [];
    const cal = p.calibration_notes || [];
    const log = state.log || { entries: [] };
    const footnotes = [];
    restRecs.forEach((r) => footnotes.push(escapeHtml(r)));
    deferred.forEach((d) => footnotes.push(`<strong>${escapeHtml(d.title)}</strong> → ${escapeHtml(d.moved_to)} · ${escapeHtml(d.reason || '')}`));
    if (log.entries.length > 0) {
      const actualMin = log.entries.reduce((s, e) => s + (Number(e.time_spent_min) || 0), 0);
      const done = log.entries.filter((e) => e.status === 'done').length;
      footnotes.push(`Logged today: <strong>${actualMin}min</strong> in ${log.entries.length} ${log.entries.length === 1 ? 'entry' : 'entries'} · ${done} done`);
    }
    cal.forEach((c) => footnotes.push(escapeHtml(c)));
    if (footnotes.length) {
      html += sectionLabel('Notes');
      html += '<ul class="notes-list">';
      footnotes.forEach((n) => (html += `<li>${n}</li>`));
      html += '</ul>';
    }

    el.innerHTML = html;
  }

  // logging form embedded in cards with a task_id (reuses POST /api/log through the global submit handler)
  function renderLogForm(taskId, entry) {
    const e = entry || {};
    const min = e.time_spent_min == null ? NaN : Number(e.time_spent_min);
    const status = String(e.status || 'done');
    return `
      <div class="tl-detail">
        <form class="tl-form" data-task-id="${escapeHtml(taskId)}" onsubmit="return false">
          <label>actual time: <input type="number" name="time_spent_min" min="0" step="5" value="${Number.isFinite(min) ? min : ''}" placeholder="min" /></label>
          <label>status:
            <select name="status">
              ${[...new Set(['done', 'partial', 'deferred', 'skipped', status])]
                .map((s) => `<option value="${escapeHtml(s)}" ${s === status ? 'selected' : ''}>${escapeHtml(s)}</option>`).join('')}
            </select>
          </label>
          <textarea name="notes" placeholder="notes (optional)">\n${escapeHtml(e.notes || '')}</textarea>
          <button data-action="save">save</button>
        </form>
      </div>
    `;
  }

  // badge with the actual minutes + status for a card with a task_id
  function loggedBadge(taskId) {
    const e = entryByTaskId()[taskId];
    if (!e || !(Number(e.time_spent_min) > 0)) return '';
    const cls = e.status === 'done' ? 'done' : 'logged';
    return `<span class="badge ${cls}">${e.time_spent_min}min · ${escapeHtml(e.status)}</span>`;
  }

  const LANE_COLORS = {
    commitment: '#06b6d4', urgent: '#10b981', closing: '#f59e0b',
    work: '#10b981', study: '#3b82f6', research: '#10b981',
  };
  function slug(s) { return String(s || '').toLowerCase().trim().replace(/[^a-z0-9]+/g, '-'); }

  // (each section is now rendered in renderBrief, in the one-column editorial format)

  // expand/collapse the logging form when clicking (or Enter/Space on) a card with a task_id
  function toggleCard(card) {
    if (state.logError || state.saving || !discardChanges()) return; // without knowing what is logged, nothing gets added
    const taskId = card.dataset.taskId;
    state.expanded = state.expanded === taskId ? null : taskId;
    render();
  }
  // a click that started in the form (selecting text and releasing outside) does not toggle either
  let startedInForm = false;
  document.addEventListener('pointerdown', (ev) => { startedInForm = !!ev.target.closest('.tl-form'); });
  document.addEventListener('click', (ev) => {
    if (ev.target.closest('.tl-form') || startedInForm) return; // clicks inside the form do not toggle
    const card = ev.target.closest('.loggable[data-task-id]');
    if (card) toggleCard(card);
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key !== 'Enter' && ev.key !== ' ') return;
    if (ev.target.closest('.tl-form')) return;
    const card = ev.target.closest('.loggable[data-task-id]');
    if (!card) return;
    ev.preventDefault();
    toggleCard(card);
  });

  // navigation
  function navigatePrev() {
    const all = [...new Set([...state.dates.plans, ...state.dates.logs])].sort();
    const before = all.filter((d) => d < state.target);
    const target = before.length ? before[before.length - 1] : shiftDate(state.target, -1);
    loadDay(target);
  }
  function navigateNext() {
    const all = [...new Set([...state.dates.plans, ...state.dates.logs])].sort();
    const after = all.filter((d) => d > state.target);
    const target = after.length ? after[0] : shiftDate(state.target, 1);
    loadDay(target);
  }

  // form submit
  document.addEventListener('click', async (ev) => {
    const btn = ev.target.closest('button[data-action=save]');
    if (!btn || state.saving) return;
    const form = btn.closest('form');
    const taskId = form.dataset.taskId;
    // Only what changed from what the form was showing is sent: the log may have grown
    // some other way (the chat) since the page loaded.
    const date = state.currentDate;
    const cur = entryByTaskId()[taskId];
    const { time_spent_min: time, status, notes } = form.elements;
    if (time.validity.badInput) return time.reportValidity();
    // the input shows the TOTAL; empty means "I did not touch it"
    const delta = time.value === '' ? 0 : Math.max(0, Number(time.value)) - (Number(time.defaultValue) || 0);

    const timestamp = `${nowBA()}-03:00`;
    state.saving = true;
    setBusy(true);
    btn.disabled = true;
    btn.textContent = 'saving…';
    try {
      const res = await fetch(`/api/log/${date}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          task_id: taskId,
          time_spent_min: delta,
          status: status.value !== (cur ? cur.status : 'done') ? status.value : undefined,
          ...(notes.value !== notes.defaultValue && { notes: notes.value, notes_base: String(cur?.notes || '') }),
          timestamp,
        }),
      });
      const log = await res.json();
      if (!res.ok) throw new Error(log.error || res.status);
      state.log = log;
      render();
    } catch (e) {
      // If the response was cut off but it did get saved, retrying would add it twice.
      const log = await api(`/api/log/${date}`).then((x) => x.data, () => null);
      const saved = log?.entries.find((x) => x.task_id === taskId);
      if (saved?.timestamp === timestamp && timestamp !== cur?.timestamp) {
        state.log = log;
        render();
      } else {
        alert(log ? `Not saved: ${e.message}` : `It may or may not have been saved (${e.message}). Check before you retry.`);
      }
    } finally {
      state.saving = false;
      setBusy(false);
      btn.disabled = false;
      btn.textContent = 'save';
      if (btn.isConnected) btn.focus();
    }
  });

  function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function hexToRgba(hex, a) {
    const m = hex.match(/^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i);
    if (!m) return `rgba(100,116,139,${a})`;
    return `rgba(${parseInt(m[1], 16)}, ${parseInt(m[2], 16)}, ${parseInt(m[3], 16)}, ${a})`;
  }

  // wire up
  document.getElementById('btn-prev').addEventListener('click', navigatePrev);
  document.getElementById('btn-next').addEventListener('click', navigateNext);
  document.getElementById('btn-today').addEventListener('click', () => loadDay(todayISO()));
  // Typing a date fires one change per digit: with unsaved changes, wait until it is finished.
  let dateTimer;
  document.getElementById('date-picker').addEventListener('change', ({ target }) => {
    clearTimeout(dateTimer);
    dateTimer = setTimeout(() => target.value && loadDay(target.value), hasChanges() ? 800 : 0);
  });
  document.getElementById('date-picker').addEventListener('blur', ({ target }) => { target.value ||= state.currentDate; });
  document.getElementById('btn-day').addEventListener('click', () => switchView('day'));
  document.getElementById('btn-projects').addEventListener('click', () => switchView('projects'));
  document.getElementById('btn-stats').addEventListener('click', () => switchView('stats'));

  function switchView(name) {
    for (const v of ['day', 'projects', 'stats']) {
      document.getElementById(`view-${v}`).hidden = name !== v;
      document.getElementById(`btn-${v}`).classList.toggle('active', name === v);
    }
    if (name === 'projects' && window.loadProjects) window.loadProjects();
    if (name === 'stats' && window.loadStats) window.loadStats();
  }

  // exposed for stats.js
  window.viewerSwitchToDay = () => switchView('day');

  // init
  loadDates().then(() => loadDay(todayISO())).catch((e) => {
    document.getElementById('brief').innerHTML = `<div class="error">error: ${escapeHtml(e.message)}<br>Is the server running? (node viewer/serve.js)</div>`;
  });
})();
