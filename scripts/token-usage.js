#!/usr/bin/env node
// second-brain-system: tokens used per agent (Claude Code and Codex), to gauge what a task
// costs before launching it.
//
// Usage:
//   node scripts/token-usage.js --from 2026-09-18T12:55Z --to 2026-09-18T23:59Z \
//     [--claude-session <uuid>]... [--codex] [--cwd <regex>] [--unreal <dir>]... \
//     [--labels labels.json] [--rate-log ~/.claude/rate-limits.log] [--out usage.json] [--table]
//
// Sources (read-only):
//   Claude Code: ~/.claude/projects/*/<uuid>.jsonl (the orchestrator) and <uuid>/subagents/agent-*.jsonl
//     with its .meta.json (description). One API response takes up several lines with the
//     same message.id: it is counted once.
//   Codex: ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl. Each token_usage_record is one response
//     (deduplicated by response_id). The threads an orchestrator spawns share its session_id and
//     are grouped with it; the group's key is the working folder of the root thread.
//   Unreal Agent: <dir>/*.session.jsonl, the -session-directory of unreal-agent-runner (by default
//     <workspace>/.harness/sessions). Each model_response is one response (deduplicated by
//     Response.ID). Usage follows OpenAI's semantics (harness/llm/model.go: InputTokens includes the
//     cached ones and the cache write; OutputTokens includes the reasoning), so it is mapped the same
//     way as Codex. One group per --unreal; the key is the workspace (or the folder that contains sessions/).
//
// Metrics: input_fresh (input without cache; in Claude it includes the cache write), cache_read,
// output (includes reasoning) and total = the sum of the three. Only responses within
// [--from, --to] count. --cwd filters the Codex groups by the root thread's folder, but the weekly quota
// is worked out with every Codex session in the window, because it is a single quota.
//
// --labels: JSON { "groups": { "<key>": { "kind", "m_equiv", "deliverables": [...] } } }.
// m_equiv measures the work in medium sub-deliverables (S = 0.5; M = 1, the triage scale). With
// labels, each group adds tokens per m_equiv and the output sums up by kind.
//
// --rate-log: the log of quota % written by ~/.claude/statusline.sh. With it the output gives
// tokens and dollars of equivalent API per point of Claude's weekly quota, adding up all the
// account's Claude Code sessions in the window (there is a single quota). api_usd uses list
// price (CLAUDE_PRICES); it is there to compare with third-party measurements, it is not what you pay.
//
// Output: JSON { window, groups, by_kind, unlabeled, claude_quota, codex_quota } on stdout or in
// --out; --table also prints a readable summary.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { alt } = require('../viewer/vocabulary');

function args(name) { const out = []; process.argv.forEach((a, i) => { if (a === name) out.push(process.argv[i + 1]); }); return out; }
function arg(name, def) { const v = args(name); return v.length ? v[v.length - 1] : def; }
function flag(name) { return process.argv.includes(name); }

function* jsonl(file) {
  for (const line of fs.readFileSync(file, 'utf8').split('\n')) {
    if (!line) continue;
    try { yield JSON.parse(line); } catch { /* line cut short by a process still running */ }
  }
}

const zero = () => ({ input_fresh: 0, cache_read: 0, output: 0, total: 0, responses: 0 });
function add(acc, u) {
  acc.input_fresh += u.input_fresh; acc.cache_read += u.cache_read; acc.output += u.output;
  acc.total += u.input_fresh + u.cache_read + u.output; acc.responses += u.responses ?? 1;
}
function span(g, t) { g.first = g.first === null ? t : Math.min(g.first, t); g.last = g.last === null ? t : Math.max(g.last, t); }
function median(xs) { const s = [...xs].sort((a, b) => a - b); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; }

// ---------- Claude Code ----------

function findClaudeSession(uuid) {
  const base = path.join(os.homedir(), '.claude', 'projects');
  for (const dir of fs.readdirSync(base)) {
    const f = path.join(base, dir, `${uuid}.jsonl`);
    if (fs.existsSync(f)) return f;
  }
  throw new Error(`Claude session ${uuid} not found in ${base}`);
}

// List price in USD per million (equivalent API), to turn the quota into dollars and
// compare it with third-party measurements. Models with no known price are left without api_usd.
const CLAUDE_PRICES = {
  'claude-opus-5': { input: 5, write_5m: 6.25, write_1h: 10, read: 0.5, output: 25 },
};

function claudeUsage(file, from, to) {
  const seen = new Map();
  for (const d of jsonl(file)) {
    if (d.type !== 'assistant') continue;
    const m = d.message || {};
    const u = m.usage;
    if (!u || !m.id || m.model === '<synthetic>') continue;
    const t = Date.parse(d.timestamp);
    if (t < from || t > to) continue;
    const prev = seen.get(m.id);
    if (prev && (u.output_tokens || 0) <= prev.output) continue;
    const write = u.cache_creation_input_tokens || 0;
    const write1h = u.cache_creation?.ephemeral_1h_input_tokens || 0;
    const e = {
      t, model: m.model,
      input_fresh: (u.input_tokens || 0) + write,
      cache_read: u.cache_read_input_tokens || 0,
      output: u.output_tokens || 0,
    };
    const p = CLAUDE_PRICES[m.model];
    e.api_usd = p ? ((u.input_tokens || 0) * p.input + (write - write1h) * p.write_5m + write1h * p.write_1h + e.cache_read * p.read + e.output * p.output) / 1e6 : null;
    seen.set(m.id, e);
  }
  return [...seen.values()];
}

function claudeGroup(file, key, extra, from, to) {
  const g = { source: 'claude', key, ...extra, first: null, last: null, tokens: zero(), by_model: {}, api_usd: 0, unpriced_responses: 0 };
  for (const u of claudeUsage(file, from, to)) {
    add(g.tokens, u);
    add((g.by_model[u.model] ??= zero()), u);
    if (u.api_usd === null) g.unpriced_responses += 1; else g.api_usd += u.api_usd;
    span(g, u.t);
  }
  g.api_usd = Math.round(g.api_usd * 100) / 100;
  return g;
}

// All the account's Claude Code responses in the window (orchestrators and subagents of
// any project): there is a single weekly quota.
function claudeAllUsage(from, to) {
  const base = path.join(os.homedir(), '.claude', 'projects');
  const out = [];
  const walk = (dir) => {
    for (const f of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, f.name);
      if (f.isDirectory()) walk(full);
      else if (f.name.endsWith('.jsonl') && fs.statSync(full).mtimeMs >= from) out.push(...claudeUsage(full, from, to));
    }
  };
  walk(base);
  return out;
}

// ~/.claude/rate-limits.log (written by ~/.claude/statusline.sh): "<ts> <5h%> <7d%> <reset 7d>".
function claudeQuota(logFile, usage, from, to) {
  const segs = new Map();
  for (const line of fs.readFileSync(logFile, 'utf8').split('\n')) {
    const [ts, r5, r7, reset] = line.trim().split(/\s+/);
    const t = Date.parse(ts);
    const used = Number(r7);
    // "-" marks a value missing from that statusline sample.
    if (!line.trim() || Number.isNaN(t) || t < from || t > to || Number.isNaN(used) || Number.isNaN(Number(reset))) continue;
    const week = Math.round(Number(reset) / 3600);
    const seg = segs.get(week);
    if (!seg) { segs.set(week, { resets_at: Number(reset), t0: t, t1: t, used_start: used, used_end: used, five_hour_last: Number(r5), discarded: 0 }); continue; }
    // The weekly value does not go down within a week: a lower sample comes from a session with old data.
    if (used < seg.used_end) { seg.discarded += 1; continue; }
    seg.t1 = t; seg.used_end = used; seg.five_hour_last = Number(r5);
  }
  return [...segs.values()].map((seg) => {
    const tok = zero();
    let usd = 0;
    for (const u of usage) if (u.t >= seg.t0 && u.t <= seg.t1) { add(tok, u); usd += u.api_usd ?? 0; }
    const consumed = seg.used_end - seg.used_start;
    return {
      resets_at: new Date(seg.resets_at * 1000).toISOString(),
      from: new Date(seg.t0).toISOString(), to: new Date(seg.t1).toISOString(),
      used_pct_start: seg.used_start, used_pct_end: seg.used_end, consumed_pct: consumed,
      five_hour_pct_last: seg.five_hour_last, discarded_samples: seg.discarded,
      tokens: tok, api_usd: Math.round(usd * 100) / 100,
      tokens_per_pct: consumed > 0 ? Math.round(tok.total / consumed) : null,
      api_usd_per_pct: consumed > 0 ? Math.round((usd / consumed) * 100) / 100 : null,
    };
  });
}

function claudeGroups(uuid, from, to) {
  const file = findClaudeSession(uuid);
  const groups = [claudeGroup(file, `orchestrator ${uuid.slice(0, 8)}`, { role: 'orchestrator', session: uuid }, from, to)];
  const subdir = path.join(file.replace(/\.jsonl$/, ''), 'subagents');
  if (fs.existsSync(subdir)) {
    for (const f of fs.readdirSync(subdir).filter((x) => x.endsWith('.jsonl')).sort()) {
      let meta = {};
      try { meta = JSON.parse(fs.readFileSync(path.join(subdir, f.replace(/\.jsonl$/, '.meta.json')), 'utf8')); } catch { /* no meta */ }
      const g = claudeGroup(path.join(subdir, f), meta.description || f, { role: 'subagent', session: uuid, agent: f.replace(/\.jsonl$/, ''), requested_model: meta.model ?? null }, from, to);
      if (g.tokens.responses) groups.push(g);
    }
  }
  return groups.filter((g) => g.tokens.responses);
}

// ---------- Codex ----------

function codexFiles(from, to) {
  const base = path.join(os.homedir(), '.codex', 'sessions');
  const files = new Set();
  // The folders go by local date: one extra day is swept on each side of the window.
  const start = Number.isFinite(from) && from > 0 ? from : Date.parse('2020-01-01');
  const end = Number.isFinite(to) ? to : Date.now();
  for (let t = start - 86400e3; t <= end + 86400e3; t += 86400e3) {
    const d = new Date(t);
    const dir = path.join(base, String(d.getUTCFullYear()), String(d.getUTCMonth() + 1).padStart(2, '0'), String(d.getUTCDate()).padStart(2, '0'));
    if (fs.existsSync(dir)) for (const f of fs.readdirSync(dir)) if (f.endsWith('.jsonl')) files.add(path.join(dir, f));
  }
  return [...files].sort();
}

function codexThread(file, from, to) {
  let meta = null, model = null, effort = null;
  const records = new Map();
  const fallback = [];
  const quota = [];
  let ordinal = 0;
  for (const d of jsonl(file)) {
    ordinal += 1;
    const p = d.payload || {};
    if (d.type === 'session_meta') { meta ??= p; continue; }
    if (d.type === 'turn_context') {
      model ??= p.model ?? p.collaboration_mode?.settings?.model ?? null;
      effort ??= p.collaboration_mode?.settings?.reasoning_effort ?? p.effort ?? null;
      continue;
    }
    const t = Date.parse(d.timestamp);
    if (t < from || t > to) continue;
    if (d.type === 'token_usage_record') {
      const u = p.usage || {};
      records.set(p.response_id || `${file}#${ordinal}`, {
        t,
        input_fresh: (u.input_tokens || 0) - (u.cached_input_tokens || 0),
        cache_read: u.cached_input_tokens || 0,
        output: u.output_tokens || 0,
      });
    } else if (d.type === 'event_msg' && p.type === 'token_count') {
      const u = p.info?.last_token_usage;
      if (u) fallback.push({ t, input_fresh: (u.input_tokens || 0) - (u.cached_input_tokens || 0), cache_read: u.cached_input_tokens || 0, output: u.output_tokens || 0 });
      const q = p.rate_limits?.primary;
      if (q && Number.isFinite(q.used_percent)) quota.push({ t, used: q.used_percent, resets_at: q.resets_at, window_minutes: q.window_minutes });
    }
  }
  // Codex versions without token_usage_record: token_count carries the last response.
  const usage = records.size ? [...records.values()] : fallback;
  return { meta: meta || {}, model, effort, usage, quota };
}

function codexGroups(from, to, cwdRe) {
  const groups = new Map();
  const all = zero();
  const allUsage = [];
  const quota = [];
  for (const file of codexFiles(from, to)) {
    const th = codexThread(file, from, to);
    quota.push(...th.quota);
    if (!th.usage.length) continue;
    const m = th.meta;
    const root = m.session_id || m.id || file;
    const g = groups.get(root) ?? { source: 'codex', key: null, session: root, cwd: null, threads: 0, roles: {}, first: null, last: null, tokens: zero(), by_model: {} };
    groups.set(root, g);
    g.threads += 1;
    if (m.id === root || !g.cwd) { g.cwd = m.cwd || g.cwd; g.key = path.basename(g.cwd || file); }
    const role = m.agent_role || (m.id === root ? 'orchestrator' : 'thread');
    g.roles[role] = (g.roles[role] || 0) + 1;
    const mk = `${th.model || '?'}${th.effort ? `/${th.effort}` : ''}`;
    for (const u of th.usage) {
      add(g.tokens, u); add((g.by_model[mk] ??= zero()), u); add(all, u);
      allUsage.push(u); span(g, u.t);
    }
  }
  const selected = [...groups.values()].filter((g) => !cwdRe || cwdRe.test(g.cwd || ''));
  return { groups: selected, quota: codexQuota(quota, allUsage), all };
}

// The weekly quota is global: the tokens per percentage point come from ALL the sessions in the
// window. It is split by quota week so two are not mixed; resets_at varies by a few seconds between
// responses of the same week, so they are grouped by hour.
function codexQuota(samples, usage) {
  const segs = new Map();
  for (const s of samples.sort((a, b) => a.t - b.t)) {
    const week = Math.round(s.resets_at / 3600);
    const seg = segs.get(week) ?? { resets_at: s.resets_at, window_minutes: s.window_minutes, t0: s.t, t1: s.t, used_start: s.used, used_end: s.used };
    seg.t1 = s.t; seg.used_end = Math.max(seg.used_end, s.used); seg.used_start = Math.min(seg.used_start, s.used);
    segs.set(week, seg);
  }
  return [...segs.values()].map((seg) => {
    const tok = zero();
    for (const u of usage) if (u.t >= seg.t0 && u.t <= seg.t1) add(tok, u);
    const consumed = seg.used_end - seg.used_start;
    return {
      resets_at: new Date(seg.resets_at * 1000).toISOString(),
      from: new Date(seg.t0).toISOString(), to: new Date(seg.t1).toISOString(),
      used_pct_start: seg.used_start, used_pct_end: seg.used_end, consumed_pct: consumed,
      tokens: tok,
      tokens_per_pct: consumed > 0 ? Math.round(tok.total / consumed) : null,
      fresh_plus_output_per_pct: consumed > 0 ? Math.round((tok.input_fresh + tok.output) / consumed) : null,
    };
  });
}

// ---------- Unreal Agent ----------

function unrealSession(file, from, to) {
  let meta = null;
  const responses = new Map();
  for (const d of jsonl(file)) {
    if (d.type === 'session') { meta ??= d.data?.Session ?? {}; continue; }
    const it = d.data?.Item;
    if (d.type !== 'item' || it?.Kind !== 'model_response') continue;
    const r = it.Data?.Response || {};
    const t = Date.parse(it.RecordedAt);
    if (t < from || t > to) continue;
    const u = r.Usage || {};
    const text = (r.Output || []).filter((o) => o.Type === 'message' && o.Data?.Role === 'assistant').map((o) => o.Data.Text).join('\n');
    responses.set(r.ID || `${file}#${it.Sequence}`, {
      t,
      input_fresh: (u.InputTokens || 0) - (u.CachedInputTokens || 0),
      cache_read: u.CachedInputTokens || 0,
      output: u.OutputTokens || 0,
      text,
    });
  }
  const usage = [...responses.values()].sort((a, b) => a.t - b.t);
  const withText = usage.filter((u) => u.text);
  return { meta: meta || {}, usage, answer: withText.length ? withText[withText.length - 1].text : null };
}

function unrealKey(dir) {
  let d = path.resolve(dir);
  if (path.basename(d) === 'sessions') d = path.dirname(d);
  if (path.basename(d) === '.harness') d = path.dirname(d);
  return path.basename(d);
}

function unrealGroup(dir, from, to) {
  const g = { source: 'unreal', key: unrealKey(dir), dir: path.resolve(dir), sessions: 0, first: null, last: null, tokens: zero() };
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith('.session.jsonl')).sort()) {
    const s = unrealSession(path.join(dir, f), from, to);
    if (!s.usage.length) continue;
    g.sessions += 1;
    for (const u of s.usage) { add(g.tokens, u); span(g, u.t); }
  }
  return g;
}

// ---------- labels and output ----------

// A labels.json written when the orchestrator's key was in another language still matches.
const ORCHESTRATOR_RE = new RegExp(`^${alt('token_usage', 'orchestrator')}(?= )`);

function applyLabels(groups, labels) {
  const byKey = Object.fromEntries(Object.entries(labels?.groups ?? {}).map(([k, l]) => [k.replace(ORCHESTRATOR_RE, 'orchestrator'), l]));
  const byKind = new Map();
  const unlabeled = [];
  for (const g of groups) {
    const l = byKey[g.key];
    if (!l) { unlabeled.push(g.key); continue; }
    g.kind = l.kind; g.m_equiv = l.m_equiv ?? null; g.deliverables = l.deliverables ?? []; if (l.note) g.note = l.note;
    if (g.m_equiv) g.total_per_m_equiv = Math.round(g.tokens.total / g.m_equiv);
    if (g.m_equiv) g.fresh_plus_output_per_m_equiv = Math.round((g.tokens.input_fresh + g.tokens.output) / g.m_equiv);
    const k = `${g.source}:${l.kind}`;
    const agg = byKind.get(k) ?? { source: g.source, kind: l.kind, groups: 0, m_equiv: 0, tokens: zero(), per_group_total_per_m: [] };
    agg.groups += 1; add(agg.tokens, g.tokens);
    if (g.m_equiv) { agg.m_equiv += g.m_equiv; agg.per_group_total_per_m.push(g.total_per_m_equiv); }
    byKind.set(k, agg);
  }
  const by_kind = [...byKind.values()].map((a) => {
    const xs = a.per_group_total_per_m;
    const out = { source: a.source, kind: a.kind, groups: a.groups, m_equiv: a.m_equiv, tokens: a.tokens };
    if (a.m_equiv) {
      out.total_per_m_equiv = Math.round(a.tokens.total / a.m_equiv);
      out.fresh_plus_output_per_m_equiv = Math.round((a.tokens.input_fresh + a.tokens.output) / a.m_equiv);
      out.total_per_m_equiv_median = Math.round(median(xs));
      out.total_per_m_equiv_min = Math.min(...xs);
      out.total_per_m_equiv_max = Math.max(...xs);
    }
    return out;
  });
  return { by_kind, unlabeled };
}

const M = (n) => (n / 1e6).toFixed(n >= 1e8 ? 0 : 1) + 'M';
function table(out) {
  const lines = [`window ${out.window.from} → ${out.window.to}`, ''];
  lines.push('source  group                                     total    fresh  output  resp  m_eq  total/m_eq');
  for (const g of out.groups) {
    lines.push([
      g.source.padEnd(7), String(g.key).slice(0, 38).padEnd(39), M(g.tokens.total).padStart(7),
      M(g.tokens.input_fresh).padStart(8), M(g.tokens.output).padStart(7), String(g.tokens.responses).padStart(5),
      String(g.m_equiv ?? '-').padStart(5), (g.total_per_m_equiv ? M(g.total_per_m_equiv) : '-').padStart(11),
    ].join(' '));
  }
  if (out.by_kind.length) {
    lines.push('', 'by kind: aggregate total/m_eq · median per group [min–max]');
    for (const k of out.by_kind) {
      lines.push(`  ${k.source}:${k.kind}  groups=${k.groups} m_eq=${k.m_equiv} total=${M(k.tokens.total)}` +
        (k.m_equiv ? `  ${M(k.total_per_m_equiv)}/m_eq · median ${M(k.total_per_m_equiv_median)} [${M(k.total_per_m_equiv_min)}–${M(k.total_per_m_equiv_max)}] · fresh+output ${M(k.fresh_plus_output_per_m_equiv)}/m_eq` : ''));
    }
  }
  for (const q of out.claude_quota) {
    lines.push('', `Claude quota (reset ${q.resets_at}): ${q.used_pct_start}% → ${q.used_pct_end}% used = ${q.consumed_pct} pts · ${M(q.tokens.total)} tokens from all sessions · US$${q.api_usd} API equiv · ${q.tokens_per_pct ? M(q.tokens_per_pct) : '-'}/pt · US$${q.api_usd_per_pct ?? '-'}/pt · 5h ${q.five_hour_pct_last}%`);
  }
  for (const q of out.codex_quota) {
    lines.push('', `Codex quota (reset ${q.resets_at}): ${q.used_pct_start}% → ${q.used_pct_end}% used = ${q.consumed_pct} pts · ${M(q.tokens.total)} tokens from all sessions · ${q.tokens_per_pct ? M(q.tokens_per_pct) : '-'}/pt (fresh+output ${q.fresh_plus_output_per_pct ? M(q.fresh_plus_output_per_pct) : '-'}/pt)`);
  }
  if (out.unlabeled.length) lines.push('', `unlabeled: ${out.unlabeled.join(', ')}`);
  return lines.join('\n');
}

function main() {
  const from = arg('--from') ? Date.parse(arg('--from')) : 0;
  const to = arg('--to') ? Date.parse(arg('--to')) : Date.now();
  if (Number.isNaN(from) || Number.isNaN(to)) throw new Error('--from/--to must be ISO dates');
  const cwd = arg('--cwd');
  const labelsFile = arg('--labels');
  const labels = labelsFile ? JSON.parse(fs.readFileSync(labelsFile, 'utf8')) : null;

  const groups = [];
  for (const uuid of args('--claude-session')) groups.push(...claudeGroups(uuid, from, to));
  let claude_quota = [];
  if (arg('--rate-log')) claude_quota = claudeQuota(arg('--rate-log'), claudeAllUsage(from, to), from, to);
  let codex_quota = [];
  if (flag('--codex')) {
    const c = codexGroups(from, to, cwd ? new RegExp(cwd) : null);
    groups.push(...c.groups);
    codex_quota = c.quota;
  }
  for (const dir of args('--unreal')) { const g = unrealGroup(dir, from, to); if (g.tokens.responses) groups.push(g); }
  for (const g of groups) {
    g.first = g.first && new Date(g.first).toISOString();
    g.last = g.last && new Date(g.last).toISOString();
  }
  groups.sort((a, b) => (a.source === b.source ? b.tokens.total - a.tokens.total : a.source.localeCompare(b.source)));
  const { by_kind, unlabeled } = applyLabels(groups, labels);
  const out = {
    window: { from: new Date(from).toISOString(), to: new Date(to).toISOString() },
    labels: labelsFile ? path.resolve(labelsFile) : null,
    groups, by_kind, unlabeled, claude_quota, codex_quota,
  };
  const json = JSON.stringify(out, null, 2);
  if (arg('--out')) fs.writeFileSync(arg('--out'), json + '\n');
  if (flag('--table')) console.log(table(out));
  else if (!arg('--out')) console.log(json);
}

if (require.main === module) {
  try { main(); } catch (e) { console.error(`token-usage: ${e.message}`); process.exit(1); }
}

module.exports = { jsonl, zero, add, median, codexFiles, codexThread, unrealSession };
