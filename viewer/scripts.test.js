// node --test viewer/     The Node scripts of scripts/ and examples/, each run on a copy of the repo with invented data.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const REPO = path.resolve(__dirname, '..');
const TODAY = new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10);

function copyRepo(t, files = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'planner-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.cpSync(path.join(REPO, 'vocabulary.json'), path.join(dir, 'vocabulary.json'));
  for (const folder of ['viewer', 'scripts', 'examples']) {
    fs.cpSync(path.join(REPO, folder), path.join(dir, folder), { recursive: true, filter: (f) => fs.statSync(f).isDirectory() || f.endsWith('.js') });
  }
  for (const [file, data] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(dir, file)), { recursive: true });
    fs.writeFileSync(path.join(dir, file), typeof data === 'string' ? data : JSON.stringify(data));
  }
  const read = (file) => fs.readFileSync(path.join(dir, file), 'utf8');
  const run = (script, args = [], env = {}) => execFileSync(process.execPath, [path.join(dir, script), ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], env: { ...process.env, ...env } });
  return { dir, read, run };
}

test('calibration: the same factor with a plan and a config in either language', (t) => {
  const log = { date: TODAY, entries: [{ task_id: 'a', time_spent_min: 90, status: 'done' }, { task_id: 'b', time_spent_min: 30, status: 'done' }] };
  const blocks = [{ task_id: 'a', estimated_hours: 1 }, { task_id: 'b', category: 'personal', estimated_hours: 1 }];
  const lane = [{ task_id: 'c', module: 'ferr-ventas' }];
  const results = [
    [{ carriles: lane }, { categorias: { por_task_id: [['^a$', 'carrera']], tipo: { carrera: 'dev' } } }],
    [{ lanes: lane }, { categories: { by_task_id: [['^a$', 'carrera']], type: { carrera: 'dev' } } }],
  ].map(([words, config]) => JSON.parse(copyRepo(t, {
    [`plans/${TODAY}.json`]: { date: TODAY, blocks, ...words }, [`log/${TODAY}.json`]: log, 'state/config.json': config,
  }).run('scripts/calibration.js')));
  assert.deepEqual(results[0], results[1]);
  assert.deepEqual(results[0].by_category.map((c) => [c.category, c.factor]), [['carrera', 1.5], ['personal', 0.5]]);
  assert.deepEqual(results[0].cat_type, { carrera: 'dev' });
});

test('backfill-graph: completes what is missing, and a note with the Spanish footer is left as it was', (t) => {
  const spanish = '---\ntipo: plan\ncapa: fecha\n---\n# Plan\n\n**Módulos del día:** [[ferr-ventas]]\n';
  const { read, run } = copyRepo(t, {
    'plans/2026-11-03.json': { blocks: [{ task_id: 'a', module: 'ferr-ventas' }] },
    'plans/2026-11-03.md': spanish,
    'log/2026-11-03.json': { entries: [{ task_id: 'a', module: 'ferr-ventas' }, { task_id: 'b' }, { task_id: 'sin-mapa' }] },
    'log/2026-11-03.md': '# Log 2026-11-03\n',
    'state/task-module-map.json': { b: 'cocina-menu' },
  });
  const out = run('scripts/backfill-graph.js');
  assert.match(out, /Scanned 2 \.md · modified 1\./);
  assert.match(out, / {2}- sin-mapa/);
  const done = '---\nkind: log\nlayer: date\n---\n# Log 2026-11-03\n\n**Modules:** [[ferr-ventas]] · [[cocina-menu]]\n';
  assert.equal(read('log/2026-11-03.md'), done);
  assert.equal(read('plans/2026-11-03.md'), spanish);
  assert.match(run('scripts/backfill-graph.js'), /modified 0\./);
  assert.equal(read('log/2026-11-03.md'), done);
});

test('git-day-scan: one proposal per repo, with the date of the template in either language', (t) => {
  const { dir, run } = copyRepo(t, {
    'state/repo-map.json': {
      author_emails: ['ana@example.com'],
      repos: { aurora: { task_id_template: 'ad-hoc-aurora-<fecha>', module: 'aurora-app' }, faro: { task_id_template: 'ad-hoc-faro-<date>', module: 'faro' } },
      default_template: 'ad-hoc-<repo>-<fecha>',
    },
  });
  const env = { GIT_CONFIG_GLOBAL: '/dev/null', GIT_CONFIG_SYSTEM: '/dev/null' };
  for (const repo of ['aurora', 'faro', 'Globex']) {
    const at = path.join(dir, 'code', repo);
    fs.mkdirSync(at, { recursive: true });
    const git = (...args) => execFileSync('git', ['-C', at, '-c', 'user.name=Ana', '-c', 'user.email=ana@example.com', ...args], {
      stdio: 'ignore', env: { ...process.env, ...env, GIT_AUTHOR_DATE: '2026-11-04T10:00:00-03:00', GIT_COMMITTER_DATE: '2026-11-04T10:00:00-03:00' },
    });
    git('init');
    git('commit', '--allow-empty', '-m', 'first');
  }
  const { proposals } = JSON.parse(run('scripts/git-day-scan.js', ['2026-11-04', '--no-github', '--code-dir', path.join(dir, 'code')], env));
  assert.deepEqual(proposals.map((p) => [p.repo, p.task_id, p.module]).sort(), [
    ['Globex', 'ad-hoc-globex-2026-11-04', null], ['aurora', 'ad-hoc-aurora-2026-11-04', 'aurora-app'], ['faro', 'ad-hoc-faro-2026-11-04', 'faro'],
  ]);
  assert.equal(proposals.find((p) => p.repo === 'faro').notes, 'faro (1 commits 10:00–10:00: first). [estimated time, correct it if needed]');
});

test('token-usage: a labels file with the orchestrator key in Spanish still matches', (t) => {
  const uuid = '11112222-3333-4444-5555-666677778888';
  const { dir, run } = copyRepo(t, {
    [`.claude/projects/p/${uuid}.jsonl`]: JSON.stringify({ type: 'assistant', timestamp: '2026-11-04T10:00:00Z', message: { id: 'm1', model: 'x', usage: { input_tokens: 10, output_tokens: 5 } } }),
    'labels.json': { groups: { 'orquestador 11112222': { kind: 'build', m_equiv: 1 } } },
  });
  const out = JSON.parse(run('scripts/token-usage.js', ['--claude-session', uuid, '--labels', path.join(dir, 'labels.json')], { HOME: dir }));
  assert.equal(out.groups[0].key, 'orchestrator 11112222');
  assert.deepEqual(out.unlabeled, []);
  assert.equal(out.by_kind[0].total_per_m_equiv, 15);
});

test('seed-history: the days it generates are read by the calibration', (t) => {
  const { dir, read, run } = copyRepo(t);
  run('examples/seed-history.js', ['10']);
  assert.equal(fs.readdirSync(path.join(dir, 'plans')).length, 10);
  assert.match(read(`log/${TODAY}.md`), /\*\*Summary\*\*: \d+min logged · /);
  assert.ok(JSON.parse(run('scripts/calibration.js')).by_category.length > 0);
});
