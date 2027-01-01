// second-brain-system: the stats view
(() => {
  function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  function pctClass(pct) {
    const a = Math.abs(pct);
    if (a <= 20) return 'good';
    if (a <= 50) return 'warn';
    return 'bad';
  }

  const toH = (m) => `${Math.round((m / 60) * 10) / 10}h`;

  function rowReal(name, real, max, meta) {
    return `
      <div class="stats-row">
        <div class="name">${escapeHtml(name)}</div>
        <div class="bar" title="${real}min"><div class="actual" style="width:${(real / Math.max(max, 1)) * 100}%;height:100%"></div></div>
        <div class="pct">${toH(real)}</div>
        <div class="meta">${escapeHtml(meta || '')}</div>
      </div>
    `;
  }

  function factorRow(f) {
    // >1 = slower than estimated (research); <1 = faster (agentic dev)
    const cls = f.factor >= 1.5 ? 'bad' : f.factor >= 1.2 ? 'warn' : f.factor <= 0.8 ? 'good' : '';
    return `
      <div class="stats-row">
        <div class="name">${escapeHtml(f.category)}</div>
        <div class="bar" title="estimated ${f.estimated_min}min · actual ${f.actual_min}min"><div class="actual" style="width:${Math.min((f.factor / 4) * 100, 100)}%;height:100%"></div></div>
        <div class="pct ${cls}">${f.factor}×</div>
        <div class="meta">${toH(f.estimated_min)} → ${toH(f.actual_min)}</div>
      </div>
    `;
  }

  async function loadStats() {
    const days = Number(document.getElementById('stats-window').value) || 30;
    const container = document.getElementById('stats-content');
    container.innerHTML = '<div style="color:var(--text-dim)">loading…</div>';
    try {
      const res = await fetch(`/api/stats?days=${days}`);
      const s = await res.json();
      if (!res.ok) throw new Error(s.error || res.status);
      render(s);
    } catch (e) {
      container.innerHTML = `<div class="error">error: ${escapeHtml(e.message)}</div>`;
    }
  }

  function render(s) {
    let html = '';

    // cards: all ACTUAL time (from the log), no made-up "planned"
    html += '<div class="stats-totals">';
    html += card('days with data', `${s.days_with_data} / ${s.window_days}`, '');
    html += card('actual time', toH(s.total_real_min), `${s.total_real_min}min logged`);
    html += card('average / day', s.days_with_data ? toH(Math.round(s.total_real_min / s.days_with_data)) : '0h', 'every day with data');
    html += card('average / workday', s.workday_days ? toH(Math.round(s.workday_real_min / s.workday_days)) : '0h', `Mon-Fri · ${s.workday_days} ${s.workday_days === 1 ? 'day' : 'days'}`);
    html += card('done entries', `${s.done_entries}`, 'things closed');
    html += '</div>';

    // actual time by category
    const maxCat = Math.max(...s.by_category.map((c) => c.real_min), 1);
    html += '<div class="stats-table"><h2>actual time by category</h2>';
    if (s.by_category.length === 0) html += '<div style="color:var(--text-dim)">no data</div>';
    for (const c of s.by_category) html += rowReal(c.category, c.real_min, maxCat, `${c.share_pct}%`);
    html += '</div>';

    // actual time by weekday
    const maxDay = Math.max(...s.by_weekday.map((w) => w.real_min), 1);
    html += '<div class="stats-table"><h2>actual time by weekday</h2>';
    if (s.by_weekday.length === 0) html += '<div style="color:var(--text-dim)">no data</div>';
    for (const w of s.by_weekday) html += rowReal(w.weekday, w.real_min, maxDay, `${w.days_with_data}d · ~${toH(w.avg_min)}/d`);
    html += '</div>';

    // BIMODAL optimism factor (by category, where there was an estimate)
    html += '<div class="stats-table"><h2>optimism factor by category</h2>';
    if (!s.factor_by_category || s.factor_by_category.length === 0) {
      html += '<div style="color:var(--text-dim);font-size:13px">No recent estimates to work it out from (the board does not estimate hours).</div>';
    } else {
      for (const f of s.factor_by_category) html += factorRow(f);
    }
    html += '</div>';

    html += '<div class="stats-rec">';
    html += `<strong>The factor is bimodal, not a single number.</strong> Work you have done before tends to finish sooner than estimated and new work expands, so one averaged factor misleads. It is not applied to the plan on its own: your guide is <code>## Calibration</code> in <code>state/context.md</code>. Here you see it by category, worked out only from days that had an estimate.`;
    html += '</div>';

    document.getElementById('stats-content').innerHTML = html;
  }

  function card(label, value, sub, cls) {
    return `<div class="stat-card"><div class="label">${label}</div><div class="value ${cls || ''}">${value}</div><div class="sub">${sub}</div></div>`;
  }

  document.getElementById('stats-window').addEventListener('change', loadStats);
  window.loadStats = loadStats;
})();
