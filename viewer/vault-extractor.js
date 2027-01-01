// vault-extractor.js: reads the STATE OF KNOWLEDGE from the vault (~/second-brain/Projects).
//
// It is the hub's "output extractor": given a `module` slug, it returns the state of the project
// (## Current state, ## Closing as a checklist, ## Learnings) + the relations in the frontmatter.
// The headings, the status and the context can be in any of the words vocabulary.json accepts; they come out in English.
// Used by daily-planner, the reviewers, and any app (viewer, etc.). Pure functions, no state,
// in the style of viewer/log-utils.js. The vault is the source of truth; the planner only reads here.
//
// CLI:  node viewer/vault-extractor.js <moduleSlug>   -> JSON of the module
//       node viewer/vault-extractor.js                -> list of active projects
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const { canon } = require('./vocabulary');

const VAULT = process.env.VAULT_DIR || path.join(os.homedir(), 'second-brain');
const PROJECTS = path.join(VAULT, 'Projects');

function walk(dir) {
  const out = [];
  if (!fs.existsSync(dir)) return out;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...walk(p));
    else if (e.name.endsWith('.md')) out.push(p);
  }
  return out;
}

// Simple YAML frontmatter parser. Supports scalars, inline lists [a, b], multiline
// lists (Obsidian's "Properties" format: `key:` followed by `  - item`) and block
// scalars (`key: >-` / `|`, which Obsidian generates when it wraps a long summary).
const unquote = (s) => s.trim().replace(/^["']|["']$/g, '');
function parseNote(file) {
  const raw = fs.readFileSync(file, 'utf8');
  const m = raw.match(/^---\n([\s\S]*?)\n---\n?([\s\S]*)$/);
  const fm = {};
  let body = raw;
  if (m) {
    body = m[2];
    let curKey = null;
    let block = null;   // { key, fold } while a block scalar is being collected
    for (const line of m[1].split('\n')) {
      if (block) {
        // The block goes on while the line is indented or empty.
        if (line.trim() === '' || /^\s/.test(line)) { block.lines.push(line.trim()); continue; }
        fm[block.key] = block.fold ? block.lines.join(' ').trim() : block.lines.join('\n').trim();
        block = null;
      }
      const item = line.match(/^\s+-\s+(.*)$/);
      if (item && curKey) { fm[curKey].push(unquote(item[1])); continue; }
      const kv = line.match(/^([A-Za-z0-9_-]+):\s*(.*)$/);
      if (!kv) continue;
      const key = kv[1];
      const v = kv[2].trim();
      if (/^[>|][-+]?$/.test(v)) { block = { key, fold: v[0] === '>', lines: [] }; curKey = null; }  // block scalar
      else if (v === '') { fm[key] = []; curKey = key; }      // possible multiline list
      else if (v.startsWith('[') && v.endsWith(']')) {        // inline list
        fm[key] = v.slice(1, -1).split(',').map(unquote).filter(Boolean); curKey = null;
      } else { fm[key] = unquote(v); curKey = null; }         // scalar
    }
    if (block) fm[block.key] = block.fold ? block.lines.join(' ').trim() : block.lines.join('\n').trim();
  }
  return { fm, body };
}

// Returns { 'Current state': '...', 'Closing': '...', ... } from the `## headings`.
function sections(body) {
  const out = {};
  const re = /^##\s+(.+)$/gm;
  const marks = [];
  let m;
  while ((m = re.exec(body))) marks.push({ title: canon('vault', m[1].trim()), start: m.index, contentStart: m.index + m[0].length });
  for (let i = 0; i < marks.length; i++) {
    const end = i + 1 < marks.length ? marks[i + 1].start : body.length;
    out[marks[i].title] = body.slice(marks[i].contentStart, end).trim();
  }
  return out;
}

function parseChecklist(text) {
  if (!text) return [];
  return text.split('\n')
    .filter(l => /^\s*- \[[ xX]\]/.test(l))
    .map(l => ({ done: /^\s*- \[[xX]\]/.test(l), text: l.replace(/^\s*- \[[ xX]\]\s*/, '').trim() }));
}

// Finds the project note by its `module` slug (whatever the context folder is called).
function findProjectNote(moduleSlug) {
  return walk(PROJECTS).find(f => path.basename(f, '.md') === moduleSlug) || null;
}

// The closed lists of the frontmatter, in English. A note can have several contexts.
const statusOf = (fm) => canon('vault', fm.status || 'active');
const contextOf = (fm) => (Array.isArray(fm.context) ? fm.context.map((c) => canon('vault_context', c)) : canon('vault_context', fm.context || ''));

// Full state of a module, ready for the planner to decide.
function extractModuleState(moduleSlug) {
  const file = findProjectNote(moduleSlug);
  if (!file) return null;
  const { fm, body } = parseNote(file);
  const sec = sections(body);
  const closing = parseChecklist(sec['Closing']);
  return {
    module: moduleSlug,
    file: path.relative(VAULT, file),
    status: statusOf(fm),
    context: contextOf(fm),
    summary: fm.summary || '',
    people: fm.people || [],
    companies: fm.companies || [],
    repos: fm.repos || [],
    current_state: sec['Current state'] || '',
    closing: closing,
    closing_pending: closing.filter(i => !i.done).length,
    closing_total: closing.length,
    learnings: sec['Learnings'] || '',
  };
}

// List of projects (for "what is active?"). filter: {status, context}.
function listProjects(filter = {}) {
  return walk(PROJECTS).map(f => {
    const { fm } = parseNote(f);
    return {
      module: path.basename(f, '.md'),
      status: statusOf(fm),
      context: contextOf(fm),
      summary: fm.summary || '',
      file: path.relative(VAULT, f),
    };
  }).filter(p => (!filter.status || p.status === filter.status) && (!filter.context || p.context === filter.context));
}

module.exports = { VAULT, PROJECTS, findProjectNote, extractModuleState, listProjects, parseNote, sections, parseChecklist };

if (require.main === module) {
  const arg = process.argv[2];
  const out = arg ? extractModuleState(arg) : listProjects({ status: 'active' });
  console.log(JSON.stringify(out, null, 2));
}
