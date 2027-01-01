#!/usr/bin/env node
// second-brain-system viewer server
// Vanilla Node http server. No dependencies.
//
// Endpoints:
//   GET  /                       → index.html
//   GET  /viewer.js | /stats.js | /projects.js | /styles.css   → static files
//   GET  /api/dates              → {plans: [...], logs: [...]}
//   GET  /api/plan/:date         → plans/YYYY-MM-DD.json, with the keys in English (404 if missing)
//   GET  /api/log/:date          → log/YYYY-MM-DD.json   ({entries: []} if missing)
//   POST /api/log/:date          → upsert entry. body: {task_id, time_spent_min, status, notes, notes_base?}
//   GET  /api/stats?days=30      → aggregates
//   GET  /api/tasks              → state/tasks.md parsed (projects, milestones, tasks, unsorted)
//
// Usage: node viewer/serve.js [port]   (default 5173)
// Listens only on this machine, because it has no login. HOST=0.0.0.0 opens it to the network.
// PLANNER_DIR=<path> reads the data (state/, plans/, log/) from another checkout, e.g. from a worktree.

const http = require('http');
const fs = require('fs');
const path = require('path');
const url = require('url');
const { upsertEntry, regenLogMd } = require('./log-utils');
const { normalizePlan } = require('./plan');
const { parseTasks } = require('./tasks-parser');
const { loadCategories, categoryOf } = require('./categories');

const ROOT = path.resolve(process.env.PLANNER_DIR || path.join(__dirname, '..'));
const PLANS = path.join(ROOT, 'plans');
const LOG = path.join(ROOT, 'log');
const TASKS = path.join(ROOT, 'state', 'tasks.md');
const VIEWER = __dirname;
const PORT = Number(process.argv[2] || process.env.PORT || 5173);
const HOST = process.env.HOST || '127.0.0.1';

const STATIC = {
  '/': { file: path.join(VIEWER, 'index.html'), type: 'text/html; charset=utf-8' },
  '/index.html': { file: path.join(VIEWER, 'index.html'), type: 'text/html; charset=utf-8' },
  '/viewer.js': { file: path.join(VIEWER, 'viewer.js'), type: 'application/javascript; charset=utf-8' },
  '/stats.js': { file: path.join(VIEWER, 'stats.js'), type: 'application/javascript; charset=utf-8' },
  '/projects.js': { file: path.join(VIEWER, 'projects.js'), type: 'application/javascript; charset=utf-8' },
  '/styles.css': { file: path.join(VIEWER, 'styles.css'), type: 'text/css; charset=utf-8' },
};

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function send(res, status, body, type = 'application/json; charset=utf-8') {
  res.writeHead(status, { 'Content-Type': type });
  if (Buffer.isBuffer(body) || typeof body === 'string') res.end(body);
  else res.end(JSON.stringify(body));
}

// Another page open in the browser can't read or write the data: not with its own origin,
// and not by pointing its domain at 127.0.0.1.
function isForeign(req) {
  const host = req.headers.host || '';
  const local = /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(host);
  const { origin } = req.headers;
  return (!process.env.HOST && !local) || (origin !== undefined && origin !== `http://${host}`);
}

function readJsonSafe(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    return fallback;
  }
}

// The day's plan with its words in English, whatever the file uses (plan.js). null if it can't be read.
function readPlan(date) {
  return normalizePlan(readJsonSafe(path.join(PLANS, `${date}.json`), null));
}

// null if the file is there and can't be read: that is not the same as a day without a log.
function readLog(file, date) {
  const log = fs.existsSync(file) ? readJsonSafe(file, null) : { date, entries: [] };
  return log && Array.isArray(log.entries) ? log : null;
}

// Writes next to it and renames: if it fails halfway, the file that was there stays whole.
function writeAtomic(file, text) {
  const real = fs.existsSync(file) ? fs.realpathSync(file) : file; // a symlink stays one
  const tmp = `${real}.tmp`;
  try {
    fs.writeFileSync(tmp, text);
    if (fs.existsSync(real)) fs.chmodSync(tmp, fs.statSync(real).mode);
    fs.renameSync(tmp, real);
  } catch (e) {
    fs.rmSync(tmp, { force: true });
    throw e;
  }
}

function listDates(dir) {
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith('.json') && DATE_RE.test(f.slice(0, 10)))
    .map((f) => f.slice(0, 10))
    .sort();
}

function timeStrToMin(t) {
  const [h, m] = t.split(':').map(Number);
  return h * 60 + m;
}

function dowName(iso) {
  const names = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  return names[new Date(iso + 'T12:00:00-03:00').getDay()];
}

function shiftDate(iso, deltaDays) {
  const d = new Date(iso + 'T12:00:00-03:00');
  d.setDate(d.getDate() + deltaDays);
  return d.toISOString().slice(0, 10);
}

function todayISO() {
  return new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10); // Buenos Aires
}

function computeStats(days) {
  const today = todayISO();
  const plans = [];
  const logs = {};
  for (let i = 0; i < days; i++) {
    const date = shiftDate(today, -i);
    const logFile = path.join(LOG, `${date}.json`);
    plans.push(readPlan(date));
    if (fs.existsSync(logFile)) logs[date] = readLog(logFile, date) || { date, entries: [] };
  }

  // index task_id -> {category, module} from every plan in the window
  const meta = {};
  for (const plan of plans) {
    if (!plan) continue;
    for (const b of plan.blocks || []) if (b.task_id) meta[b.task_id] = { category: b.category, module: b.module };
    for (const m of plan.must_dos || []) if (m.task_id && !meta[m.task_id]) meta[m.task_id] = { module: m.module };
    for (const c of plan.lanes || []) if (c.task_id && !meta[c.task_id]) meta[c.task_id] = { module: c.module };
  }
  const cats = loadCategories(path.join(ROOT, 'state', 'config.json'));

  // === ACTUAL time from the log (source of truth), by category and by weekday ===
  const byCategory = {}; // {cat: realMin}
  const byWeekday = {};  // {dow: {real, days:Set}}
  let totalReal = 0;
  let doneEntries = 0;
  for (const date of Object.keys(logs)) {
    const dow = dowName(date);
    if (!byWeekday[dow]) byWeekday[dow] = { real: 0, days: new Set() };
    byWeekday[dow].days.add(date);
    for (const e of logs[date].entries || []) {
      const min = Number(e.time_spent_min) || 0;
      totalReal += min;
      if (e.status === 'done') doneEntries++;
      byWeekday[dow].real += min;
      const cat = categoryOf(cats, meta, e.task_id);
      byCategory[cat] = (byCategory[cat] || 0) + min;
    }
  }

  // === BIMODAL optimism factor: actual/estimated by category, only where there was an estimate ===
  // (the board doesn't estimate hours; this comes from old days with estimated_hours in the blocks)
  const byFactor = {}; // {cat: {est, act}}
  for (const plan of plans) {
    if (!plan) continue;
    const actualByTaskId = {};
    for (const e of (logs[plan.date]?.entries || [])) actualByTaskId[e.task_id] = (actualByTaskId[e.task_id] || 0) + (Number(e.time_spent_min) || 0);
    for (const b of plan.blocks || []) {
      if (!b.task_id || !b.estimated_hours) continue;
      const cat = categoryOf(cats, b.category ? { [b.task_id]: b } : meta, b.task_id);
      if (!byFactor[cat]) byFactor[cat] = { est: 0, act: 0 };
      byFactor[cat].est += b.estimated_hours * 60;
      byFactor[cat].act += actualByTaskId[b.task_id] || 0;
    }
  }

  // average per WORKDAY (Mon-Fri): time on workdays / number of workdays with data
  const WORKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'];
  let workdayReal = 0, workdayDays = 0;
  for (const d of WORKDAYS) if (byWeekday[d]) { workdayReal += byWeekday[d].real; workdayDays += byWeekday[d].days.size; }

  return {
    window_days: days,
    days_with_data: Object.keys(logs).length,
    total_real_min: totalReal,
    workday_real_min: workdayReal,
    workday_days: workdayDays,
    done_entries: doneEntries,
    by_category: Object.entries(byCategory)
      .filter(([, real_min]) => real_min > 0)
      .map(([category, real_min]) => ({ category, real_min, share_pct: totalReal ? round1((real_min / totalReal) * 100) : 0 }))
      .sort((a, b) => b.real_min - a.real_min),
    by_weekday: Object.entries(byWeekday)
      .map(([weekday, v]) => ({ weekday, real_min: v.real, days_with_data: v.days.size, avg_min: v.days.size ? Math.round(v.real / v.days.size) : 0 }))
      .sort((a, b) => weekdayOrder(a.weekday) - weekdayOrder(b.weekday)),
    factor_by_category: Object.entries(byFactor)
      .filter(([, v]) => v.est > 0 && v.act > 0)
      .map(([category, v]) => ({ category, estimated_min: v.est, actual_min: v.act, factor: round2(v.act / v.est) }))
      .sort((a, b) => b.factor - a.factor),
  };
}

function round1(n) { return Math.round(n * 10) / 10; }
function round2(n) { return Math.round(n * 100) / 100; }
function weekdayOrder(name) {
  return ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'].indexOf(name);
}

const server = http.createServer((req, res) => {
  const parsed = url.parse(req.url, true);
  const pathname = parsed.pathname || '/';

  if (isForeign(req)) return send(res, 403, { error: 'request from another origin' });

  // static files
  if (req.method === 'GET' && STATIC[pathname]) {
    const { file, type } = STATIC[pathname];
    if (!fs.existsSync(file)) return send(res, 404, 'not found', 'text/plain');
    return send(res, 200, fs.readFileSync(file), type);
  }

  // /api/dates
  if (req.method === 'GET' && pathname === '/api/dates') {
    // `format` goes up when the pages need something an older server doesn't send: open-viewer.sh restarts that one.
    return send(res, 200, { format: 2, plans: listDates(PLANS), logs: listDates(LOG) });
  }

  // /api/stats
  if (req.method === 'GET' && pathname === '/api/stats') {
    const days = Math.max(1, Math.min(365, Number(parsed.query.days) || 30));
    try {
      return send(res, 200, computeStats(days));
    } catch (e) {
      return send(res, 500, { error: e.message });
    }
  }

  // /api/tasks (read-only)
  if (req.method === 'GET' && pathname === '/api/tasks') {
    if (!fs.existsSync(TASKS)) return send(res, 404, { error: 'there is no state/tasks.md' });
    return send(res, 200, parseTasks(fs.readFileSync(TASKS, 'utf8')));
  }

  // /api/plan/:date
  let m = pathname.match(/^\/api\/plan\/(\d{4}-\d{2}-\d{2})$/);
  if (m && req.method === 'GET') {
    if (!fs.existsSync(path.join(PLANS, `${m[1]}.json`))) return send(res, 404, { error: 'no plan for date', date: m[1] });
    const plan = readPlan(m[1]);
    return plan ? send(res, 200, plan) : send(res, 500, { error: `plans/${m[1]}.json is broken` });
  }

  // /api/log/:date  (GET / POST)
  m = pathname.match(/^\/api\/log\/(\d{4}-\d{2}-\d{2})$/);
  if (m) {
    const date = m[1];
    const file = path.join(LOG, `${date}.json`);
    const mdFile = path.join(LOG, `${date}.md`);

    const broken = { error: `log/${date}.json is broken` };

    if (req.method === 'GET') {
      const log = readLog(file, date);
      return log ? send(res, 200, log) : send(res, 500, broken);
    }

    if (req.method === 'POST') {
      let body = '';
      req.setEncoding('utf8');
      req.on('data', (c) => (body += c));
      req.on('end', () => {
        let entry;
        try {
          entry = JSON.parse(body);
        } catch (e) {
          return send(res, 400, { error: 'invalid json' });
        }
        if (!entry || !entry.task_id) return send(res, 400, { error: 'task_id required' });
        const log = readLog(file, date);
        if (!log) return send(res, 500, broken);
        let md;
        try {
          upsertEntry(log, entry);
          md = regenLogMd(log, readPlan(date));
          fs.mkdirSync(LOG, { recursive: true });
          writeAtomic(file, JSON.stringify(log, null, 2) + '\n');
        } catch (e) {
          return send(res, 500, { error: e.message });
        }
        // The .md is rebuilt whole on every save: if it fails, what was logged is already in the JSON.
        try { writeAtomic(mdFile, md); } catch (e) { console.error(`${mdFile}: ${e.message}`); }
        return send(res, 200, log);
      });
      return;
    }
  }

  return send(res, 404, { error: 'not found', path: pathname });
});

server.listen(PORT, HOST, () => {
  console.log(`second-brain-system viewer at http://localhost:${server.address().port}`);
  console.log(`  ROOT: ${ROOT}`);
});
