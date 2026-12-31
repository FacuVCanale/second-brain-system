const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { loadCategories, categoryOf } = require('./categories');

const EJEMPLO = path.resolve(__dirname, '..', 'examples', 'config.example.json');

test('sin config: prefijo del módulo, y otros si no hay módulo', () => {
  const cats = loadCategories(path.join(os.tmpdir(), 'no-existe', 'config.json'));
  assert.equal(categoryOf(cats, { a: { module: 'cocina-menu' } }, 'a'), 'cocina');
  assert.equal(categoryOf(cats, {}, 'cualquiera'), 'otros');
});

test('con config: categoría del plan, después módulo, después id', () => {
  const cats = loadCategories(EJEMPLO);
  const meta = { a: { category: 'del-plan', module: 'ferr-ventas' }, b: { module: 'ferr-ventas' }, c: {} };
  assert.equal(categoryOf(cats, meta, 'a'), 'del-plan');
  assert.equal(categoryOf(cats, meta, 'b'), 'carrera');
  assert.equal(categoryOf(cats, meta, 'c'), 'otros');
  assert.equal(categoryOf(cats, meta, 'Habilitacion-2026'), 'personal');
});

test('un config.json roto falla en vez de ignorarse', () => {
  const f = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'cats-')), 'config.json');
  fs.writeFileSync(f, '{');
  assert.throws(() => loadCategories(f));
});
