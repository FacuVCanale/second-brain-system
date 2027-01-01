// second-brain-system: which category a task belongs to (the viewer's stats and the calibration).
//
// Project names are personal data: the mapping lives in state/config.json (gitignored), under
// `categories`. Example in examples/config.example.json. Without config, the category is the module's
// prefix (`kitchen-menu` → `kitchen`) and whatever has no module falls into `other`.
//
//   by_module    { "<module prefix>": "<category>" }
//   by_task_id   [ ["<regex on the id>", "<category>"], … ]      the first one that matches wins
//   type         { "<category>": "dev|research|admin" }          which line of `## Calibration` in context.md applies to it

const fs = require('fs');
const path = require('path');
const { canon, canonKeys } = require('./vocabulary');

const CONFIG = path.resolve(__dirname, '..', 'state', 'config.json');

// The catch-all is one, whatever language named it.
const catchAll = (cat) => (canon('config', cat) === 'other' ? 'other' : cat);

function loadCategories(file = CONFIG) {
  let c = {};
  if (fs.existsSync(file)) c = canonKeys('config', canonKeys('config', JSON.parse(fs.readFileSync(file, 'utf8'))).categories || {});
  return {
    by_module: c.by_module || {},
    by_task_id: (c.by_task_id || []).map(([re, cat]) => [new RegExp(re), cat]),
    type: Object.fromEntries(Object.entries(c.type || {}).map(([cat, type]) => [catchAll(cat), type])),
  };
}

function catFromModule(cats, mod) {
  if (!mod) return null;
  const prefix = mod.split('-')[0];
  return cats.by_module[prefix] || prefix;
}

function catFromTaskId(cats, id) {
  const s = String(id).toLowerCase();
  const rule = cats.by_task_id.find(([re]) => re.test(s));
  return rule ? rule[1] : 'other';
}

// meta: { task_id: {category?, module?} } built from the plans
function categoryOf(cats, meta, id) {
  const m = meta[id];
  const cat = (m && m.category) || catFromModule(cats, m && m.module) || catFromTaskId(cats, id);
  return catchAll(cat);
}

module.exports = { loadCategories, categoryOf };
