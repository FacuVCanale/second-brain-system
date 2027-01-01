// plan.js: a day's plan as plans/YYYY-MM-DD.json has it, in the words of this repo.
//
// Old plans use the Spanish words (vocabulary.json). Everything that reads a plan goes through here first:
// the server before sending it to the browser, the stats, the log's Markdown and scripts/calibration.js.
// Only the keys and the closed lists change (alert kinds, lanes, the habit mark); the texts are the user's.
'use strict';
const { alt, canon, canonKeys } = require('./vocabulary');

const HABIT_RE = new RegExp(`^\\[${alt('plan', 'Habit')}\\]`);
const slug = (s) => String(s).toLowerCase().trim().replace(/[^a-z0-9]+/g, '-');

// A word of a closed list, in English. One that isn't on the list stays as it was written.
function canonWord(section, word) {
  const key = slug(word || '');
  const english = canon(section, key);
  return english === key ? word : english;
}

function normalizePlan(plan) {
  if (!plan || typeof plan !== 'object' || Array.isArray(plan)) return plan;
  const out = canonKeys('plan', plan);
  const each = (key, fields) => {
    if (Array.isArray(out[key])) out[key] = out[key].map((it) => (it && typeof it === 'object' ? { ...it, ...fields(it) } : it));
  };
  const title = (it) => (typeof it.title === 'string' ? { title: it.title.replace(HABIT_RE, '[Habit]') } : {});
  each('blocks', title);
  each('must_dos', title);
  each('lanes', (it) => ({ ...title(it), ...(it.lane && { lane: canonWord('lanes', it.lane) }) }));
  each('alerts', (it) => (it.kind ? { kind: canonWord('plan', it.kind) } : {}));
  return out;
}

module.exports = { normalizePlan };
