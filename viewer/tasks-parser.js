// tasks-parser.js: reads state/tasks.md (format in docs/PROJECTS.md). Pure function, read-only.
//
// Reads the field names in English or in any of the words vocabulary.json accepts, and always returns the English ones.
//
// Tolerates the previous format: a milestone without `closes when:` returns closes_when null, and the
// free lines under the milestone stay in `notes`.
//
// CLI:  node viewer/tasks-parser.js <path to tasks.md>   -> JSON
'use strict';
const { alt, canon } = require('./vocabulary');

const ID_RE = /\(id:\s*([^)\s]+)\s*\)/;
const word = (...names) => alt('tasks', ...names);
const WAITING_RE = new RegExp(`^${word('waiting on')}\\s+(.+)$`);
const SINCE_RE = new RegExp(`\\s${word('since')}\\s+(\\d{4}-\\d{2}-\\d{2})`);
const SINCE_UNKNOWN_RE = new RegExp(`\\s${word('since')}:?\\s+${word('unknown')}.*$`);
const DUE_RE = new RegExp(`^${word('due')}:?\\s+(\\S+)$`);
const EST_RE = new RegExp(`^${word('est')}:?\\s+(.+)$`);
const DEPENDS_RE = new RegExp(`^${word('depends')}:\\s*(.+)$`);
const META_RE = new RegExp(`^(${word('priority', 'status', 'due', 'note')}):\\s*(.*)$`);
const PRIORITY_LINE_RE = new RegExp(`^${word('priority')}:`);
const CLOSES_RE = new RegExp(`^${word('closes when')}:\\s*(.+)$`);
const NEXT_RE = new RegExp(`^${word('next')}:\\s*(.+)$`);
const STATUS_SINCE_RE = new RegExp(`(\\s)${word('since')}(:?\\s+)(\\d{4}-\\d{2}-\\d{2}|${word('unknown')})`);

// The known word a value starts with goes to English; what follows is the user's: `activo; con Ana` → `active; con Ana`.
function canonStart(value, ...names) {
  return value && value.replace(new RegExp(`^${word(...names)}(?![\\p{L}\\p{N}])`, 'u'), (w) => canon('tasks', w));
}
function canonStatus(value) {
  const status = canonStart(value, 'active', 'paused', 'closed', 'waiting on');
  if (!parseWaiting(status)) return status;
  return status.replace(STATUS_SINCE_RE, (m, space, sep, when) => `${space}since${sep}${canon('tasks', when)}`);
}

// `waiting on <who> (<what>) since YYYY-MM-DD`. Whatever follows the date is not part of the wait.
function parseWaiting(text) {
  const m = String(text || '').match(WAITING_RE);
  if (!m) return null;
  const rest = m[1];
  const since = rest.match(SINCE_RE);
  const body = (since ? rest.slice(0, since.index) : rest.replace(SINCE_UNKNOWN_RE, '')).trim();
  const paren = body.match(/^(.*?)\s*\((.*)\)$/);
  return { who: paren ? paren[1] : body, what: paren ? paren[2] : null, since: since ? since[1] : null };
}

function parseTask(line) {
  const m = line.match(/^- \[([ xX])\]\s+(.*)$/);
  if (!m) return null;
  const idm = m[2].match(ID_RE);
  const task = {
    id: idm ? idm[1] : null, title: '', done: m[1] !== ' ',
    waiting: null, due: null, est: null, depends: [], depends_text: null, notes: [], subitems: [],
  };
  // The title goes before the id; the fields, before or after.
  const split = (s) => s.split(/(?:^|\s+)—\s+/).map((x) => x.trim()).filter(Boolean);
  const before = split(idm ? m[2].slice(0, idm.index) : m[2]);
  const after = split(idm ? m[2].slice(idm.index + idm[0].length) : '');
  const title = [];
  [...before, ...after].forEach((p, i) => {
    let f;
    if ((f = parseWaiting(p))) task.waiting = f;
    else if ((f = p.match(DUE_RE))) task.due = f[1];
    else if ((f = p.match(EST_RE))) task.est = f[1];
    else if ((f = p.match(DEPENDS_RE))) {
      const ids = f[1].split(',').map((s) => s.trim()).filter(Boolean);
      if (ids.every((s) => /^[a-z0-9][a-z0-9-]*$/.test(s))) task.depends = ids;
      else task.depends_text = f[1];                        // old format: a person or something external
    } else if (i < before.length) title.push(p);            // a title can have a dash of its own
    else task.notes.push(p);
  });
  task.title = title.join(' — ');
  return task;
}

// `priority: … · status: … · due: … · note: [[slug]]`
function parseMeta(line) {
  const out = {};
  let key = null;
  for (const part of line.split(/\s+·\s+/)) {
    const m = part.match(META_RE);
    if (m) { key = canon('tasks', m[1]); out[key] = m[2].trim(); }
    else if (key) out[key] += ` · ${part}`;                 // a `·` inside a value
  }
  const clean = (v) => (!v || v === '—' ? null : v);
  return {
    priority: canonStart(clean(out.priority), 'must', 'should', 'could'),
    status: canonStatus(clean(out.status)), due: clean(out.due),
    note: clean((out.note || '').replace(/^\[\[|\]\]$/g, '')),
  };
}

function parseTasks(md) {
  const projects = [];
  const unsorted = [];
  let project = null, ms = null, task = null, inUnsorted = false;
  for (const raw of String(md).split(/\r?\n/)) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^## (.+)$/))) {
      ms = task = null;
      inUnsorted = canon('tasks', m[1].trim()) === 'Unsorted';
      project = inUnsorted ? null : { name: m[1].trim(), milestones: [] };
      if (project) projects.push(project);
    } else if (inUnsorted) {
      if ((m = line.match(/^- (.+)$/)) && canon('tasks', m[1]) !== '_empty_') unsorted.push(m[1]);
    } else if (project && (m = line.match(/^### (.+)$/))) {
      const idm = m[1].match(ID_RE);
      ms = {
        id: idm ? idm[1] : null, name: m[1].replace(ID_RE, '').trim(),
        priority: null, status: null, due: null, note: null, waiting: null,
        closes_when: null, next: null, notes: [], tasks: [],
      };
      task = null;
      project.milestones.push(ms);
    } else if (ms && line) {
      const t = parseTask(line);
      if (t) ms.tasks.push((task = t));
      else if (task && (m = line.match(/^\s+- (.+)$/))) task.subitems.push(m[1]);
      else if (PRIORITY_LINE_RE.test(line)) { Object.assign(ms, parseMeta(line)); ms.waiting = parseWaiting(ms.status); }
      else if ((m = line.match(CLOSES_RE))) ms.closes_when = m[1];
      else if ((m = line.match(NEXT_RE))) ms.next = m[1];
      else ms.notes.push(line);
    }
  }
  return { projects, unsorted };
}

module.exports = { parseTasks, parseTask, parseWaiting };

if (require.main === module) {
  console.log(JSON.stringify(parseTasks(require('fs').readFileSync(process.argv[2], 'utf8')), null, 2));
}
