// second-brain-system: shared logging logic.
// The only source of truth for the upsert and for regenerating the log's .md.
// Used by viewer/serve.js (endpoint POST /api/log) and by the `logger` skill.
// The `logger` skill describes THIS same logic in prose: if you change something here,
// update .claude/skills/logger/SKILL.md so they stay in sync.
const { normalizePlan } = require('./plan');

// The viewer edits the whole note: it sends `notes` already edited and `notes_base`, the one the form was showing.
// What was added to the log after the page loaded is kept; if someone else rewrote it, both stay.
function mergeNotes(cur, notes, base) {
  const join = (...parts) => parts.filter(Boolean).join('\n');
  if (base === undefined) return join(cur, notes);
  if (cur === base || cur === notes) return notes;
  if (base === '') return join(notes, cur);
  if (cur.startsWith(`${base}\n`)) return join(notes, cur.slice(base.length + 1));
  const lines = new Set(cur.split('\n'));
  return join(cur, notes.split('\n').filter((l) => !l.trim() || !lines.has(l)).join('\n'));
}

// upsert key=task_id. time_spent_min is ADDED, status takes the last one, notes concatenate, timestamp is the last one.
function upsertEntry(log, entry) {
  const idx = log.entries.findIndex((e) => e.task_id === entry.task_id);
  const ts = entry.timestamp || new Date().toISOString();
  if (idx === -1) {
    log.entries.push({
      task_id: entry.task_id,
      time_spent_min: Math.max(0, Number(entry.time_spent_min) || 0),
      status: entry.status || 'done',
      notes: entry.notes || '',
      timestamp: ts,
    });
  } else {
    const cur = log.entries[idx];
    const min = Number(entry.time_spent_min) || 0;
    if (min || cur.time_spent_min == null) cur.time_spent_min = Math.max(0, (Number(cur.time_spent_min) || 0) + min);
    cur.status = entry.status || cur.status;
    if (entry.notes !== undefined) cur.notes = mergeNotes(String(cur.notes || ''), String(entry.notes || ''), entry.notes_base);
    cur.timestamp = ts;
  }
  return log;
}

// NOTE: this render must stay byte-identical to the one the `logger` skill describes
// (both regenerate log/*.md from the JSON, which is the source of truth).
function regenLogMd(log, rawPlan) {
  const plan = normalizePlan(rawPlan); // the skill passes the plan as the file has it
  const titleByTaskId = {};
  const moduleByTaskId = {};
  if (plan && Array.isArray(plan.blocks)) {
    for (const b of plan.blocks) {
      if (b.task_id) titleByTaskId[b.task_id] = b.title;
      if (b.task_id && b.module) moduleByTaskId[b.task_id] = b.module;
    }
  }
  // Board (Feature 2): the task_id/title/module can also come from must_dos/lanes.
  for (const arr of [plan && plan.must_dos, plan && plan.lanes]) {
    if (!Array.isArray(arr)) continue;
    for (const it of arr) {
      if (it.task_id && it.title) titleByTaskId[it.task_id] = titleByTaskId[it.task_id] || it.title;
      if (it.task_id && it.module) moduleByTaskId[it.task_id] = moduleByTaskId[it.task_id] || it.module;
    }
  }
  // Frontmatter: marks the "date" layer for the filters/colors of Obsidian's graph.
  const lines = ['---', 'kind: log', 'layer: date', '---', `# Log ${log.date}`, ''];
  let total = 0;
  const counts = { done: 0, partial: 0, deferred: 0, skipped: 0 };
  const modules = []; // unique, in order of appearance
  for (const e of log.entries) {
    const title = titleByTaskId[e.task_id] || '(not in plan)';
    const t = (e.timestamp || '').slice(11, 16);
    lines.push(`## ${e.task_id} — ${title}`);
    lines.push(`- ${t} · ${e.status} · ${e.time_spent_min}min`);
    if (e.notes) lines.push(`- ${String(e.notes).replace(/\n/g, ' / ')}`);
    lines.push('');
    total += Number(e.time_spent_min) || 0;
    counts[e.status] = (counts[e.status] || 0) + 1;
    const mod = moduleByTaskId[e.task_id];
    if (mod && !modules.includes(mod)) modules.push(mod);
  }
  lines.push('---');
  lines.push(
    `**Summary**: ${total}min logged · ${counts.done || 0} done · ${counts.partial || 0} partial · ${counts.deferred || 0} deferred · ${counts.skipped || 0} skipped`
  );
  // Modules footer: links the day's note to the knowledge layer of the graph (day → module).
  if (modules.length) {
    lines.push('');
    lines.push(`**Modules:** ${modules.map((m) => `[[${m}]]`).join(' · ')}`);
  }
  return lines.join('\n');
}

module.exports = { upsertEntry, regenLogMd };
