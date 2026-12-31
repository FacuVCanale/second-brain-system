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

function pedir(port, { method = 'GET', ruta = '/api/dates', headers = {}, body } = {}) {
  return new Promise((ok, mal) => {
    const req = http.request({ host: '127.0.0.1', port, method, path: ruta, headers }, (res) => {
      res.resume();
      res.on('end', () => ok({ status: res.statusCode, cors: res.headers['access-control-allow-origin'] }));
    });
    req.on('error', mal);
    req.end(body);
  });
}

async function levantar(t) {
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

test('el viewer atiende sólo a esta máquina y a su propia página', async (t) => {
  const { dir, port } = await levantar(t);

  assert.deepEqual(await pedir(port), { status: 200, cors: undefined });
  assert.equal((await pedir(port, { headers: { origin: `http://127.0.0.1:${port}` } })).status, 200);
  assert.equal((await pedir(port, { headers: { host: 'otra-pagina.example' } })).status, 403);

  const post = { method: 'POST', ruta: '/api/log/2026-11-04', body: JSON.stringify({ task_id: 'a', time_spent_min: 5 }) };
  assert.equal((await pedir(port, { ...post, headers: { origin: 'https://otra-pagina.example' } })).status, 403);
  assert.equal(fs.existsSync(path.join(dir, 'log', '2026-11-04.json')), false);
  assert.equal((await pedir(port, post)).status, 200);
  assert.equal(fs.existsSync(path.join(dir, 'log', '2026-11-04.json')), true);

  const externas = Object.values(os.networkInterfaces()).flat().filter((i) => i.family === 'IPv4' && !i.internal);
  for (const { address } of externas) {
    await assert.rejects(new Promise((ok, mal) => {
      http.get({ host: address, port, path: '/api/dates', timeout: 1000 }, ok).on('error', mal).on('timeout', function corte() { this.destroy(new Error('timeout')); });
    }));
  }
});

test('un log del día roto no se pisa', async (t) => {
  const { dir, port } = await levantar(t);
  const file = path.join(dir, 'log', '2026-11-04.json');
  fs.mkdirSync(path.dirname(file));
  fs.writeFileSync(file, '{ roto');
  const post = { method: 'POST', ruta: '/api/log/2026-11-04', body: JSON.stringify({ task_id: 'a', time_spent_min: 5 }) };
  assert.equal((await pedir(port, post)).status, 500);
  assert.equal(fs.readFileSync(file, 'utf8'), '{ roto');
  assert.equal((await pedir(port, { ruta: post.ruta })).status, 500);
});

test('un pedido que falla no deja nada a medio guardar ni tira el servidor', async (t) => {
  const { dir, port } = await levantar(t);
  const post = (body) => pedir(port, { method: 'POST', ruta: '/api/log/2026-11-04', body: JSON.stringify(body) });
  assert.equal((await post(null)).status, 400);
  const log = path.join(dir, 'log');
  const leer = () => fs.readFileSync(path.join(log, '2026-11-04.json'), 'utf8');
  assert.equal((await post({ task_id: 'a', time_spent_min: 5 })).status, 200);
  const antes = leer();
  fs.chmodSync(log, 0o555);
  assert.equal((await post({ task_id: 'a', time_spent_min: 5 })).status, 500);
  fs.chmodSync(log, 0o755);
  assert.equal(leer(), antes);
  assert.deepEqual(fs.readdirSync(log).sort(), ['2026-11-04.json', '2026-11-04.md']);

  const destino = path.join(dir, 'aparte.json');
  fs.renameSync(path.join(log, '2026-11-04.json'), destino);
  fs.chmodSync(destino, 0o600);
  fs.symlinkSync(destino, path.join(log, '2026-11-04.json'));
  assert.equal((await post({ task_id: 'a', time_spent_min: 1 })).status, 200);
  assert.ok(fs.lstatSync(path.join(log, '2026-11-04.json')).isSymbolicLink());
  assert.equal(fs.statSync(destino).mode & 0o777, 0o600);
  assert.equal(JSON.parse(leer()).entries[0].time_spent_min, 6);

  const larga = '€'.repeat(60000);
  assert.equal((await post({ task_id: 'b', notes: larga })).status, 200);
  assert.equal(JSON.parse(leer()).entries[1].notes, larga);

  fs.writeFileSync(path.join(log, `${new Date(Date.now() - 3 * 3600 * 1000).toISOString().slice(0, 10)}.json`), 'null');
  assert.equal((await pedir(port, { ruta: '/api/stats' })).status, 200);
});

test('el tiempo no queda negativo', () => {
  const log = { entries: [] };
  upsertEntry(log, { task_id: 'a', time_spent_min: 10 });
  upsertEntry(log, { task_id: 'a', time_spent_min: -50 });
  assert.equal(log.entries[0].time_spent_min, 0);
  log.entries[0].time_spent_min = '45min'; // editar sólo la nota no toca un tiempo que no se entiende
  upsertEntry(log, { task_id: 'a', time_spent_min: 0, notes: 'x' });
  assert.equal(log.entries[0].time_spent_min, '45min');
});

test('las notas se suman, y editar en el viewer no pisa lo que entró por otra vía', () => {
  const nota = (inicial, entry) => {
    const log = { entries: [] };
    upsertEntry(log, { task_id: 'a', time_spent_min: 10, status: 'done', notes: inicial });
    upsertEntry(log, { task_id: 'a', time_spent_min: 0, ...entry });
    assert.equal(log.entries[0].status, 'done');
    return log.entries[0].notes;
  };
  assert.equal(nota('uno', { notes: 'dos' }), 'uno\ndos');
  assert.equal(nota('uno', {}), 'uno');
  assert.equal(nota('uno\ndos', { notes: 'uno', notes_base: 'uno\ndos' }), 'uno');     // acortar
  assert.equal(nota('uno', { notes: '', notes_base: 'uno' }), '');                      // vaciar
  assert.equal(nota('uno\ndel chat', { notes: 'UNO', notes_base: 'uno' }), 'UNO\ndel chat');
  assert.equal(nota('del chat', { notes: 'mía', notes_base: '' }), 'mía\ndel chat');
  assert.equal(nota('uno, llamar', { notes: 'dos', notes_base: 'uno' }), 'uno, llamar\ndos');
  assert.equal(nota('uno\nB1', { notes: 'uno\nA1', notes_base: 'uno\nA0' }), 'uno\nB1\nA1');
  assert.equal(nota('X\nA', { notes: 'X\nA', notes_base: 'X' }), 'X\nA');
  assert.equal(nota('otra', { notes: 'a\n\nb', notes_base: 'uno' }), 'otra\na\n\nb');
  assert.equal(nota('\nuno', { notes: 'dos', notes_base: '\nuno' }), 'dos');
  assert.equal(nota('a\r\nb', { notes: '', notes_base: 'a\r\nb' }), '');
  assert.equal(nota('otra', { notes: 'mía', notes_base: 'uno' }), 'otra\nmía');         // cambió entera: quedan las dos
});
