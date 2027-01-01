const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { loadCategories, categoryOf } = require('./categories');

const EXAMPLE = path.resolve(__dirname, '..', 'examples', 'config.example.json');

test('without config: the module prefix, and other if there is no module', () => {
  const cats = loadCategories(path.join(os.tmpdir(), 'does-not-exist', 'config.json'));
  assert.equal(categoryOf(cats, { a: { module: 'kitchen-menu' } }, 'a'), 'kitchen');
  assert.equal(categoryOf(cats, {}, 'anything'), 'other');
});

test('with config: the category in the plan, then the module, then the id', () => {
  const cats = loadCategories(EXAMPLE);
  const meta = { a: { category: 'from-the-plan', module: 'store-sales' }, b: { module: 'store-sales' }, c: {} };
  assert.equal(categoryOf(cats, meta, 'a'), 'from-the-plan');
  assert.equal(categoryOf(cats, meta, 'b'), 'career');
  assert.equal(categoryOf(cats, meta, 'c'), 'other');
  assert.equal(categoryOf(cats, meta, 'Permit-2026'), 'personal');
});

test('a config.json with the Spanish keys gives the same categories, and the names stay as the user wrote them', () => {
  const f = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'cats-')), 'config.json');
  fs.writeFileSync(f, JSON.stringify({
    categorias: {
      por_modulo: { ferr: 'carrera' },
      por_task_id: [['habilitacion|seguro', 'trámites'], ['^suelta', 'otros']],
      tipo: { carrera: 'dev', 'trámites': 'admin' },
    },
  }));
  const cats = loadCategories(f);
  assert.deepEqual(cats.type, { carrera: 'dev', 'trámites': 'admin' });
  assert.equal(categoryOf(cats, { b: { module: 'ferr-ventas' } }, 'b'), 'carrera');
  assert.equal(categoryOf(cats, {}, 'Habilitacion-2026'), 'trámites');
  assert.equal(categoryOf(cats, {}, 'suelta-uno'), 'other'); // the same bucket as what matches no rule
  assert.equal(categoryOf(cats, {}, 'cualquiera'), 'other');
});

test('a broken config.json fails instead of being ignored', () => {
  const f = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'cats-')), 'config.json');
  fs.writeFileSync(f, '{');
  assert.throws(() => loadCategories(f));
});
