// The words the scripts look for in the user's data: the English ones, and the ones vocabulary.json accepts as
// the same. The Python twin is scripts/vocabulary.py.
'use strict';
const WORDS = require('../vocabulary.json');

const words = (section, word) => [word, ...WORDS[section][word]];

// A regex group that matches any of those words, whatever the language: alt('tasks', 'due') → (?:vence|due)
function alt(section, ...names) {
  const every = [...new Set(names.flatMap((n) => words(section, n)))];
  every.sort((a, b) => b.length - a.length || (a < b ? -1 : 1));
  return `(?:${every.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`;
}

// The English word for one in the user's language. One that isn't listed comes back as it was.
function canon(section, word) {
  const hit = Object.entries(WORDS[section]).find(([k, others]) => word === k || others.includes(word));
  return hit ? hit[0] : word;
}

// The same object with its own keys in English. Nested ones are left alone: they may be the user's.
const canonKeys = (section, o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [canon(section, k), v]));

module.exports = { words, alt, canon, canonKeys };
