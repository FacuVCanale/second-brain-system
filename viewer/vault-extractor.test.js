// node --test viewer/
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

function vault(t, notes) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vault-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const [file, lines] of Object.entries(notes)) {
    fs.mkdirSync(path.dirname(path.join(dir, file)), { recursive: true });
    fs.writeFileSync(path.join(dir, file), lines.join('\n'));
  }
  return (...args) => JSON.parse(execFileSync(process.execPath, [path.join(__dirname, 'vault-extractor.js'), ...args], { env: { ...process.env, VAULT_DIR: dir }, encoding: 'utf8' }));
}

const note = (w) => [
  '---', 'type: project', `status: ${w.status}`, `context: ${w.context}`, 'summary: >-', '  El tablero', '  de Acme', 'people:', '  - "[[Ana Pérez]]"', 'companies: ["[[Acme Corp]]"]', '---',
  '# Aurora', `## ${w.state}`, 'Anda.', `## ${w.closing}`, '- [x] uno', '- [ ] dos', `## ${w.learnings}`, '- algo', '## Otra cosa', 'libre',
];

test('a note gives the same state with its headings and its status in either language', (t) => {
  const extract = vault(t, {
    'Projects/Aurora/aurora-en.md': note({ status: 'dormant', context: 'work', state: 'Current state', closing: 'Closing', learnings: 'Learnings' }),
    'Projects/Aurora/aurora-es.md': note({ status: 'dormido', context: 'trabajo', state: 'Estado actual', closing: 'Cierre', learnings: 'Aprendizajes' }),
    'Projects/Faro/faro.md': ['---', 'status: active', 'context: [estudio, vida]', '---', '# Faro'],
    'Projects/Faro/viejo.md': ['---', 'status: cerrado', '---', '# Viejo'],
  });
  const expected = {
    status: 'dormant', context: 'work', summary: 'El tablero de Acme', people: ['[[Ana Pérez]]'], companies: ['[[Acme Corp]]'], repos: [],
    current_state: 'Anda.', closing: [{ done: true, text: 'uno' }, { done: false, text: 'dos' }], closing_pending: 1, closing_total: 2, learnings: '- algo',
  };
  for (const module of ['aurora-en', 'aurora-es']) assert.deepEqual(extract(module), { module, file: `Projects/Aurora/${module}.md`, ...expected });
  assert.equal(extract('viejo').status, 'closed');
  assert.equal(extract('nobody'), null);
  assert.deepEqual(extract().map((p) => [p.module, p.status, p.context]), [['faro', 'active', ['study', 'life']]]);
});
