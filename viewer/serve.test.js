// node --test viewer/
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const http = require('http');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');
const { upsertEntry } = require('./log-utils');

function request(port, { method = 'GET', route = '/api/dates', headers = {}, body } = {}) {
  return new Promise((ok, fail) => {
    const req = http.request({ host: '127.0.0.1', port, method, path: route, headers }, (res) => {
      let text = '';
      res.setEncoding('utf8');
      res.on('data', (c) => (text += c));
      res.on('end', () => ok({ status: res.statusCode, cors: res.headers['access-control-allow-origin'], text }));
    });
    req.on('error', fail);
    req.end(body);
  });
}

async function start(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'viewer-'));
  const env = { ...process.env, PLANNER_DIR: dir, PORT: '0' };
  delete env.HOST;
  const srv = spawn(process.execPath, [path.join(__dirname, 'serve.js')], { env });
  t.after(() => { srv.kill(); fs.rmSync(dir, { recursive: true, force: true }); });
  const port = await new Promise((ok) => srv.stdout.on('data', (d) => {
    const m = String(d).match(/localhost:(\d+)/);
    if (m) ok(Number(m[1]));
  }));
  return { dir, port };
}

test('the viewer serves only this machine and its own page', async (t) => {
  const { dir, port } = await start(t);

  const { status, cors } = await request(port);
  assert.deepEqual({ status, cors }, { status: 200, cors: undefined });
  assert.equal((await request(port, { headers: { origin: `http://127.0.0.1:${port}` } })).status, 200);
  assert.equal((await request(port, { headers: { host: 'other-page.example' } })).status, 403);

  const post = { method: 'POST', route: '/api/log/2026-11-04', body: JSON.stringify({ task_id: 'a', time_spent_min: 5 }) };
  assert.equal((await request(port, { ...post, headers: { origin: 'https://other-page.example' } })).status, 403);
  assert.equal(fs.existsSync(path.join(dir, 'log', '2026-11-04.json')), false);
  assert.equal((await request(port, post)).status, 200);
  assert.equal(fs.existsSync(path.join(dir, 'log', '2026-11-04.json')), true);

  const external = Object.values(os.networkInterfaces()).flat().filter((i) => i.family === 'IPv4' && !i.internal);
  for (const { address } of external) {
    await assert.rejects(new Promise((ok, fail) => {
      http.get({ host: address, port, path: '/api/dates', timeout: 1000 }, ok).on('error', fail).on('timeout', function cut() { this.destroy(new Error('timeout')); });
    }));
  }
});

test('a broken log for the day is not overwritten', async (t) => {
  const { dir, port } = await start(t);
  const file = path.join(dir, 'log', '2026-11-04.json');
  fs.mkdirSync(path.dirname(file));
  fs.writeFileSync(file, '{ broken');
  const post = { method: 'POST', route: '/api/log/2026-11-04', body: JSON.stringify({ task_id: 'a', time_spent_min: 5 }) };
  assert.equal((await request(port, post)).status, 500);
  assert.equal(fs.readFileSync(file, 'utf8'), '{ broken');
  assert.equal((await request(port, { route: post.route })).status, 500);
});

test('a request that fails leaves nothing half saved and does not bring the server down', async (t) => {
  const { dir, port } = await start(t);
  const post = (body) => request(port, { method: 'POST', route: '/api/log/2026-11-04', body: JSON.stringify(body) });
  assert.equal((await post(null)).status, 400);
  const log = path.join(dir, 'log');
  const read = () => fs.readFileSync(path.join(log, '2026-11-04.json'), 'utf8');
  assert.equal((await post({ task_id: 'a', time_spent_min: 5 })).status, 200);
  const before = read();
  fs.chmodSync(log, 0o555);
  assert.equal((await post({ task_id: 'a', time_spent_min: 5 })).status, 500);
  fs.chmodSync(log, 0o755);
  assert.equal(read(), before);
  assert.deepEqual(fs.readdirSync(log).sort(), ['2026-11-04.json', '2026-11-04.md']);

  const target = path.join(dir, 'elsewhere.json');
  fs.renameSync(path.join(log, '2026-11-04.json'), target);
  fs.chmodSync(target, 0o600);
  fs.symlinkSync(target, path.join(log, '2026-11-04.json'));
  assert.equal((await post({ task_id: 'a', time_spent_min: 1 })).status, 200);
  assert.ok(fs.lstatSync(path.join(log, '2026-11-04.json')).isSymbolicLink());
  assert.equal(fs.statSync(target).mode & 0o777, 0o600);
  assert.equal(JSON.parse(read()).entries[0].time_spent_min, 6);

  const long = '€'.repeat(60000);
  assert.equal((await post({ task_id: 'b', notes: long })).status, 200);
  assert.equal(JSON.parse(read()).entries[1].notes, long);

  fs.writeFileSync(path.join(log, `${new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10)}.json`), 'null');
  assert.equal((await request(port, { route: '/api/stats' })).status, 200);
});

test('data in Spanish reaches the browser with the words in English and the texts as they are', async (t) => {
  const { dir, port } = await start(t);
  const today = new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10);
  const write = (file, data) => {
    fs.mkdirSync(path.dirname(path.join(dir, file)), { recursive: true });
    fs.writeFileSync(path.join(dir, file), typeof data === 'string' ? data : JSON.stringify(data));
  };
  write(`plans/${today}.json`, {
    date: today,
    blocks: [{ start: '09:00', end: '11:00', title: 'Armar el menú', task_id: 'menu', category: 'cocina', estimated_hours: 2 }],
    must_dos: [{ title: '[Hábito] Revisar el mail' }],
    carriles: [{ lane: 'emergente', title: 'Cotizar', task_id: 'cotizar', module: 'ferr-ventas' }],
    alertas: [{ kind: 'bloqueador', text: 'Falta el comprobante' }],
    proximos_anclas: [{ date: '2026-12-01', text: 'Entrega' }],
  });
  write(`log/${today}.json`, { date: today, entries: [{ task_id: 'menu', time_spent_min: 60, status: 'done' }, { task_id: 'cotizar', time_spent_min: 30, status: 'partial' }] });
  write('state/config.json', { categorias: { por_modulo: { ferr: 'carrera' } } });
  write('state/tasks.md', fs.readFileSync(path.join(__dirname, '..', 'scripts', 'tests', 'fixtures', 'state-es', 'tasks.md'), 'utf8'));
  const get = async (route) => JSON.parse((await request(port, { route })).text);

  const plan = await get(`/api/plan/${today}`);
  assert.equal(plan.must_dos[0].title, '[Habit] Revisar el mail');
  assert.equal(plan.lanes[0].lane, 'urgent');
  assert.deepEqual(plan.alerts, [{ kind: 'blocker', text: 'Falta el comprobante' }]);
  assert.deepEqual(plan.upcoming, [{ date: '2026-12-01', text: 'Entrega' }]);

  const stats = await get('/api/stats?days=7');
  assert.deepEqual(stats.by_category.map((c) => [c.category, c.real_min]), [['cocina', 60], ['carrera', 30]]); // the lane's module counts
  assert.deepEqual(stats.factor_by_category, [{ category: 'cocina', estimated_min: 120, actual_min: 60, factor: 0.5 }]);
  assert.match(stats.by_weekday[0].weekday, /^(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day$/);

  const tasks = await get('/api/tasks');
  assert.equal(tasks.projects[0].milestones[0].priority, 'must');
  assert.deepEqual(tasks.unsorted, ['Suelta']);

  await request(port, { method: 'POST', route: `/api/log/${today}`, body: JSON.stringify({ task_id: 'cotizar', time_spent_min: 5 }) });
  const md = fs.readFileSync(path.join(dir, 'log', `${today}.md`), 'utf8');
  assert.match(md, /^---\nkind: log\nlayer: date\n---\n/);
  assert.match(md, /^## cotizar — Cotizar$/m);
  assert.match(md, /\*\*Summary\*\*: 95min logged · 1 done · 1 partial · 0 deferred · 0 skipped\n\n\*\*Modules:\*\* \[\[ferr-ventas\]\]$/);
});

test('the time never goes negative', () => {
  const log = { entries: [] };
  upsertEntry(log, { task_id: 'a', time_spent_min: 10 });
  upsertEntry(log, { task_id: 'a', time_spent_min: -50 });
  assert.equal(log.entries[0].time_spent_min, 0);
  log.entries[0].time_spent_min = '45min'; // editing only the note leaves a time it can't read alone
  upsertEntry(log, { task_id: 'a', time_spent_min: 0, notes: 'x' });
  assert.equal(log.entries[0].time_spent_min, '45min');
});

test('notes add up, and editing in the viewer does not overwrite what came in some other way', () => {
  const note = (initial, entry) => {
    const log = { entries: [] };
    upsertEntry(log, { task_id: 'a', time_spent_min: 10, status: 'done', notes: initial });
    upsertEntry(log, { task_id: 'a', time_spent_min: 0, ...entry });
    assert.equal(log.entries[0].status, 'done');
    return log.entries[0].notes;
  };
  assert.equal(note('one', { notes: 'two' }), 'one\ntwo');
  assert.equal(note('one', {}), 'one');
  assert.equal(note('one\ntwo', { notes: 'one', notes_base: 'one\ntwo' }), 'one');     // shorten
  assert.equal(note('one', { notes: '', notes_base: 'one' }), '');                      // empty
  assert.equal(note('one\nfrom the chat', { notes: 'ONE', notes_base: 'one' }), 'ONE\nfrom the chat');
  assert.equal(note('from the chat', { notes: 'mine', notes_base: '' }), 'mine\nfrom the chat');
  assert.equal(note('one, call', { notes: 'two', notes_base: 'one' }), 'one, call\ntwo');
  assert.equal(note('one\nB1', { notes: 'one\nA1', notes_base: 'one\nA0' }), 'one\nB1\nA1');
  assert.equal(note('X\nA', { notes: 'X\nA', notes_base: 'X' }), 'X\nA');
  assert.equal(note('other', { notes: 'a\n\nb', notes_base: 'one' }), 'other\na\n\nb');
  assert.equal(note('\none', { notes: 'two', notes_base: '\none' }), 'two');
  assert.equal(note('a\r\nb', { notes: '', notes_base: 'a\r\nb' }), '');
  assert.equal(note('other', { notes: 'mine', notes_base: 'one' }), 'other\nmine');         // it changed whole: both stay
});
