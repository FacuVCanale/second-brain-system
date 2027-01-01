// node --test viewer/
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { normalizePlan } = require('./plan');
const { regenLogMd } = require('./log-utils');

const SPANISH = {
  date: '2026-11-04',
  categories: { carrera: '#f59e0b' },
  blocks: [{ start: '11:00', end: '13:00', title: 'Turno en el mostrador', id: 'mostrador' }],
  must_dos: [{ title: '[Hábito] Revisar el mail', why: 'Hábito diario' }, { title: 'Arreglar tickets', task_id: 'pos', module: 'ferr-ventas' }],
  carriles: [
    { lane: 'compromiso', title: 'Cotizar', task_id: 'cotizar', module: 'cocina-eventos' },
    { lane: 'uni', title: 'Leer' }, { lane: 'Cierre', title: 'Ordenar' }, { lane: 'research', title: 'Probar' }, { title: 'Sin carril' },
  ],
  alertas: [{ kind: 'bloqueador', text: 'a' }, { kind: 'cabo-suelto', text: 'b' }, { kind: 'Cabo suelto', text: 'c' }, { kind: 'deadline', text: 'd' }, { kind: 'ojo', text: 'e' }, { text: 'f' }],
  proximos_anclas: [{ date: '2026-12-01', text: 'Entrega' }],
};

test('an old plan comes out with the keys, the alert kinds, the lanes and the habit mark in English', () => {
  const plan = normalizePlan(SPANISH);
  assert.deepEqual(Object.keys(plan), ['date', 'categories', 'blocks', 'must_dos', 'lanes', 'alerts', 'upcoming']);
  assert.deepEqual(plan.alerts.map((a) => a.kind), ['blocker', 'loose-end', 'loose-end', 'deadline', 'ojo', undefined]);
  assert.deepEqual(plan.lanes.map((l) => l.lane), ['commitment', 'study', 'closing', 'research', undefined]);
  assert.deepEqual(plan.must_dos[0], { title: '[Habit] Revisar el mail', why: 'Hábito diario' });
  assert.deepEqual(plan.blocks, SPANISH.blocks);
  assert.deepEqual(plan.upcoming, SPANISH.proximos_anclas);
  assert.deepEqual(plan.categories, SPANISH.categories);
  assert.deepEqual(normalizePlan(plan), plan); // doing it twice changes nothing
  assert.equal(SPANISH.must_dos[0].title, '[Hábito] Revisar el mail'); // and the one passed in is left alone
});

test('a plan in English goes through as it is, and so does what is not a plan', () => {
  const example = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'examples', 'plan.example.json'), 'utf8'));
  assert.deepEqual(normalizePlan(example), example);
  assert.equal(normalizePlan(null), null);
  assert.deepEqual(normalizePlan({ blocks: null, must_dos: ['loose', null] }), { blocks: null, must_dos: ['loose', null] });
});

test('the Markdown of the log takes titles and modules from the lanes of a plan in Spanish', () => {
  const log = { date: '2026-11-04', entries: [
    { task_id: 'pos', time_spent_min: 60, status: 'done', notes: 'uno\ndos', timestamp: '2026-11-04T10:12:00-03:00' },
    { task_id: 'cotizar', time_spent_min: 30, status: 'partial', notes: '', timestamp: '2026-11-04T16:00:00-03:00' },
    { task_id: 'llamado', time_spent_min: 5, status: 'done', notes: '', timestamp: '2026-11-04T17:00:00-03:00' },
  ] };
  assert.equal(regenLogMd(log, SPANISH), [
    '---', 'kind: log', 'layer: date', '---', '# Log 2026-11-04', '',
    '## pos — Arreglar tickets', '- 10:12 · done · 60min', '- uno / dos', '',
    '## cotizar — Cotizar', '- 16:00 · partial · 30min', '',
    '## llamado — (not in plan)', '- 17:00 · done · 5min', '',
    '---', '**Summary**: 95min logged · 2 done · 1 partial · 0 deferred · 0 skipped', '',
    '**Modules:** [[ferr-ventas]] · [[cocina-eventos]]',
  ].join('\n'));
  assert.match(regenLogMd(log, null), /## pos — \(not in plan\)/);
});
