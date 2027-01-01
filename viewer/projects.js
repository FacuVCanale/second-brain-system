// second-brain-system: the projects view, with the milestones of state/tasks.md (read-only)
(() => {
  const OLD_WAIT_DAYS = 14; // docs/PROJECTS.md: a longer wait is an alert

  function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  const daysSince = (iso) => Math.floor((Date.now() - new Date(iso + 'T00:00:00-03:00')) / 86400000);

  function waitingHtml(w) {
    const old = w.since && daysSince(w.since) > OLD_WAIT_DAYS;
    const since = w.since ? `since ${w.since}` : 'since: unknown';
    return `<span class="ms-waiting${old ? ' old' : ''}">waiting on ${escapeHtml(w.who)}${w.what ? ` (${escapeHtml(w.what)})` : ''} · ${escapeHtml(since)}</span>`;
  }

  function taskHtml(t) {
    const details = [];
    if (t.due) details.push(`due ${t.due}`);
    if (t.est) details.push(`est ${t.est}`);
    if (t.depends.length) details.push(`depends: ${t.depends.join(', ')}`);
    if (t.depends_text) details.push(`depends: ${t.depends_text}`);
    details.push(...t.notes);
    return `<li${t.done ? ' class="done"' : ''}>${escapeHtml(t.title)}
      ${t.waiting ? `<div class="ms-line">${waitingHtml(t.waiting)}</div>` : ''}
      ${details.length ? `<div class="ms-line">${escapeHtml(details.join(' · '))}</div>` : ''}
      ${t.subitems.length ? `<ul class="ms-sub">${t.subitems.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ul>` : ''}
    </li>`;
  }

  function milestoneHtml(ms) {
    const closing = ms.closes_when
      ? `<p class="ms-line"><b>Closes when</b> ${escapeHtml(ms.closes_when)}</p>`
      : '<p class="ms-line missing">No closing condition</p>';
    const status = ms.waiting
      ? `<p class="ms-line">${waitingHtml(ms.waiting)}</p>`
      : ms.status && ms.status !== 'active' ? `<p class="ms-line">${escapeHtml(ms.status)}</p>` : '';
    return `<details class="ms-item" data-ms="${escapeHtml(ms.id)}">
      <summary>
        <div class="item-row">
          <span class="ms-title">${escapeHtml(ms.name)}</span>
          <span class="item-when">${escapeHtml([ms.priority, ms.due && `due ${ms.due}`].filter(Boolean).join(' · '))}</span>
          <span class="item-toggle" aria-hidden="true"></span>
        </div>
        ${closing}${status}
      </summary>
      ${ms.next ? `<p class="ms-line"><b>Next</b> ${escapeHtml(ms.next)}</p>` : ''}
      ${ms.notes.map((n) => `<p class="ms-line">${escapeHtml(n)}</p>`).join('')}
      ${ms.tasks.length ? `<ul class="ms-tasks">${ms.tasks.map(taskHtml).join('')}</ul>` : '<p class="ms-line missing">No open tasks</p>'}
    </details>`;
  }

  async function loadProjects() {
    const el = document.getElementById('projects');
    const head = '<div class="brief-head"><p class="brief-kicker">projects</p><h1 class="brief-date">Milestones</h1></div>';
    try {
      const res = await fetch('/api/tasks');
      if (res.status === 404) { el.innerHTML = head + '<p class="brief-lead">There is no <code>state/tasks.md</code>.</p>'; return; }
      if (!res.ok) throw new Error(`/api/tasks: ${res.status}`);
      const data = await res.json();
      let html = head;
      for (const p of data.projects) {
        if (!p.milestones.length) continue;
        html += `<h2 class="brief-section">${escapeHtml(p.name)}</h2>${p.milestones.map(milestoneHtml).join('')}`;
      }
      if (data.unsorted.length) {
        html += `<h2 class="brief-section">Unsorted</h2><ul class="notes-list">${data.unsorted.map((b) => `<li>${escapeHtml(b)}</li>`).join('')}</ul>`;
      }
      el.innerHTML = html;
    } catch (e) {
      el.innerHTML = `${head}<div class="error">error: ${escapeHtml(e.message)}</div>`;
    }
  }

  window.loadProjects = loadProjects;
})();
