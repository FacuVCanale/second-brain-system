#!/bin/bash
# Weekly task cleanup: on Sundays at 06:00 it leaves in reviews/ a proposal of what to close, update
# or merge, to be applied in the chat. It doesn't edit state/.
#
# launchd calls it every hour (template in scripts/launchd/); the gate decides.
# It runs if the last good run is older than the last Sunday 06:00: that way it catches up if the Mac was asleep.
# The time is the one of `cleanup_timezone` in state/config.json, whatever zone the Mac is in.
# With no mark (just installed) it waits for next Sunday.
#
#   scripts/weekly-cleanup.sh              # what launchd runs
#   scripts/weekly-cleanup.sh --dry-run    # says what the gate decides and touches nothing
#   CLEANUP_NOW='2026-12-20 06:01' scripts/weekly-cleanup.sh --dry-run   # pretend time, in that zone
#
# Log: ~/Library/Logs/planner-weekly-cleanup.log. The other CLEANUP_* variables are for the tests.
# bash 3.2 (the one in macOS).
set -uo pipefail

# launchd doesn't bring the user's PATH: gh, rclone and python3 are usually in homebrew; claude, in ~/.local/bin.
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

REPO="${CLEANUP_REPO:-$(cd "$(dirname "$0")/.." && pwd -P)}"
# The folder that holds the repos: Claude can read all of it. If this repo sits right in the home folder, only this repo.
CODE="${CLEANUP_CODE:-$(dirname "$REPO")}"
case "$CODE" in "$HOME"|"$(cd "$HOME" && pwd -P)"|/) CODE="$REPO" ;; esac
VAULT="${CLEANUP_VAULT:-$HOME/second-brain}"
CACHE="${CLEANUP_CACHE:-$HOME/.cache/planner-cleanup}"
LOG="${CLEANUP_LOG:-$HOME/Library/Logs/planner-weekly-cleanup.log}"
CLAUDE="${CLEANUP_CLAUDE:-$(command -v claude || echo "$HOME/.local/bin/claude")}"
OSASCRIPT="${CLEANUP_OSASCRIPT:-/usr/bin/osascript}"
MARK="$CACHE/last"             # epoch of the start of the last good run
OLD_MARK="${CACHE%/*}/planner-limpieza/ultima"   # the same, from before the repo was in English
FAILURES="$CACHE/failures"     # "<cycle> <n>": failed claude runs in this cycle
LOCK="$CACHE/lock"
MAX_FAILURES=3                 # each attempt spends tokens: don't retry every hour forever
CLAUDE_LIMIT=5400              # seconds

# With no config, or without that key, the planner's default zone applies.
ZONE="$(python3 -c 'import json, sys
sys.path.insert(0, sys.argv[1] + "/scripts")
from vocabulary import canon_keys
print(canon_keys("config", json.load(open(sys.argv[1] + "/state/config.json"))).get("cleanup_timezone", ""))' \
  "$REPO" 2>/dev/null)"
ZONE="${ZONE:-America/Argentina/Buenos_Aires}"
in_zone() { TZ="$ZONE" /bin/date "$@"; }

DRY=0
case "${1:-}" in
  '') ;;
  --dry-run) DRY=1 ;;
  *) echo "usage: weekly-cleanup.sh [--dry-run]" >&2; exit 64 ;;
esac

if [ -n "${CLEANUP_NOW:-}" ]; then
  if [ "$DRY" = 0 ] && [ -z "${CLEANUP_REPO:-}" ]; then
    echo "CLEANUP_NOW only works with --dry-run: nothing runs for real at a pretend time" >&2
    exit 64
  fi
  NOW="$(in_zone -j -f '%Y-%m-%d %H:%M:%S' "$CLEANUP_NOW:00" +%s)" || exit 64
else
  NOW="$(/bin/date +%s)"
fi

# ---------- gate ----------

# Epoch of the last Sunday 06:00 already past.
last_sunday() {
  local day back
  day="$(in_zone -r "$1" +%u)"        # 1 = Monday … 7 = Sunday
  back=$((day % 7))
  if [ "$day" = 7 ] && [ "$(in_zone -r "$1" +%H)" -lt 6 ]; then back=7; fi
  in_zone -r "$1" -v-"${back}"d -v6H -v0M -v0S +%s
}

CYCLE="$(last_sunday "$NOW")"
TODAY="$(in_zone -r "$NOW" +%Y-%m-%d)"
LAST=""
KNOWN="$MARK"; [ -f "$MARK" ] || KNOWN="$OLD_MARK"
if [ -f "$KNOWN" ]; then
  read -r LAST < "$KNOWN" || true
  case "$LAST" in ''|*[!0-9]*) LAST="" ;; esac
  # an old one counts if that cleanup was still running: from months ago, this is a new install
  if [ "$KNOWN" = "$OLD_MARK" ] && [ "${LAST:-0}" -lt $((CYCLE - 8 * 86400)) ]; then LAST=""; fi
fi

if [ -n "$LAST" ]; then
  if [ "$LAST" -lt "$CYCLE" ]; then DECISION=run; else DECISION=no; fi
elif [ "$TODAY" = "$(in_zone -r "$CYCLE" +%Y-%m-%d)" ]; then
  DECISION=run                        # no mark, but today is the Sunday in question
else
  DECISION=seed                       # just installed: the first one is next Sunday
fi

readable() { in_zone -r "$1" '+%a %Y-%m-%d %H:%M %Z'; }

if [ "$DRY" = 1 ]; then
  echo "now:           $(readable "$NOW")"
  echo "last Sunday:   $(readable "$CYCLE")"
  if [ -n "$LAST" ]; then echo "last run:      $(readable "$LAST")"; else echo "last run:      no mark"; fi
  case "$DECISION" in
    run)  echo "decision:      RUNS" ;;
    no)   echo "decision:      DOES NOT RUN (this week's is already done)" ;;
    seed) echo "decision:      DOES NOT RUN (just installed: waits for next Sunday)" ;;
  esac
  exit 0
fi

mkdir -p "$CACHE" "$(dirname "$LOG")"
exec >> "$LOG" 2>&1
log() { echo "[$(/bin/date '+%Y-%m-%d %H:%M:%S %Z')] $*"; }

if [ "$DECISION" = no ]; then exit 0; fi
if [ "$DECISION" = seed ]; then
  echo "$NOW" > "$MARK"
  log "no mark: installed today, the first cleanup is next Sunday 06:00"
  exit 0
fi

ATTEMPTS=0
if [ -f "$FAILURES" ]; then
  read -r c n < "$FAILURES" || true
  if [ "${c:-}" = "$CYCLE" ]; then ATTEMPTS="${n:-0}"; fi
fi
if [ "$ATTEMPTS" -ge "$MAX_FAILURES" ]; then exit 0; fi   # it already said so when it hit the cap

# ---------- lock ----------

if ! mkdir "$LOCK" 2>/dev/null; then
  owner="$(cat "$LOCK/pid" 2>/dev/null)"
  if [ -n "$owner" ] && ps -p "$owner" -o command= 2>/dev/null | grep -q weekly-cleanup; then
    log "a run is already in progress (pid $owner)"
    exit 0
  fi
  log "orphan lock (pid ${owner:-?}): taking it"
  rm -rf "$LOCK"
  mkdir "$LOCK" || exit 1
fi
echo $$ > "$LOCK/pid"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/planner-cleanup.XXXXXX")"
trap 'rm -rf "$LOCK" "$TMP"' EXIT

notify() {  # title, text
  "$OSASCRIPT" -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' \
    -e 'end run' "$1" "$2" || log "could not show the notification"
}

fail() {
  log "FAILED: $1"
  notify "Weekly cleanup: failed" "$1. Log: $LOG"
  exit 1
}

# rclone writes thousands of progress lines: only the end goes to the log, and only if it fails.
sync_drive() {
  ./scripts/drive-sync.sh "$1" > "$TMP/sync.txt" 2>&1 && return 0
  tail -n 40 "$TMP/sync.txt"
  return 1
}

cd "$REPO" || fail "$REPO does not exist"
log "starting the cleanup of the cycle $(readable "$CYCLE")"

sync_drive pull || fail "drive-sync pull"

# If this cycle's proposal is already written (the push failed), claude isn't paid for again.
OUTPUT=""
for f in reviews/weekly-cleanup-????-??-??.md; do
  [ -f "$f" ] || continue
  d="${f#reviews/weekly-cleanup-}"; d="${d%.md}"
  if [ ! "$d" \< "$(in_zone -r "$CYCLE" +%Y-%m-%d)" ]; then OUTPUT="$f"; fi
done

if [ -n "$OUTPUT" ]; then
  log "the proposal was already written: $OUTPUT"
else
  python3 scripts/check-tasks.py --json > "$TMP/check.json" || fail "check-tasks.py"

  # Assignment: the scope and the alerts go in the prompt, so claude doesn't work them out again.
  python3 - "$TMP" "$TODAY" "$CODE" "$VAULT" <<'PY' || fail "could not put the assignment together"
import json, pathlib, re, sys
tmp, today = pathlib.Path(sys.argv[1]), sys.argv[2]
code, vault = sys.argv[3], sys.argv[4]
r = json.loads((tmp / "check.json").read_text())
scope = [m for m in r["milestones"] if m["priority"] in ("must", "should")
         and not re.match(r"(paused|closed)", m["status"])]
if not scope:
    sys.exit("no `must` or `should` milestone in tasks.md")
(tmp / "ids.txt").write_text("\n".join(i for m in scope for i in [m["id"] or m["name"]] + m["tasks"]))
l = ["Read `.claude/skills/weekly-cleanup/SKILL.md` and do its \"Generate the proposal\" section, all of it.",
     "Today is %s. Your final answer is the body of the file, with no frontmatter and no greeting." % today,
     "Repos: `%s/<repo>`. Vault: `%s`." % (code, vault), "",
     "## Scope (every id gets a verdict)", ""]
for m in scope:
    closing = m["closes_when"] or "MISSING"
    if closing.startswith("—"):
        closing = "none, by the user's decision; don't propose one"
    l.append("- %s (%s, %s; closes when: %s): %s" % (m["id"], m["priority"], m["status"],
             closing, ", ".join(m["tasks"]) or "no open tasks"))
l += ["", "## Alerts from check-tasks.py, just now", ""]
l += ["- " + a["text"] for a in r["alerts"]] + ["- (could not check) " + n for n in r["notes"]]
(tmp / "assignment.md").write_text("\n".join(l) + "\n")
PY

  # Read-only. --restricted ignores the user's settings (which may allow more) and confines
  # Read/Grep/Glob to the repo and the --add-dir ones; dontAsk rejects everything that isn't on this list.
  ALLOWED=(Read Grep Glob
    'Bash(gh issue view *)' 'Bash(gh issue list *)' 'Bash(gh pr view *)' 'Bash(gh pr list *)'
    'Bash(gh search prs *)' 'Bash(gh search issues *)' 'Bash(gh search commits *)'
    'Bash(git log *)' 'Bash(git show *)' 'Bash(ls *)'
    'Bash(python3 scripts/check-tasks.py)' 'Bash(python3 scripts/check-tasks.py *)')
  # `git -C` goes with each path spelled out: `git -C * log *` would let `git -C x push origin log` through.
  for g in "$CODE"/*/.git "$VAULT/.git"; do
    [ -e "$g" ] || continue
    r="${g%/.git}"
    ALLOWED+=("Bash(git -C $r log *)" "Bash(git -C $r show *)")
  done
  FORBIDDEN=('Bash(*--output*)' 'Read(**/.env*)')
  # The finances folder stays closed under any of its names; without the list, nothing runs.
  FINANCES="$(PYTHONPATH=scripts python3 -c 'from vocabulary import words
print("\n".join(words("vault", "Finances")))')" || fail "could not read vocabulary.json"
  while IFS= read -r f; do FORBIDDEN+=("Read(/$VAULT/$f/**)"); done <<< "$FINANCES"

  READABLE=("$CODE")
  [ -d "$VAULT" ] && READABLE+=("$VAULT")

  # caffeinate: so it doesn't fall asleep halfway. perl: macOS has no `timeout`.
  caffeinate -i perl -e 'alarm shift; exec @ARGV or die' "$CLAUDE_LIMIT" \
    "$CLAUDE" -p --restricted --tools "Read,Grep,Glob,Bash" --strict-mcp-config --permission-mode dontAsk \
    --model claude-opus-5-5 --effort medium --output-format json --no-session-persistence \
    --add-dir "${READABLE[@]}" --allowedTools "${ALLOWED[@]}" --disallowedTools "${FORBIDDEN[@]}" \
    < "$TMP/assignment.md" > "$TMP/claude.json" 2> "$TMP/claude.err"
  rc=$?

  # Validates the answer and writes it in one go. An id of the scope left unnamed doesn't sink the run: it's noted at the top.
  OUTPUT="reviews/weekly-cleanup-$TODAY.md"
  if [ "$rc" != 0 ] || ! python3 - "$TMP" "$TODAY" "$OUTPUT" <<'PY'
import json, os, pathlib, re, sys
tmp, today, output = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3])
d = json.loads((tmp / "claude.json").read_text())
text = (d.get("result") or "").strip()
if d.get("is_error") or "## To close" not in text:
    sys.exit("invalid answer from claude (%s): %s" % (d.get("subtype"), text[:500]))
text = text[text.index("## To close"):]
missing = [i for i in (tmp / "ids.txt").read_text().splitlines()
           if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(i), text)]
head = ["---", "kind: weekly-cleanup", "date: " + today, "status: pending", "---", "",
        "# Weekly cleanup " + today, ""]
if missing:
    head += ["**Left without a verdict:** " + ", ".join(missing), ""]
partial = output.with_suffix(".partial")
partial.write_text("\n".join(head) + text + "\n")
os.replace(partial, output)
print("claude: %s turns, %s USD equivalent, %d commands rejected, %d ids without a verdict" % (
    d.get("num_turns"), d.get("total_cost_usd"), len(d.get("permission_denials") or []), len(missing)))
PY
  then
    tail -n 20 "$TMP/claude.err"
    [ "$rc" != 0 ] && head -c 1000 "$TMP/claude.json"
    ATTEMPTS=$((ATTEMPTS + 1))
    echo "$CYCLE $ATTEMPTS" > "$FAILURES"
    if [ "$ATTEMPTS" -ge "$MAX_FAILURES" ]; then
      fail "claude failed $ATTEMPTS times (exited with $rc): no more retries until next Sunday"
    fi
    fail "claude (exited with $rc), attempt $ATTEMPTS of $MAX_FAILURES; retrying in an hour"
  fi
fi

sync_drive push || fail "drive-sync push (the proposal is in $OUTPUT)"

echo "$NOW" > "$MARK"
rm -f "$FAILURES"
log "ready: $OUTPUT"
notify "Weekly cleanup ready" "To apply: $OUTPUT"
