// cc-life-planner — vista de proyectos: los milestones de state/tasks.md (sólo lectura)
(() => {
  const ESPERA_VIEJA_DIAS = 14; // docs/PROYECTOS.md: una espera más larga es una alerta

  function escapeHtml(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  const diasDesde = (iso) => Math.floor((Date.now() - new Date(iso + 'T00:00:00-03:00')) / 86400000);

  function esperaHtml(e) {
    const vieja = e.desde && diasDesde(e.desde) > ESPERA_VIEJA_DIAS;
    const desde = e.desde ? `desde ${e.desde}` : 'desde: sin dato';
    return `<span class="ms-espera${vieja ? ' vieja' : ''}">esperando a ${escapeHtml(e.quien)}${e.que ? ` (${escapeHtml(e.que)})` : ''} · ${escapeHtml(desde)}</span>`.replace('esperando a el ', 'esperando al ');
  }

  function taskHtml(t) {
    const datos = [];
    if (t.vence) datos.push(`vence ${t.vence}`);
    if (t.est) datos.push(`est ${t.est}`);
    if (t.depende.length) datos.push(`depende: ${t.depende.join(', ')}`);
    if (t.depende_texto) datos.push(`depende: ${t.depende_texto}`);
    datos.push(...t.notas);
    return `<li${t.done ? ' class="hecha"' : ''}>${escapeHtml(t.title)}
      ${t.espera ? `<div class="ms-line">${esperaHtml(t.espera)}</div>` : ''}
      ${datos.length ? `<div class="ms-line">${escapeHtml(datos.join(' · '))}</div>` : ''}
      ${t.subitems.length ? `<ul class="ms-sub">${t.subitems.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ul>` : ''}
    </li>`;
  }

  function milestoneHtml(ms) {
    const cierre = ms.cierra_cuando
      ? `<p class="ms-line"><b>Cierra cuando</b> ${escapeHtml(ms.cierra_cuando)}</p>`
      : '<p class="ms-line falta">Sin condición de cierre</p>';
    const estado = ms.espera
      ? `<p class="ms-line">${esperaHtml(ms.espera)}</p>`
      : ms.estado && ms.estado !== 'activo' ? `<p class="ms-line">${escapeHtml(ms.estado)}</p>` : '';
    return `<details class="ms-item" data-ms="${escapeHtml(ms.id)}">
      <summary>
        <div class="lo-row">
          <span class="ms-title">${escapeHtml(ms.name)}</span>
          <span class="lo-when">${escapeHtml([ms.prioridad, ms.vence && `vence ${ms.vence}`].filter(Boolean).join(' · '))}</span>
          <span class="lo-toggle" aria-hidden="true"></span>
        </div>
        ${cierre}${estado}
      </summary>
      ${ms.proxima ? `<p class="ms-line"><b>Próxima</b> ${escapeHtml(ms.proxima)}</p>` : ''}
      ${ms.notas.map((n) => `<p class="ms-line">${escapeHtml(n)}</p>`).join('')}
      ${ms.tasks.length ? `<ul class="ms-tasks">${ms.tasks.map(taskHtml).join('')}</ul>` : '<p class="ms-line falta">Sin tareas abiertas</p>'}
    </details>`;
  }

  async function loadProjects() {
    const el = document.getElementById('projects');
    const head = '<div class="brief-head"><p class="brief-kicker">proyectos</p><h1 class="brief-date">Milestones</h1></div>';
    try {
      const res = await fetch('/api/tasks');
      if (res.status === 404) { el.innerHTML = head + '<p class="brief-lead">No hay <code>state/tasks.md</code>.</p>'; return; }
      if (!res.ok) throw new Error(`/api/tasks: ${res.status}`);
      const data = await res.json();
      let html = head;
      for (const p of data.projects) {
        if (!p.milestones.length) continue;
        html += `<h2 class="brief-section">${escapeHtml(p.name)}</h2>${p.milestones.map(milestoneHtml).join('')}`;
      }
      if (data.bandeja.length) {
        html += `<h2 class="brief-section">Bandeja</h2><ul class="notas-list">${data.bandeja.map((b) => `<li>${escapeHtml(b)}</li>`).join('')}</ul>`;
      }
      el.innerHTML = html;
    } catch (e) {
      el.innerHTML = `${head}<div class="error">error: ${escapeHtml(e.message)}</div>`;
    }
  }

  window.loadProjects = loadProjects;
})();
