#!/usr/bin/env node
// Generates 14 days of fake plans + logs in plans/ and log/.
// Useful to try the viewer and the stats view before you have real data.
//
// Usage: node examples/seed-history.js [days]
//
// The script does not touch state/. It only creates files in plans/ and log/.
// If there are already files for those dates, it overwrites them.

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const PLANS_DIR = path.join(ROOT, 'plans');
const LOG_DIR = path.join(ROOT, 'log');

const DAYS = Number(process.argv[2] || 14);

const CATEGORIES = {
  store:    '#f59e0b',
  kitchen:  '#10b981',
  gym:      '#3b82f6',
  personal: '#a78bfa',
  calendar: '#94a3b8',
  buffer:   '#e5e7eb',
};

const TASK_POOL = [
  { id: 'store-sales-pos',         title: 'Fix the POS that duplicates receipts', category: 'store',    est: 2.0, deadline: '2026-05-12' },
  { id: 'store-inventory-recount', title: 'Recount the screws and bolts',         category: 'store',    est: 2.5, deadline: '2026-05-18' },
  { id: 'store-suppliers-paint',   title: 'Order from the paint supplier',        category: 'store',    est: 0.5, deadline: '2026-05-10' },
  { id: 'kitchen-menu-week',       title: 'Plan the menu for the week',           category: 'kitchen',  est: 1.0, deadline: '2026-05-11' },
  { id: 'kitchen-events-catering', title: 'Quote the catering for a wedding',     category: 'kitchen',  est: 1.5, deadline: '2026-05-20' },
  { id: 'kitchen-orders-produce',  title: 'Order from the greengrocer',           category: 'kitchen',  est: 0.25, deadline: '2026-05-10' },
  { id: 'gym-routine-hypertrophy', title: 'Hypertrophy routine for a client',     category: 'gym',      est: 1.5, deadline: '2026-05-15' },
  { id: 'gym-clients-follow-up',   title: 'Follow up with clients',               category: 'gym',      est: 1.0, deadline: '2026-05-30' },
  { id: 'permit',                  title: 'Renew the municipal permit',           category: 'personal', est: 1.0, deadline: '2026-05-12' },
  { id: 'insurance',               title: 'Pay the store insurance',              category: 'personal', est: 0.25, deadline: '2026-05-10' },
];

const CALENDAR_EVENTS = {
  1: [{ start: '11:00', end: '13:00', title: 'Shift at the counter' }],      // Monday
  3: [{ start: '11:00', end: '13:00', title: 'Shift at the counter' }],      // Wednesday
  2: [{ start: '18:00', end: '19:00', title: 'Spinning class' }],            // Tuesday
  4: [{ start: '18:00', end: '19:00', title: 'Spinning class' }],            // Thursday
  5: [{ start: '09:00', end: '10:00', title: 'Meeting with suppliers' }],    // Friday
};

function todayISO() {
  return new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10); // Buenos Aires
}

function shiftDate(iso, deltaDays) {
  const d = new Date(iso + 'T12:00:00-03:00');
  d.setDate(d.getDate() + deltaDays);
  return d.toISOString().slice(0, 10);
}

function dowOf(iso) {
  return new Date(iso + 'T12:00:00-03:00').getDay();
}

function timeStrToMin(t) {
  const [h, m] = t.split(':').map(Number);
  return h * 60 + m;
}

function minToTimeStr(m) {
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
}

function pickN(arr, n, seed) {
  // deterministic shuffle, so the same day generates the same plan.
  const rng = mulberry32(seed);
  const copy = [...arr];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy.slice(0, n);
}

function mulberry32(seed) {
  return function () {
    let t = (seed += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function buildPlan(dateISO) {
  const seed = Number(dateISO.replace(/-/g, ''));
  const dow = dowOf(dateISO);
  const isWeekend = dow === 0 || dow === 6;
  const calEvents = CALENDAR_EVENTS[dow] || [];

  const blocks = [];
  let cursor = isWeekend ? timeStrToMin('10:00') : timeStrToMin('08:00');
  const dayEnd = isWeekend ? timeStrToMin('14:00') : timeStrToMin('19:00');

  // insert calendar events in order
  const calBlocks = calEvents.map((e) => ({
    start: e.start,
    end: e.end,
    type: 'calendar',
    category: 'calendar',
    title: e.title,
    source: 'context.md',
  }));

  // pick 3-4 tasks
  const tasksToday = pickN(TASK_POOL, isWeekend ? 2 : 3 + (seed % 2), seed);

  // interleave tasks and calendar events
  const allEvents = [...calBlocks].sort((a, b) => timeStrToMin(a.start) - timeStrToMin(b.start));

  for (const task of tasksToday) {
    const durMin = Math.round(task.est * 60);
    // skip calendar events that come after cursor
    while (allEvents.length && timeStrToMin(allEvents[0].start) <= cursor + durMin + 30) {
      const ev = allEvents.shift();
      if (timeStrToMin(ev.start) < cursor) continue;
      // gap before the event
      if (timeStrToMin(ev.start) - cursor >= 30) {
        // enough room: put the task here
      } else {
        blocks.push(ev);
        cursor = timeStrToMin(ev.end) + 15;
        continue;
      }
      blocks.push(ev);
      cursor = timeStrToMin(ev.end) + 15;
    }
    if (cursor + durMin > dayEnd) break;
    blocks.push({
      start: minToTimeStr(cursor),
      end: minToTimeStr(cursor + durMin),
      type: task.est >= 1.5 ? 'deep_work' : task.est >= 0.5 ? 'shallow' : 'admin',
      category: task.category,
      title: task.title,
      task_id: task.id,
      estimated_hours: task.est,
      deadline: task.deadline,
      justification: {
        why_today: `tight slack, factor 1.4`,
        why_order: cursor < timeStrToMin('12:00') ? 'high-energy window' : 'open slots',
      },
      source: 'tasks.md',
    });
    cursor += durMin + 30;
  }
  // remaining calendar events
  for (const ev of allEvents) blocks.push(ev);
  blocks.sort((a, b) => timeStrToMin(a.start) - timeStrToMin(b.start));

  return {
    date: dateISO,
    generated_at: `${dateISO}T07:15:00-03:00`,
    calibration_factor: 1.4,
    categories: CATEGORIES,
    blocks,
    deferred: [],
    strategic_recommendations: seed % 3 === 0 ? ['Remember to review your goals this week.'] : [],
    calibration_notes: ['Factor 1.4 applied (default).'],
  };
}

function buildLog(dateISO, plan) {
  const seed = Number(dateISO.replace(/-/g, '')) + 1;
  const rng = mulberry32(seed);
  const entries = [];
  for (const block of plan.blocks) {
    if (!block.task_id) continue;
    // 80% chance of logging
    if (rng() > 0.8) continue;
    const planned = timeStrToMin(block.end) - timeStrToMin(block.start);
    // actual factor between 0.7x and 1.7x the planned one (optimism bias → overrun)
    const factor = 0.7 + rng() * 1.0;
    const actual = Math.max(15, Math.round(planned * factor));
    const r = rng();
    let status;
    if (factor > 1.4) status = 'partial';
    else if (factor < 0.6) status = 'skipped';
    else status = 'done';
    entries.push({
      task_id: block.task_id,
      time_spent_min: actual,
      status,
      notes: '',
      timestamp: `${dateISO}T${block.end}:00-03:00`,
    });
  }
  return { date: dateISO, entries };
}

function buildLogMd(log, plan) {
  const titleByTaskId = {};
  for (const b of plan.blocks) if (b.task_id) titleByTaskId[b.task_id] = b.title;

  const lines = [`# Log ${log.date}`, ''];
  let totalMin = 0;
  const counts = { done: 0, partial: 0, deferred: 0, skipped: 0 };
  for (const e of log.entries) {
    const title = titleByTaskId[e.task_id] || '(not in plan)';
    const t = e.timestamp.slice(11, 16);
    lines.push(`## ${e.task_id} — ${title}`);
    lines.push(`- ${t} · ${e.status} · ${e.time_spent_min}min`);
    if (e.notes) lines.push(`- ${e.notes}`);
    lines.push('');
    totalMin += e.time_spent_min;
    counts[e.status] = (counts[e.status] || 0) + 1;
  }
  lines.push('---');
  lines.push(
    `**Summary**: ${totalMin}min logged · ${counts.done} done · ${counts.partial} partial · ${counts.deferred} deferred · ${counts.skipped} skipped`
  );
  return lines.join('\n');
}

function ensureDir(p) {
  if (!fs.existsSync(p)) fs.mkdirSync(p, { recursive: true });
}

function writePretty(p, obj) {
  fs.writeFileSync(p, JSON.stringify(obj, null, 2) + '\n');
}

function main() {
  ensureDir(PLANS_DIR);
  ensureDir(LOG_DIR);

  const today = todayISO();
  for (let i = 0; i < DAYS; i++) {
    const date = shiftDate(today, -i);
    const plan = buildPlan(date);
    const log = buildLog(date, plan);
    writePretty(path.join(PLANS_DIR, `${date}.json`), plan);
    writePretty(path.join(LOG_DIR, `${date}.json`), log);
    fs.writeFileSync(path.join(LOG_DIR, `${date}.md`), buildLogMd(log, plan));
    console.log(`seed: ${date}  blocks=${plan.blocks.length}  log_entries=${log.entries.length}`);
  }
  console.log(`\n✔ ${DAYS} days generated in plans/ and log/`);
}

main();
