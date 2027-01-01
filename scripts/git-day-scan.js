#!/usr/bin/env node
// second-brain-system: scan of the day's activity, for automatic logging.
//
// Usage:  node scripts/git-day-scan.js [YYYY-MM-DD] [--code-dir <folder>] [--no-github] [--tz-offset -03:00]
//       (no date → today, local time America/Argentina/Buenos_Aires)
//       --tz-offset: offset of the day to scan (default -03:00, Buenos Aires).
//
// Captures the author's work (state/repo-map.json → author_emails / gh account) for the day:
//   - Commits on ALL the branches of each repo in --code-dir (default: the folder that contains this repo) (`git log --all`, not just HEAD).
//   - Worktrees of the same repo (they share .git) are deduplicated: only one representative is scanned.
//   - GitHub activity (PRs created/reviewed/commented, issues created/commented) through `gh`
//     search. On by default; falls back to git only if `gh` is not authenticated or there is no network.
//
// Proposes one log entry per repo (combining commits + GitHub):
//   - task_id / module  →  from state/repo-map.json (lookup by repo name)
//   - time_spent_min    →  commit sessions (span, gap >90min) + a fixed cost per GitHub event.
//   - notes             →  summary of commits + GitHub activity. ESTIMATED time, not measured.
//
// Output: JSON { date, generated_at, proposals: [ {repo, task_id, module, commits, first, last,
//   time_spent_min, status, notes, estimated, github?} ] }.
// It does NOT write the log. The logger shows the proposal, the user confirms/edits, and only then the upsert.

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const { alt } = require('../viewer/vocabulary');

const ROOT = path.resolve(__dirname, '..');
const SINGLE_COMMIT_DEFAULT_MIN = 20; // minutes given to a session with a single commit
const SESSION_GAP_MIN = 90;           // gap > this between commits => new session (the gap is not counted)

// Fixed cost per GitHub event (a heuristic: GitHub time has no measurable "duration").
// Always `estimated: true`; the user corrects it in /log. Precedence per item: authored > reviewed > commented.
const GH_PR_MIN = 15;      // PR created by the author THAT day (not "updated": see ghSearch)
const GH_REVIEW_MIN = 20;  // review on someone else's PR
const GH_THREAD_MIN = 10;  // comment(s) on someone else's PR/issue
const GH_ISSUE_MIN = 10;   // issue created by the author
let TZ_OFFSET = '-03:00';  // offset of the day (window [00:00, 23:59:59] in that offset); --tz-offset changes it

function parseArgs(argv) {
  const out = { date: null, codeDir: path.dirname(ROOT), github: true, tzOffset: '-03:00' };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--code-dir') out.codeDir = argv[++i];
    else if (a === '--no-github') out.github = false;
    else if (a === '--tz-offset') out.tzOffset = argv[++i];
    else if (/^\d{4}-\d{2}-\d{2}$/.test(a)) out.date = a;
  }
  if (!out.date) out.date = localTodayISO();
  return out;
}

function localTodayISO() {
  // Local date in America/Argentina/Buenos_Aires (UTC-3).
  const d = new Date(Date.now() - 3 * 3600 * 1000);
  return d.toISOString().slice(0, 10);
}

function loadRepoMap() {
  const f = path.join(ROOT, 'state', 'repo-map.json');
  try {
    return JSON.parse(fs.readFileSync(f, 'utf8'));
  } catch (e) {
    return { author_emails: [], repos: {}, default_template: 'ad-hoc-<repo>-<date>' };
  }
}

// Without author_emails in repo-map.json: the email configured in git, so nobody else's commits get claimed.
function gitUserEmail() {
  let mail = '';
  try {
    mail = execFileSync('git', ['-C', ROOT, 'config', 'user.email'], { encoding: 'utf8' }).trim();
  } catch (e) { /* not configured */ }
  if (!mail) {
    console.error('I can\'t tell which commits are yours: set author_emails in state/repo-map.json (format in examples/repo-map.example.json).');
    process.exit(1);
  }
  return [mail];
}

function isGitRepo(dir) {
  // `.git` is a directory in normal repos and a file in worktrees → existsSync covers both.
  return fs.existsSync(path.join(dir, '.git'));
}

// Returns absolute { gitDir, commonDir, isPrimary } for a repo/worktree, or null if it is not git.
// Worktrees of the same repo share `commonDir`; in the main one gitDir === commonDir.
function gitDirInfo(repoDir) {
  try {
    const out = execFileSync('git', ['-C', repoDir, 'rev-parse', '--git-dir', '--git-common-dir'], {
      encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'],
    }).trim().split('\n');
    const gitDir = path.resolve(repoDir, out[0]);
    const commonDir = path.resolve(repoDir, out[1] || out[0]);
    return { gitDir, commonDir, isPrimary: gitDir === commonDir };
  } catch (e) {
    return null;
  }
}

// Groups the directories in codeDir by physical repo (common-dir) and picks one representative per group,
// so the commits of worktrees that share .git are not counted N times.
function dedupeWorktrees(codeDir, dirNames, repoMap) {
  const groups = new Map(); // commonDir -> [{ name, repoDir, info }]
  for (const name of dirNames) {
    const repoDir = path.join(codeDir, name);
    if (!isGitRepo(repoDir)) continue;
    const info = gitDirInfo(repoDir);
    if (!info) continue;
    if (!groups.has(info.commonDir)) groups.set(info.commonDir, []);
    groups.get(info.commonDir).push({ name, repoDir, info });
  }
  const repos = [];
  for (const members of groups.values()) {
    // Prefer the main repo; if it is not here, the one that matches repo-map; if none does, alphabetical.
    let rep = members.find((m) => m.info.isPrimary)
      || members.find((m) => (repoMap.repos || {})[m.name])
      || members.slice().sort((a, b) => a.name.localeCompare(b.name))[0];
    repos.push({ name: rep.name, repoDir: rep.repoDir });
  }
  return repos.sort((a, b) => a.name.localeCompare(b.name));
}

function gitCommitsForDay(repoDir, date, emails) {
  // the author's commits in [date 00:00, date+1 00:00) local time, on ALL branches. Format: epoch|ISO|subject
  const since = `${date}T00:00:00${TZ_OFFSET}`;
  const until = `${date}T23:59:59${TZ_OFFSET}`;
  const args = [
    '-C', repoDir, 'log', '--all', '--no-merges',
    `--since=${since}`, `--until=${until}`,
    '--pretty=format:%at|%aI|%s',
  ];
  for (const e of emails) args.push(`--author=${e}`);
  let out;
  try {
    out = execFileSync('git', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
  } catch (e) {
    return [];
  }
  return out
    .split('\n')
    .filter(Boolean)
    .map((line) => {
      const [epoch, iso, ...rest] = line.split('|');
      return { epoch: Number(epoch), iso, subject: rest.join('|') };
    })
    .sort((a, b) => a.epoch - b.epoch);
}

// Groups commits (sorted by epoch) into sessions: a gap > SESSION_GAP_MIN opens a new session.
// Returns the total minutes worked = the sum of each session's duration (without counting the
// gaps, e.g. the night). A session with 1 commit contributes SINGLE_COMMIT_DEFAULT_MIN.
function sessionizedMinutes(commits) {
  if (!commits.length) return { minutes: 0, sessions: 0 };
  const sessions = [[commits[0]]];
  for (let i = 1; i < commits.length; i++) {
    const gapMin = (commits[i].epoch - commits[i - 1].epoch) / 60;
    if (gapMin > SESSION_GAP_MIN) sessions.push([commits[i]]);
    else sessions[sessions.length - 1].push(commits[i]);
  }
  let total = 0;
  for (const s of sessions) {
    if (s.length === 1) total += SINGLE_COMMIT_DEFAULT_MIN;
    else total += Math.max(Math.round((s[s.length - 1].epoch - s[0].epoch) / 60), 5);
  }
  return { minutes: total, sessions: sessions.length };
}

// ---- GitHub layer (opt out with --no-github; degrades if gh is not available) ----

function ghAvailable() {
  try {
    execFileSync('gh', ['auth', 'status'], { stdio: 'ignore', timeout: 8000 });
    return true;
  } catch (e) {
    return false;
  }
}

let _ghLogin = null;
function ghLogin() {
  if (_ghLogin !== null) return _ghLogin;
  try {
    _ghLogin = execFileSync('gh', ['api', 'user', '--jq', '.login'],
      { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], timeout: 15000 }).trim();
  } catch (e) {
    _ghLogin = '';
  }
  return _ghLogin;
}

function ghApiJson(endpoint) {
  try {
    const out = execFileSync('gh', ['api', endpoint, '--paginate'],
      { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], timeout: 25000, maxBuffer: 20 * 1024 * 1024 });
    // --paginate concatenates arrays: "][" between pages.
    return JSON.parse(out.replace(/\]\s*\[/g, ',') || '[]');
  } catch (e) {
    return null; // null = could not be checked (≠ [] = checked and empty)
  }
}

// Did the user leave a review/comment on THIS item on THIS local date?
// `--updated` in gh search only says "the thread moved that day", not that you moved it:
// a review of yours from April on a PR someone else closes today used to count as today's work.
// Returns true/false, or null if it could not be checked (then the item is kept, so no signal is lost).
function userTouchedOnDay(nameWithOwner, number, type, date) {
  const me = ghLogin();
  if (!me) return null;
  const endpoints = type === 'pr'
    ? [`repos/${nameWithOwner}/pulls/${number}/reviews`,
       `repos/${nameWithOwner}/pulls/${number}/comments`,
       `repos/${nameWithOwner}/issues/${number}/comments`]
    : [`repos/${nameWithOwner}/issues/${number}/comments`];
  let anyOk = false;
  for (const ep of endpoints) {
    const arr = ghApiJson(ep);
    if (arr === null || !Array.isArray(arr)) continue;
    anyOk = true;
    for (const it of arr) {
      const who = it.user && it.user.login;
      if (who !== me) continue;
      const when = it.submitted_at || it.created_at || it.updated_at;
      if (!when) continue;
      // Date in the offset of the day being scanned.
      const offsetMs = Date.parse('1970-01-01T00:00:00Z') - Date.parse(`1970-01-01T00:00:00${TZ_OFFSET}`);
      const localDay = new Date(Date.parse(when) + offsetMs).toISOString().slice(0, 10);
      if (localDay === date) return true;
    }
  }
  return anyOk ? false : null;
}

function ghSearch(kind, qualifier, range, dateFilter = 'updated') {
  // kind: 'prs' | 'issues'. qualifier: e.g. '--author=@me'. range: 'YYYY-..-03:00..YYYY-..-03:00'.
  // dateFilter: 'created' (the item was BORN that day) | 'updated' (there was activity that day).
  // For role=authored we ALWAYS use 'created': with 'updated', an old PR that someone else
  // closes/touches today used to count as "PR created today" and made up time (closing 20 old PRs
  // in bulk added 300 phantom min).
  const args = [
    'search', kind, qualifier, `--${dateFilter}=${range}`, '--limit', '100',
    '--json', 'number,title,repository,url,updatedAt',
  ];
  try {
    const out = execFileSync('gh', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], timeout: 25000 });
    return JSON.parse(out || '[]');
  } catch (e) {
    return [];
  }
}

// Returns { <repoName>: { prRoles: {num: role}, issueRoles: {num: role} } } with the author's
// activity on GitHub for the date. role ∈ authored|reviewed|commented (the heaviest one wins per item).
function githubActivityForDay(date) {
  if (!ghAvailable()) {
    process.stderr.write('GitHub: gh not available or not authenticated → going on with local git.\n');
    return {};
  }
  const range = `${date}T00:00:00${TZ_OFFSET}..${date}T23:59:59${TZ_OFFSET}`;
  process.stderr.write('GitHub: looking up the author\'s activity (5 queries)…\n');
  const buckets = [
    // authored → 'created': only what was BORN that day (see the note in ghSearch).
    { list: ghSearch('prs', '--author=@me', range, 'created'), type: 'pr', role: 'authored' },
    { list: ghSearch('issues', '--author=@me', range, 'created'), type: 'issue', role: 'authored' },
    // reviewed/commented → 'updated': gh search does not expose the date of the review/comment itself,
    // so "there was activity that day" is the finest available. It is a necessary condition but not a
    // sufficient one → it can overcount if someone else touched the thread. That is why everything comes out `estimated: true`.
    { list: ghSearch('prs', '--reviewed-by=@me', range), type: 'pr', role: 'reviewed' },
    { list: ghSearch('prs', '--commenter=@me', range), type: 'pr', role: 'commented' },
    { list: ghSearch('issues', '--commenter=@me', range), type: 'issue', role: 'commented' },
  ];
  const rank = { authored: 3, reviewed: 2, commented: 1 };
  const byRepo = {};
  let discarded = 0;
  for (const { list, type, role } of buckets) {
    for (const it of list || []) {
      const repo = it.repository && it.repository.name;
      if (!repo) continue;
      // authored already came filtered by --created. reviewed/commented came through --updated:
      // check against the API that the activity is YOURS and from THAT day.
      if (role !== 'authored') {
        const nwo = it.repository && it.repository.nameWithOwner;
        const touched = nwo ? userTouchedOnDay(nwo, it.number, type, date) : null;
        if (touched === false) { discarded++; continue; }
      }
      const b = byRepo[repo] || (byRepo[repo] = { prRoles: {}, issueRoles: {} });
      const roles = type === 'pr' ? b.prRoles : b.issueRoles;
      const cur = roles[it.number];
      if (!cur || rank[role] > rank[cur]) roles[it.number] = role;
    }
  }
  if (discarded) {
    process.stderr.write(`GitHub: ${discarded} item(s) discarded: the thread moved that day but your activity is from another date.\n`);
  }
  return byRepo;
}

// Turns the roles of a repo into estimated minutes + counts for the notes.
function ghMinutesAndCounts(b) {
  let minutes = 0;
  const c = { prs_created: 0, reviews: 0, prs_commented: 0, issues_created: 0, issues_commented: 0 };
  for (const role of Object.values(b.prRoles)) {
    if (role === 'authored') { minutes += GH_PR_MIN; c.prs_created++; }
    else if (role === 'reviewed') { minutes += GH_REVIEW_MIN; c.reviews++; }
    else { minutes += GH_THREAD_MIN; c.prs_commented++; }
  }
  for (const role of Object.values(b.issueRoles)) {
    if (role === 'authored') { minutes += GH_ISSUE_MIN; c.issues_created++; }
    else { minutes += GH_THREAD_MIN; c.issues_commented++; }
  }
  return { minutes, counts: c };
}

function ghCountsToText(c) {
  const plural = (n, sing, plur) => `${n} ${n === 1 ? sing : plur}`;
  const bits = [];
  if (c.prs_created) bits.push(plural(c.prs_created, 'PR created', 'PRs created'));
  if (c.reviews) bits.push(plural(c.reviews, 'review', 'reviews'));
  if (c.prs_commented) bits.push(plural(c.prs_commented, 'PR commented', 'PRs commented'));
  if (c.issues_created) bits.push(plural(c.issues_created, 'issue created', 'issues created'));
  if (c.issues_commented) bits.push(plural(c.issues_commented, 'issue commented', 'issues commented'));
  return bits.join(', ');
}

const DATE_SLOT = new RegExp(`<${alt('repo_map', 'date')}>`); // the templates in repo-map.json
function resolveTaskId(repoName, cfg, date, defaultTemplate) {
  const tmpl = (s) => s.replace(DATE_SLOT, date).replace('<repo>', repoName.toLowerCase());
  if (cfg && cfg.task_id) return cfg.task_id;
  if (cfg && cfg.task_id_template) return tmpl(cfg.task_id_template);
  return tmpl(defaultTemplate);
}

function main() {
  const { date, codeDir, github, tzOffset } = parseArgs(process.argv);
  if (!/^[+-](0\d|1[0-4]):[0-5]\d$/.test(tzOffset)) { console.error(`invalid --tz-offset: ${tzOffset} (expected ±HH:MM)`); process.exit(1); }
  TZ_OFFSET = tzOffset;
  const map = loadRepoMap();
  const emails = (map.author_emails || []).length ? map.author_emails : gitUserEmail();
  const hhmm = (iso) => iso.slice(11, 16);

  let entries;
  try {
    entries = fs.readdirSync(codeDir, { withFileTypes: true });
  } catch (e) {
    console.error(`Could not read ${codeDir}: ${e.message}`);
    process.exit(1);
  }

  // 1) Dedupe worktrees → one representative per physical repo.
  const dirNames = entries.filter((e) => e.isDirectory()).map((e) => e.name);
  const repos = dedupeWorktrees(codeDir, dirNames, map);

  // 2) The day's commits by repo (all branches).
  const gitByName = {};
  for (const { name, repoDir } of repos) {
    const commits = gitCommitsForDay(repoDir, date, emails);
    if (!commits.length) continue;
    const { minutes, sessions } = sessionizedMinutes(commits);
    gitByName[name] = {
      commits: commits.length,
      minutes,
      sessions,
      first: hhmm(commits[0].iso),
      last: hhmm(commits[commits.length - 1].iso),
      subjects: commits.map((c) => c.subject).join('; '),
    };
  }

  // 3) GitHub activity (on by default), keyed by repo name (= the key in repo-map).
  const ghByRepo = github ? githubActivityForDay(date) : {};

  // 4) Merge: one proposal per repo combining commits + GitHub.
  const allNames = new Set([...Object.keys(gitByName), ...Object.keys(ghByRepo)]);
  const proposals = [];
  for (const name of allNames) {
    const g = gitByName[name];
    const gh = ghByRepo[name] ? ghMinutesAndCounts(ghByRepo[name]) : null;
    if (gh && gh.minutes === 0) continue; // no real events

    const cfg = (map.repos || {})[name];
    const taskId = resolveTaskId(name, cfg, date, map.default_template || 'ad-hoc-<repo>-<date>');
    const moduleSlug = cfg && cfg.module !== undefined ? cfg.module : null;
    const minutes = (g ? g.minutes : 0) + (gh ? gh.minutes : 0);

    const parts = [];
    if (g) {
      const sessTag = g.sessions > 1 ? `, ${g.sessions} sessions` : '';
      parts.push(`${g.commits} commits ${g.first}–${g.last}${sessTag}: ${g.subjects}`);
    }
    if (gh) {
      const txt = ghCountsToText(gh.counts);
      if (txt) parts.push(`GitHub: ${txt}`);
    }
    const notes = `${name} (${parts.join('. ')}). [estimated time, correct it if needed]`;

    const proposal = {
      repo: name,
      task_id: taskId,
      module: moduleSlug,
      commits: g ? g.commits : 0,
      first: g ? g.first : null,
      last: g ? g.last : null,
      time_spent_min: minutes,
      status: 'partial',
      notes,
      estimated: true,
    };
    if (gh) proposal.github = gh.counts;
    proposals.push(proposal);
  }

  proposals.sort((a, b) => b.time_spent_min - a.time_spent_min);
  const result = { date, generated_at: new Date().toISOString(), proposals };
  process.stdout.write(JSON.stringify(result, null, 2) + '\n');
}

main();
