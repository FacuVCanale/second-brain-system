// node --test viewer/
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { parseTasks, parseTask, parseEspera } = require('./tasks-parser');

test('tarea en espera: quién, qué y desde, sin ensuciar el título', () => {
  const t = parseTask('- [ ] Pintar la vidriera — esperando a Acme (traen la escalera) desde 2026-11-02 (id: vidriera) — vence 2026-11-09 — depende: otra-tarea, una-mas');
  assert.equal(t.title, 'Pintar la vidriera');
  assert.equal(t.id, 'vidriera');
  assert.deepEqual(t.espera, { quien: 'Acme', que: 'traen la escalera', desde: '2026-11-02' });
  assert.equal(t.vence, '2026-11-09');
  assert.deepEqual(t.depende, ['otra-tarea', 'una-mas']);
});

test('la espera también se lee si quedó después de la id, y sin fecha no se inventa', () => {
  const t = parseTask('- [ ] Hacer X (id: x) — esperando a Ana');
  assert.deepEqual(t.espera, { quien: 'Ana', que: null, desde: null });
  assert.equal(parseEspera('activo'), null);
});

test('formato viejo: depende en texto libre, nota suelta y raya en el título', () => {
  const t = parseTask('- [ ] Armar A — con B (id: a) — depende: que Ana acepte — est 8h — queda la mitad');
  assert.equal(t.title, 'Armar A — con B');
  assert.deepEqual(t.depende, []);
  assert.equal(t.depende_texto, 'que Ana acepte');
  assert.equal(t.est, '8h');
  assert.deepEqual(t.notas, ['queda la mitad']);
  assert.equal(t.espera, null);
});

test('milestone: cierra cuando, espera con texto detrás de la fecha, notas y sub-ítems', () => {
  const { projects, bandeja } = parseTasks([
    '# Proyectos', '_intro_', '## Local', '### Catálogo (id: ms-catalogo)',
    'prioridad: debería · estado: esperando a Ana (las fotos: cuáles van) desde 2026-11-02; sigue el resto · vence: — · nota: [[local-catalogo]]',
    'cierra cuando: el catálogo está impreso', 'contexto libre', 'próxima: escribirle',
    '- [ ] T1 (id: t1)', '  - punto uno', '  - punto dos', '- [x] T2 (id: t2)',
    '### Viejo (id: ms-viejo)', 'prioridad: debería · estado: activo · vence: 2027-01-01 · nota: —', 'próxima: algo',
    '## Bandeja', '- suelto',
  ].join('\n'));
  const [ms, viejo] = projects[0].milestones;
  assert.equal(ms.cierra_cuando, 'el catálogo está impreso');
  assert.deepEqual(ms.espera, { quien: 'Ana', que: 'las fotos: cuáles van', desde: '2026-11-02' });
  assert.equal(ms.nota, 'local-catalogo');
  assert.equal(ms.vence, null);
  assert.deepEqual(ms.notas, ['contexto libre']);
  assert.deepEqual(ms.tasks[0].subitems, ['punto uno', 'punto dos']);
  assert.equal(ms.tasks[1].done, true);
  assert.equal(viejo.cierra_cuando, null);
  assert.equal(viejo.espera, null);
  assert.deepEqual(bandeja, ['suelto']);
});

test('el ejemplo del repo cumple el formato', () => {
  const md = fs.readFileSync(path.join(__dirname, '..', 'examples', 'tasks.example.md'), 'utf8');
  const all = parseTasks(md).projects.flatMap((p) => p.milestones);
  assert.equal(all.length, 4);
  for (const ms of all) assert.ok(ms.cierra_cuando && ms.proxima && ms.prioridad && ms.estado, ms.id);
  assert.equal(all.flatMap((m) => m.tasks).filter((t) => t.espera).length, 1);
});
