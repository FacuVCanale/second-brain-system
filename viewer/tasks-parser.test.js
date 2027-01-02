// node --test viewer/
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { parseTasks, parseTask, parseWaiting } = require('./tasks-parser');

test('task on hold: who, what and since, without dirtying the title', () => {
  const t = parseTask('- [ ] Paint the shop window — waiting on Acme (they bring the ladder) since 2026-11-02 (id: window) — due 2026-11-09 — depends: other-task, one-more');
  assert.equal(t.title, 'Paint the shop window');
  assert.equal(t.id, 'window');
  assert.deepEqual(t.waiting, { who: 'Acme', what: 'they bring the ladder', since: '2026-11-02' });
  assert.equal(t.due, '2026-11-09');
  assert.deepEqual(t.depends, ['other-task', 'one-more']);
});

test('the wait is also read if it ended up after the id, and a missing date is not made up', () => {
  const t = parseTask('- [ ] Do X (id: x) — waiting on Ana');
  assert.deepEqual(t.waiting, { who: 'Ana', what: null, since: null });
  assert.deepEqual(parseWaiting('waiting on Ana (the photos) since: unknown'), { who: 'Ana', what: 'the photos', since: null });
  assert.equal(parseWaiting('active'), null);
});

test('old format: depends in free text, a loose note and a dash in the title', () => {
  const t = parseTask('- [ ] Build A — with B (id: a) — depends: Ana accepting — est 8h — half of it is left');
  assert.equal(t.title, 'Build A — with B');
  assert.deepEqual(t.depends, []);
  assert.equal(t.depends_text, 'Ana accepting');
  assert.equal(t.est, '8h');
  assert.deepEqual(t.notes, ['half of it is left']);
  assert.equal(t.waiting, null);
});

test('milestone: closes when, a wait with text after the date, notes and sub-items', () => {
  const { projects, unsorted } = parseTasks([
    '# Projects', '_intro_', '## Shop', '### Catalog (id: ms-catalog)',
    'priority: should · status: waiting on Ana (the photos: which ones go in) since 2026-11-02; the rest goes on · due: — · note: [[shop-catalog]]',
    'closes when: the catalog is printed', 'free context', 'next: write to her',
    '- [ ] T1 (id: t1)', '  - point one', '  - point two', '- [x] T2 (id: t2)',
    '### Old one (id: ms-old)', 'priority: should · status: active · due: 2027-01-01 · note: —', 'next: something',
    '## Unsorted', '- loose',
  ].join('\n'));
  const [ms, old] = projects[0].milestones;
  assert.equal(ms.closes_when, 'the catalog is printed');
  assert.deepEqual(ms.waiting, { who: 'Ana', what: 'the photos: which ones go in', since: '2026-11-02' });
  assert.equal(ms.note, 'shop-catalog');
  assert.equal(ms.due, null);
  assert.deepEqual(ms.notes, ['free context']);
  assert.deepEqual(ms.tasks[0].subitems, ['point one', 'point two']);
  assert.equal(ms.tasks[1].done, true);
  assert.equal(old.closes_when, null);
  assert.equal(old.waiting, null);
  assert.deepEqual(unsorted, ['loose']);
});

test('the example in the repo follows the format', () => {
  const md = fs.readFileSync(path.join(__dirname, '..', 'examples', 'tasks.example.md'), 'utf8');
  const all = parseTasks(md).projects.flatMap((p) => p.milestones);
  assert.equal(all.length, 4);
  for (const ms of all) assert.ok(ms.closes_when && ms.next && ms.priority && ms.status, ms.id);
  assert.equal(all.flatMap((m) => m.tasks).filter((t) => t.waiting).length, 1);
});

test('a tasks.md in Spanish comes out the same as its English twin, and the free text stays as it is', () => {
  const twin = (w) => parseTasks([
    `# ${w.projects}`, '## Local', '### Catálogo (id: ms-catalogo)',
    `${w.priority}: ${w.must} · ${w.status}: ${w.waitingOn} Ana (las fotos · y el logo) ${w.since} 2026-11-02; sigue el resto · ${w.due}: — · ${w.note}: [[local-catalogo]]`,
    `${w.closes}: el catálogo está impreso`, 'contexto libre', `${w.next}: escribirle`,
    `- [ ] Pintar — con Beto — ${w.waitingOn} Acme (la escalera) ${w.since} 2026-11-02 (id: pintar) — ${w.due} 2026-11-09 — est 3h — ${w.depends}: otra, una-mas`,
    `- [ ] Sin fecha (id: sin-fecha) — ${w.waitingOn} Ana ${w.since}: ${w.unknown}`, '  - punto uno',
    `- [x] Lista (id: lista) — ${w.depends}: que Ana acepte`,
    '### Dos (id: ms-dos)', `${w.priority}: ${w.should} · ${w.status}: ${w.active}; con Beto · ${w.due}: 2027-01-01 · ${w.note}: —`,
    '### Tres (id: ms-tres)', `${w.priority}: ${w.could} · ${w.status}: ${w.paused} · ${w.due}: — · ${w.note}: —`,
    '### Cuatro (id: ms-cuatro)', `${w.priority}: ${w.could} · ${w.status}: ${w.closed} · ${w.due}: — · ${w.note}: —`,
    `## ${w.unsorted}`, `- ${w.empty}`, '- suelto',
  ].join('\n'));
  const en = twin({
    projects: 'Projects', priority: 'priority', must: 'must', should: 'should', could: 'could', status: 'status', active: 'active',
    paused: 'paused', closed: 'closed', waitingOn: 'waiting on', since: 'since', unknown: 'unknown', due: 'due', note: 'note',
    closes: 'closes when', next: 'next', depends: 'depends', unsorted: 'Unsorted', empty: '_empty_',
  });
  const es = twin({
    projects: 'Proyectos', priority: 'prioridad', must: 'tengo que', should: 'debería', could: 'puedo adelantar', status: 'estado', active: 'activo',
    paused: 'pausado', closed: 'cerrado', waitingOn: 'esperando a', since: 'desde', unknown: 'sin dato', due: 'vence', note: 'nota',
    closes: 'cierra cuando', next: 'próxima', depends: 'depende', unsorted: 'Bandeja', empty: '_vacía_',
  });
  assert.deepEqual(es, en);
  const [one, two, three, four] = es.projects[0].milestones;
  assert.deepEqual([one.priority, two.priority, three.priority], ['must', 'should', 'could']);
  assert.equal(one.status, 'waiting on Ana (las fotos · y el logo) since 2026-11-02; sigue el resto');
  assert.deepEqual([two.status, three.status, four.status], ['active; con Beto', 'paused', 'closed']);
  assert.equal(one.tasks[0].title, 'Pintar — con Beto');
  assert.deepEqual(one.tasks[1].waiting, { who: 'Ana', what: null, since: null });
  assert.deepEqual(es.unsorted, ['suelto']);
});

test('the Spanish fixture is read whole', () => {
  const { projects, unsorted } = parseTasks(fs.readFileSync(path.join(__dirname, '..', 'scripts', 'tests', 'fixtures', 'state-es', 'tasks.md'), 'utf8'));
  const all = projects.flatMap((p) => p.milestones);
  assert.deepEqual(all.map((m) => m.priority), ['must', 'should', 'should', 'should', 'should']);
  assert.deepEqual(all.map((m) => m.status), [
    'active', 'waiting on Beto (el paper · y la revista) since 2026-11-30', 'active; con ayuda de Beto', 'active', 'paused',
  ]);
  assert.deepEqual(all.map((m) => m.due), ['2026-12-15', '2026-12-14', null, null, '2026-01-01']);
  assert.equal(all.flatMap((m) => m.tasks).filter((t) => t.waiting).length, 4);
  assert.equal(all.flatMap((m) => m.tasks).filter((t) => t.due).length, 4);
  assert.deepEqual(all[0].notes, []); // no field was left over as loose text
  assert.deepEqual(unsorted, ['Suelta']);
});

test('«esperando al» is a wait too', () => {
  assert.deepEqual(parseWaiting('esperando al proveedor (la lista) desde 2026-10-28'), { who: 'proveedor', what: 'la lista', since: '2026-10-28' });
  assert.deepEqual(parseWaiting('esperando a Alberto'), { who: 'Alberto', what: null, since: null });
});
