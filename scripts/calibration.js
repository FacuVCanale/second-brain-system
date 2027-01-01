#!/usr/bin/env node
// second-brain-system: BIMODAL optimism factor by category, worked out from real data.
//
// Usage:  node scripts/calibration.js [--days N]   (default 30)
//
// For each category it compares ESTIMATED hours (plans with estimated_hours) with ACTUAL hours
// (log) and returns the factor actual/estimated. >1 = it expands; <1 = it finishes early.
// daily-planner uses it when estimating: apply the factor of each task's category instead
// of a generic one. Categories without enough data → use `## Calibration` in state/context.md.
//
// Output: JSON { days, by_category: [{category, factor, estimated_min, actual_min, n}], cat_type }.
// cat_type: the kind of work of each category (`categories.type` in state/config.json).

const fs = require('fs');
const path = require('path');
const { loadCategories, categoryOf } = require('../viewer/categories');
const { normalizePlan } = require('../viewer/plan');

const ROOT = path.resolve(__dirname, '..');
const PLANS = path.join(ROOT, 'plans');
const LOG = path.join(ROOT, 'log');

function arg(name, def) { const i = process.argv.indexOf(name); return i >= 0 ? process.argv[i + 1] : def; }
function readJson(f) { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return null; } }
function localTodayISO() { return new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10); }
function shiftDate(iso, d) { const x = new Date(iso + 'T12:00:00-03:00'); x.setDate(x.getDate() + d); return x.toISOString().slice(0, 10); }

function main() {
  const days = Number(arg('--days', 30)) || 30;
  const today = localTodayISO();
  const plans = [];
  const logs = {};
  for (let i = 0; i < days; i++) {
    const date = shiftDate(today, -i);
    const p = normalizePlan(readJson(path.join(PLANS, `${date}.json`)));
    const l = readJson(path.join(LOG, `${date}.json`));
    if (p) plans.push(p);
    if (l) logs[date] = l;
  }

  const meta = {};
  for (const p of plans) {
    for (const b of p.blocks || []) if (b.task_id) meta[b.task_id] = { category: b.category, module: b.module };
    for (const m of p.must_dos || []) if (m.task_id && !meta[m.task_id]) meta[m.task_id] = { module: m.module };
    for (const c of p.lanes || []) if (c.task_id && !meta[c.task_id]) meta[c.task_id] = { module: c.module };
  }
  const cats = loadCategories();
  const byFactor = {}; // cat -> {est, act, n}
  for (const p of plans) {
    const actualByTask = {};
    for (const e of (logs[p.date]?.entries || [])) actualByTask[e.task_id] = (actualByTask[e.task_id] || 0) + (Number(e.time_spent_min) || 0);
    for (const b of p.blocks || []) {
      if (!b.task_id || !b.estimated_hours) continue;
      const cat = categoryOf(cats, b.category ? { [b.task_id]: b } : meta, b.task_id);
      if (!byFactor[cat]) byFactor[cat] = { est: 0, act: 0, n: 0 };
      byFactor[cat].est += b.estimated_hours * 60;
      byFactor[cat].act += actualByTask[b.task_id] || 0;
      byFactor[cat].n++;
    }
  }

  const by_category = Object.entries(byFactor)
    .filter(([, v]) => v.est > 0 && v.act > 0)
    .map(([category, v]) => ({ category, factor: Math.round((v.act / v.est) * 100) / 100, estimated_min: v.est, actual_min: v.act, n: v.n }))
    .sort((a, b) => b.factor - a.factor);

  const result = { days, by_category, cat_type: cats.type };
  process.stdout.write(JSON.stringify(result, null, 2) + '\n');

  // readable summary on stderr (it does not pollute the JSON on stdout)
  const lines = by_category.length
    ? by_category.map((c) => `  ${c.category.padEnd(10)} ${c.factor}×  (${Math.round(c.estimated_min / 60)}h est → ${Math.round(c.actual_min / 60)}h actual, n=${c.n})`)
    : ['  (no recent estimates: use the ones in `## Calibration` in state/context.md)'];
  process.stderr.write(`Optimism factor by category (last ${days}d):\n${lines.join('\n')}\n`);
}

main();
