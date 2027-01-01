#!/usr/bin/env node
// Idempotent backfill of the graph layer in the day notes of the past.
//
// For each existing plans/*.md and log/*.md:
//   1. If it has no frontmatter, it puts `--- kind/layer ---` at the top (layer: date → can be filtered in the graph).
//   2. If it has no `**Modules:**` footer (or its equivalent in vocabulary.json), it appends it with the day's unique modules.
//
// The modules come from the sibling .json: first `block.module` if it exists; if not, by mapping
// `task_id → module` with state/task-module-map.json. task_ids with no known module
// are reported and left out (no module is made up).
//
// Append-only on .md views (it never touches .json or tasks.md). Running it again has no effect.
// Usage:  node scripts/backfill-graph.js [--dry]

const fs = require('fs');
const path = require('path');
const { alt } = require('../viewer/vocabulary');

const ROOT = path.resolve(__dirname, '..');
const PLANS = path.join(ROOT, 'plans');
const LOG = path.join(ROOT, 'log');
// The task_id→module map is personal data (project names) → it lives in state/ (gitignored),
// not in scripts/ (which is committed to the public repo).
const MAP_FILE = path.join(ROOT, 'state', 'task-module-map.json');
const DRY = process.argv.includes('--dry');
const FOOTER_RE = new RegExp(`\\*\\*${alt('plan', 'Modules')}[^\\n]*:\\*\\*`);

const taskModuleMap = fs.existsSync(MAP_FILE)
  ? JSON.parse(fs.readFileSync(MAP_FILE, 'utf8'))
  : {};

function readJsonSafe(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return null;
  }
}

// Returns the list of unique modules (in order) for a day, + the task_ids with no mapping.
function modulesForDay(json) {
  const modules = [];
  const unmapped = new Set();
  if (!json) return { modules, unmapped: [] };
  const items = Array.isArray(json.blocks)
    ? json.blocks
    : Array.isArray(json.entries)
    ? json.entries
    : [];
  for (const it of items) {
    if (!it.task_id) continue; // calendar / buffer (they use `id`, not `task_id`)
    const id = String(it.task_id);
    // Pseudo-blocks that are not knowledge tasks: they are neither linked nor reported.
    if (id.startsWith('ad-hoc-') || id.startsWith('calendar-') || id === 'wind-down' || id === 'buffer')
      continue;
    const mod = it.module || taskModuleMap[id];
    if (!mod) {
      unmapped.add(id);
      continue;
    }
    if (!modules.includes(mod)) modules.push(mod);
  }
  return { modules, unmapped: [...unmapped] };
}

function backfillFile(mdPath, jsonPath, kind) {
  if (!fs.existsSync(mdPath)) return null;
  let content = fs.readFileSync(mdPath, 'utf8');
  const json = readJsonSafe(jsonPath);
  const { modules, unmapped } = modulesForDay(json);

  let changed = false;

  // 1. Frontmatter (only if there is none at the top yet).
  if (!content.startsWith('---\n')) {
    content = `---\nkind: ${kind}\nlayer: date\n---\n${content}`;
    changed = true;
  }

  // 2. Modules footer (only if it is not there yet and there are modules).
  if (modules.length && !FOOTER_RE.test(content)) {
    const footer = `**Modules:** ${modules.map((m) => `[[${m}]]`).join(' · ')}`;
    content = `${content.replace(/\s*$/, '')}\n\n${footer}\n`;
    changed = true;
  }

  if (changed && !DRY) fs.writeFileSync(mdPath, content);
  return { changed, modules, unmapped };
}

function run() {
  const allUnmapped = new Set();
  let touched = 0;
  let scanned = 0;

  for (const [dir, kind] of [[PLANS, 'plan'], [LOG, 'log']]) {
    if (!fs.existsSync(dir)) continue;
    for (const f of fs.readdirSync(dir)) {
      if (!f.endsWith('.md')) continue;
      const base = f.slice(0, -3);
      const res = backfillFile(
        path.join(dir, f),
        path.join(dir, `${base}.json`),
        kind
      );
      if (!res) continue;
      scanned++;
      if (res.changed) touched++;
      res.unmapped.forEach((t) => allUnmapped.add(t));
    }
  }

  console.log(`${DRY ? '[DRY] ' : ''}Scanned ${scanned} .md · modified ${touched}.`);
  if (allUnmapped.size) {
    console.log(
      `\n⚠ task_ids with no module (add them to state/task-module-map.json and run it again):`
    );
    [...allUnmapped].sort().forEach((t) => console.log(`  - ${t}`));
  }
}

run();
