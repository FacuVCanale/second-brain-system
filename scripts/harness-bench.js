#!/usr/bin/env node
// cc-life-planner — piloto de harness: mismas tareas, mismo modelo, `codex exec` vs Unreal Agent.
// El diseño y el veredicto se pre-registran en bench/<piloto>/prereg.md (local: bench/ no se commitea).
//
// Uso:
//   node scripts/harness-bench.js --tasks bench/<piloto>/tasks.json --out bench/<piloto>/runs-1 \
//     [--only <task-id>] [--reps N] [--min-quota-left 10] [--dry-run] [--model M] [--effort E] \
//     [--w-fresh 1] [--w-cache 0.1] [--w-output 8] [--timeout-min 60] \
//     [--codex-bin codex] [--unreal-bin ~/go/bin/unreal-agent-runner]
//
// Por tarea × repetición × harness (el orden de los harness alterna por repetición) crea un worktree
// desacoplado del repo en el commit fijado para esa tarea, corre el harness ahí, guarda la respuesta
// final y mide tokens desde los registros del propio harness (rollout de Codex; sesión de Unreal),
// con scripts/token-usage.js. El worktree sólo tiene código y se borra al terminar; todo resultado
// vive en --out.
//
// Salida en --out:
//   commits.json                 commit de cada repo, fijado en la primera corrida (reanudar no lo mueve)
//   runs/<id>/metrics.json       harness, tarea, rep, exit, wall_s, respuestas, tokens, cost_units
//   runs/<id>/answer.md          respuesta final; stdout.jsonl y stderr.txt del harness
//   runs/<id>/error.json         corrida fallida (no cuenta como hecha: se reintenta al reanudar)
//   summary.json                 por tarea: mediana y total de cost_units por harness, ratio
//                                unreal/codex; mediana de los ratios. También sobre tokens totales.
//   blind/<task>-<letra>.md      respuestas con etiqueta aleatoria, para calificar a ciegas
//   blind-key.json               etiqueta → corrida. Las etiquetas ya asignadas no se reasignan.
//
// cost_units = w_fresh·input_fresh + w_cache·cache_read + w_output·output (output incluye razonamiento).
// Reanudable: una corrida con metrics.json se saltea. Antes de cada corrida mira la última muestra de
// cuota semanal de Codex (~/.codex/sessions); si queda menos que --min-quota-left, corta limpio.
// Unreal no escribe en ~/.codex/sessions: su consumo aparece en la cuota recién en la siguiente
// muestra de una corrida de Codex.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn, spawnSync, execFileSync } = require('child_process');
const { codexFiles, codexThread, unrealSession, median } = require('./token-usage');

function args(name) { const out = []; process.argv.forEach((a, i) => { if (a === name) out.push(process.argv[i + 1]); }); return out; }
function arg(name, def) { const v = args(name); return v.length ? v[v.length - 1] : def; }
function flag(name) { return process.argv.includes(name); }
const expand = (p) => (p.startsWith('~') ? path.join(os.homedir(), p.slice(1)) : p);
const readJson = (f, def) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return def; } };
const writeJson = (f, v) => fs.writeFileSync(f, JSON.stringify(v, null, 2) + '\n');
const fmt = (s) => { s = Math.round(s); return s >= 3600 ? `${Math.floor(s / 3600)}h${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}m` : `${Math.floor(s / 60)}m${String(s % 60).padStart(2, '0')}s`; };

const HARNESSES = ['codex', 'unreal'];

// ---------- cuota ----------

// Última muestra de rate_limits de Codex. Pasado resets_at, la cuota se asume fresca.
function codexQuotaLeft() {
  const now = Date.now();
  let last = null;
  for (const f of codexFiles(now - 8 * 86400e3, now)) {
    for (const q of codexThread(f, 0, now).quota) if (!last || q.t > last.t) last = q;
  }
  if (!last) return { left: null, sample: null };
  if (now > last.resets_at * 1000) return { left: 100, sample: last, reset_passed: true };
  return { left: 100 - last.used, sample: last };
}

// ---------- corridas ----------

function runLogged(cmd, argv, opts, dir, timeoutMs) {
  const out = fs.openSync(path.join(dir, 'stdout.jsonl'), 'w');
  const err = fs.openSync(path.join(dir, 'stderr.txt'), 'w');
  const t0 = Date.now();
  const r = spawnSync(cmd, argv, { ...opts, stdio: ['ignore', out, err], timeout: timeoutMs });
  fs.closeSync(out); fs.closeSync(err);
  return { exit: r.status, signal: r.signal, error: r.error?.message ?? null, wall_s: (Date.now() - t0) / 1000 };
}

function findRollout(threadId, t0) {
  for (const f of codexFiles(t0, Date.now())) if (f.endsWith(`-${threadId}.jsonl`)) return f;
  return null;
}

function runCodex(ctx, wt, dir) {
  const answerFile = path.join(dir, 'answer.md');
  const t0 = Date.now();
  const r = runLogged(ctx.codexBin, [
    'exec', '-m', ctx.model, '-c', `model_reasoning_effort=${ctx.effort}`, '-s', 'read-only', '--json',
    '-C', wt, '--skip-git-repo-check', '-o', answerFile, ctx.prompt,
  ], {}, dir, ctx.timeoutMs);
  let threadId = null;
  for (const line of fs.readFileSync(path.join(dir, 'stdout.jsonl'), 'utf8').split('\n')) {
    try { const d = JSON.parse(line); if (d.type === 'thread.started') { threadId = d.thread_id; break; } } catch { /* no JSON */ }
  }
  const rollout = threadId && findRollout(threadId, t0);
  const th = rollout ? codexThread(rollout, 0, Infinity) : null;
  return {
    ...r, thread_id: threadId, rollout, usage: th?.usage ?? [],
    model_seen: th?.model ?? null, effort_seen: th?.effort ?? null,
    answer: fs.existsSync(answerFile) ? fs.readFileSync(answerFile, 'utf8') : null,
  };
}

function runUnreal(ctx, wt, dir) {
  const sessions = path.join(dir, 'sessions');
  const logs = path.join(dir, 'logs');
  fs.mkdirSync(sessions, { recursive: true }); fs.mkdirSync(logs, { recursive: true });
  const request = JSON.stringify({ prompt: ctx.prompt, model: ctx.model, thinking_level: ctx.effort });
  const r = runLogged(ctx.unrealBin, ['-workspace', wt, '-session-directory', sessions, '-log-directory', logs, request], {
    cwd: wt,
    env: { ...process.env, UNREAL_HARNESS_LLM_PROVIDER: 'openai-codex', UNREAL_HARNESS_LLM_MODEL: ctx.model },
  }, dir, ctx.timeoutMs);
  const usage = [];
  let answer = null;
  for (const f of fs.readdirSync(sessions).filter((x) => x.endsWith('.session.jsonl')).sort()) {
    const s = unrealSession(path.join(sessions, f), 0, Infinity);
    usage.push(...s.usage);
    if (s.answer) answer = s.answer;
  }
  if (answer !== null) fs.writeFileSync(path.join(dir, 'answer.md'), answer);
  return { ...r, usage, answer };
}

function tokens(usage, w) {
  const t = { input_fresh: 0, cache_read: 0, output: 0 };
  for (const u of usage) { t.input_fresh += u.input_fresh; t.cache_read += u.cache_read; t.output += u.output; }
  t.total = t.input_fresh + t.cache_read + t.output;
  const cost = w.fresh * t.input_fresh + w.cache * t.cache_read + w.output * t.output;
  return { tokens: t, cost_units: Math.round(cost * 10) / 10 };
}

// ---------- resumen y ciego ----------

function summarize(out, tasks, w) {
  const runsDir = path.join(out, 'runs');
  const all = fs.existsSync(runsDir) ? fs.readdirSync(runsDir).map((id) => readJson(path.join(runsDir, id, 'metrics.json'), null)).filter(Boolean) : [];
  const perTask = {};
  const ratios = [];
  const ratiosTotal = [];
  for (const t of tasks) {
    const e = { harness: {} };
    for (const h of HARNESSES) {
      const rs = all.filter((m) => m.task === t.id && m.harness === h).sort((a, b) => a.rep - b.rep);
      e.harness[h] = {
        runs: rs.length,
        cost_units: rs.map((m) => m.cost_units),
        cost_units_median: rs.length ? median(rs.map((m) => m.cost_units)) : null,
        cost_units_total: rs.reduce((s, m) => s + m.cost_units, 0),
        tokens_total_median: rs.length ? median(rs.map((m) => m.tokens.total)) : null,
      };
    }
    const c = e.harness.codex, u = e.harness.unreal;
    e.ratio_unreal_codex = c.cost_units_median && u.cost_units_median !== null ? u.cost_units_median / c.cost_units_median : null;
    e.ratio_tokens_total = c.tokens_total_median && u.tokens_total_median !== null ? u.tokens_total_median / c.tokens_total_median : null;
    if (e.ratio_unreal_codex !== null) ratios.push(e.ratio_unreal_codex);
    if (e.ratio_tokens_total !== null) ratiosTotal.push(e.ratio_tokens_total);
    perTask[t.id] = e;
  }
  const summary = {
    generated_at: new Date().toISOString(), weights: w, runs: all.length, tasks: perTask,
    median_of_ratios: ratios.length ? median(ratios) : null,
    median_of_ratios_tokens_total: ratiosTotal.length ? median(ratiosTotal) : null,
    tasks_with_ratio: ratios.length,
  };
  writeJson(path.join(out, 'summary.json'), summary);

  // Ciego: cada respuesta nueva recibe una letra libre al azar; las ya asignadas se conservan.
  const keyFile = path.join(out, 'blind-key.json');
  const key = readJson(keyFile, {});
  const blind = path.join(out, 'blind');
  fs.mkdirSync(blind, { recursive: true });
  const assigned = new Set(Object.values(key));
  for (const t of tasks) {
    const used = new Set(Object.keys(key).filter((k) => k.startsWith(`${t.id}-`)).map((k) => k.slice(t.id.length + 1)));
    const pending = all.filter((m) => m.task === t.id && !assigned.has(m.run_id) && fs.existsSync(path.join(runsDir, m.run_id, 'answer.md')));
    const free = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').filter((l) => !used.has(l));
    for (const m of pending) {
      const l = free.splice(Math.floor(Math.random() * free.length), 1)[0];
      key[`${t.id}-${l}`] = m.run_id;
      fs.copyFileSync(path.join(runsDir, m.run_id, 'answer.md'), path.join(blind, `${t.id}-${l}.md`));
    }
  }
  writeJson(keyFile, key);
  return summary;
}

// ---------- main ----------

function main() {
  const tasksFile = arg('--tasks');
  const out = arg('--out');
  if (!tasksFile || !out) throw new Error('faltan --tasks y --out');
  const spec = JSON.parse(fs.readFileSync(tasksFile, 'utf8'));
  const only = arg('--only');
  const tasks = spec.tasks.filter((t) => !only || t.id === only);
  if (!tasks.length) throw new Error(`no hay tareas${only ? ` con id ${only}` : ''}`);
  const reps = Number(arg('--reps', spec.reps ?? 1));
  const minLeft = Number(arg('--min-quota-left', 10));
  const dry = flag('--dry-run');
  const w = { fresh: Number(arg('--w-fresh', 1)), cache: Number(arg('--w-cache', 0.1)), output: Number(arg('--w-output', 8)) };
  const base = {
    model: arg('--model', spec.model), effort: arg('--effort', spec.effort),
    timeoutMs: Number(arg('--timeout-min', 60)) * 60e3,
    codexBin: expand(arg('--codex-bin', 'codex')),
    unrealBin: expand(arg('--unreal-bin', '~/go/bin/unreal-agent-runner')),
  };
  if (!base.model || !base.effort) throw new Error('model y effort: en tasks.json o por --model/--effort');

  const outAbs = path.resolve(out);
  fs.mkdirSync(path.join(outAbs, 'runs'), { recursive: true });

  // Commit fijado por repo: la primera vez es su HEAD; al reanudar se reusa.
  const commitsFile = path.join(outAbs, 'commits.json');
  const commits = readJson(commitsFile, {});
  for (const t of tasks) {
    const repo = expand(t.repo);
    commits[repo] ??= execFileSync('git', ['-C', repo, 'rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
  }
  if (!dry) writeJson(commitsFile, commits);

  const plan = [];
  for (let rep = 1; rep <= reps; rep++) {
    const order = rep % 2 ? HARNESSES : [...HARNESSES].reverse();
    for (const t of tasks) for (const h of order) plan.push({ task: t, rep, harness: h, id: `${t.id}-r${rep}-${h}` });
  }

  if (dry) {
    for (const p of plan) {
      const done = fs.existsSync(path.join(outAbs, 'runs', p.id, 'metrics.json'));
      console.log(`${done ? 'hecha ' : 'correr'} ${p.id}  repo=${expand(p.task.repo)}@${commits[expand(p.task.repo)].slice(0, 8)}`);
    }
    const q = codexQuotaLeft();
    console.log(`modelo ${base.model}/${base.effort} · cuota Codex restante ${q.left ?? '?'}% (mínimo ${minLeft}%)`);
    return;
  }

  // Que la Mac no suspenda mientras corre el bench; caffeinate se suelta solo cuando este proceso termina.
  if (process.platform === 'darwin') spawn('caffeinate', ['-i', '-w', String(process.pid)], { stdio: 'ignore', detached: true }).unref();

  const pending = plan.filter((p) => !fs.existsSync(path.join(outAbs, 'runs', p.id, 'metrics.json')));
  const t0 = Date.now();
  let i = 0;
  let aborted = null;
  for (const p of pending) {
    i += 1;
    const q = codexQuotaLeft();
    if (q.left !== null && q.left < minLeft) {
      aborted = `cuota Codex restante ${q.left}% < ${minLeft}%`;
      console.error(`corte: ${aborted}; ${pending.length - i + 1} corridas sin hacer. Reanudá con el mismo comando.`);
      break;
    }
    const elapsed = (Date.now() - t0) / 1000;
    const eta = i > 1 ? fmt((elapsed / (i - 1)) * (pending.length - i + 1)) : '?';
    console.error(`[${i}/${pending.length}] (${Math.round(((i - 1) / pending.length) * 100)}%) · ${fmt(elapsed)} · ETA ${eta} · ${p.id} · cuota ${q.left ?? '?'}%`);

    const repo = expand(p.task.repo);
    const commit = commits[repo];
    const dir = path.join(outAbs, 'runs', p.id);
    fs.mkdirSync(dir, { recursive: true });
    fs.rmSync(path.join(dir, 'error.json'), { force: true });
    const wt = path.join(outAbs, 'wt', p.id);
    fs.rmSync(wt, { recursive: true, force: true });
    spawnSync('git', ['-C', repo, 'worktree', 'prune']);
    execFileSync('git', ['-C', repo, 'worktree', 'add', '--detach', wt, commit], { stdio: 'ignore' });
    let r;
    let modified = null;
    try {
      const ctx = { ...base, prompt: p.task.prompt };
      r = p.harness === 'codex' ? runCodex(ctx, wt, dir) : runUnreal(ctx, wt, dir);
      modified = execFileSync('git', ['-C', wt, 'status', '--porcelain'], { encoding: 'utf8' }).split('\n').filter(Boolean);
    } finally {
      spawnSync('git', ['-C', repo, 'worktree', 'remove', '--force', wt]);
    }

    const m = {
      run_id: p.id, harness: p.harness, task: p.task.id, rep: p.rep, repo, commit,
      model: base.model, effort: base.effort, started_at: new Date(Date.now() - r.wall_s * 1000).toISOString(),
      exit_code: r.exit, signal: r.signal, spawn_error: r.error, wall_s: Math.round(r.wall_s * 10) / 10,
      responses: r.usage.length, ...tokens(r.usage, w), weights: w,
      answer_chars: r.answer?.length ?? 0, modified_files: modified,
      ...(p.harness === 'codex' ? { thread_id: r.thread_id, rollout: r.rollout, model_seen: r.model_seen, effort_seen: r.effort_seen } : {}),
    };
    if (r.exit === 0 && r.answer && r.usage.length) writeJson(path.join(dir, 'metrics.json'), m);
    else {
      writeJson(path.join(dir, 'error.json'), m);
      console.error(`  falló ${p.id}: exit=${r.exit} signal=${r.signal} respuestas=${r.usage.length} answer=${!!r.answer} (ver ${dir})`);
    }
  }
  if (!aborted) console.error(`[${pending.length}/${pending.length}] (100%) · ${fmt((Date.now() - t0) / 1000)}`);
  const s = summarize(outAbs, tasks, w);
  console.log(JSON.stringify({ runs: s.runs, planned: plan.length, aborted, median_of_ratios: s.median_of_ratios, summary: path.join(outAbs, 'summary.json') }, null, 2));
}

try { main(); } catch (e) { console.error(`harness-bench: ${e.message}`); process.exit(1); }
