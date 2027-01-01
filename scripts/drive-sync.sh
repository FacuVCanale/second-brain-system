#!/usr/bin/env bash
# second-brain-system - syncs your personal data with Google Drive via rclone BISYNC (Mac/Linux).
#
# Your personal data (state/, plans/, log/, reviews/) does NOT travel with the repo
# (it's gitignored). This script reconciles it (both ways) against a private folder
# in your Drive.
#
# Usage:
#   ./scripts/drive-sync.sh pull      # reconciles local <-> Drive (what changed on each side wins)
#   ./scripts/drive-sync.sh push      # same: with bisync both reconcile in both directions
#   ./scripts/drive-sync.sh sync      # explicit alias for the reconciliation
#   ./scripts/drive-sync.sh resync    # FIRST TIME / recovery: rebuilds the baseline
#   ./scripts/drive-sync.sh conflicts # lists the files in conflict, without syncing
#
# Why bisync (and not `rclone sync`):
#   `rclone sync` mirrors src->dst BLINDLY: a `pull` overwrote your local copy with the
#   Drive one EVEN IF the local one was newer (recurring data loss). bisync is truly
#   bidirectional: it detects the changes on each side since the last baseline and
#   propagates them. pull/push are now the same reconcile (the "pull when you start /
#   push when you finish" flow stays), but what's new on either side is no longer
#   overwritten.
#
# Conflict handling (--conflict-resolve none, the default):
#   A "conflict" = the SAME file changed on BOTH sides since the last sync.
#   Instead of blindly picking a winner (which would lose the other side's changes),
#   bisync leaves BOTH versions renamed and copied to both sides:
#       tasks.md.conflict-local   (this machine's version / Path1)
#       tasks.md.conflict-drive   (Drive's version / Path2)
#   ...and the plain `tasks.md` no longer exists until it's resolved. The idea is that
#   the LLM running the sync MERGES them by meaning (joins the changes of both),
#   rewrites `tasks.md`, and deletes the .conflict-* on both sides (a later push
#   propagates the merge and the deletions). If you run the sync by hand with no LLM,
#   this script WARNS you loudly and exits with code 2 so you aren't left silently broken.
#
# First time on THIS machine (or after changing settings / recovering from an error):
#   ./scripts/drive-sync.sh resync
#   (bisync keeps a baseline PER MACHINE in rclone's cache-dir:
#    macOS  -> ~/Library/Caches/rclone/bisync/
#    Linux  -> ~/.cache/rclone/bisync/
#    (check yours with `rclone config paths`). Each device needs its own `resync`
#    the first time. The resync makes a UNION without deleting anything and, on
#    conflict, the newest wins: --resync-mode newer.)
#
# Safety net: whatever is overwritten/deleted is archived with a timestamp
#   - local side : <repo>/.drive-backups/<stamp>/   (gitignored)
#   - Drive side : gdrive:life-planner/.backups/<stamp>/
#
# Needs an rclone remote called 'gdrive' (see docs/SYNC.md).
# Works with bash 3.2 (the macOS default): no mapfile or optional arrays.

set -uo pipefail

MODE="${1:-}"
REMOTE="${RCLONE_REMOTE:-gdrive}"
REMOTE_DIR="${RCLONE_REMOTE_DIR:-life-planner}"

case "$MODE" in
  pull|push|sync|resync|conflicts) ;;
  *)
    echo "usage: ./scripts/drive-sync.sh pull|push|sync|resync|conflicts" >&2
    echo "  pull|push|sync : reconciles local <-> Drive (both ways)" >&2
    echo "  resync         : first time on this machine or recovery (rebuilds the baseline)" >&2
    echo "  conflicts      : lists the files in conflict waiting to be merged" >&2
    exit 1
    ;;
esac

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FOLDERS="state plans log reviews"
STAMP="$(date +%Y-%m-%d_%H%M%S)"

# Prints (one per line) the files in conflict that bisync left. Empty if there are none.
scan_conflicts() {
  for f in $FOLDERS; do
    find "$REPO_ROOT/$f" -type f \( -name '*.conflict-local' -o -name '*.conflict-drive' \) 2>/dev/null
  done
}

# 'conflicts' subcommand: only lists (local, doesn't touch the network) and exits.
if [ "$MODE" = "conflicts" ]; then
  confs="$(scan_conflicts)"
  if [ -z "$confs" ]; then
    echo "No conflicts pending."
  else
    n="$(printf '%s\n' "$confs" | grep -c .)"
    echo "Conflicts waiting to be merged ($n):"
    printf '%s\n' "$confs" | while IFS= read -r p; do [ -n "$p" ] && echo "  $p"; done
    echo ""
    echo "To resolve them: merge each .conflict-local + .conflict-drive pair into the base"
    echo "file, delete the two .conflict-*, and run a push to propagate."
  fi
  exit 0
fi

# Without Drive: `"drive": false` in state/config.json. The data stays only on this machine.
if grep -Eq '"drive"[[:space:]]*:[[:space:]]*false' "$REPO_ROOT/state/config.json" 2>/dev/null; then
  echo 'Drive is off ("drive": false in state/config.json): nothing is synced.'
  exit 0
fi

# Sanity: does the remote exist?
if ! rclone listremotes | grep -qx "${REMOTE}:"; then
  echo "There is no '${REMOTE}:' remote in rclone." >&2
  echo "You connect it only once: step 2 of docs/SYNC.md." >&2
  echo 'Or, if you are not going to use Drive, set "drive": false in state/config.json.' >&2
  exit 1
fi

# Common robustness flags (recommended by the bisync docs):
#   --conflict-resolve none  : does NOT pick a winner; leaves both versions renamed (see header)
#   --conflict-loser pathname + --conflict-suffix : telling suffixes .conflict-local / .conflict-drive
#   --resilient --recover    : recovers by itself from interruptions / aborted runs
#   --max-lock 2m            : refreshes the lock so a hung run doesn't block the next one
#   --tpslimit 10            : eases the pressure on the Drive API quota (avoids 403 rate-limit)
COMMON="--create-empty-src-dirs \
  --conflict-resolve none --conflict-loser pathname \
  --conflict-suffix conflict-local,conflict-drive \
  --resilient --recover --max-lock 2m --tpslimit 10 --progress"

rc=0
for f in $FOLDERS; do
  local_path="$REPO_ROOT/$f"                 # Path1 = local  -> suffix .conflict-local
  remote_path="${REMOTE}:${REMOTE_DIR}/$f"   # Path2 = Drive  -> suffix .conflict-drive
  mkdir -p "$local_path"

  resync_flags=""
  if [ "$MODE" = "resync" ]; then
    # --resync-mode newer: when rebuilding the baseline, on conflict the newest wins
    # (the default would be 'path1' = always local; 'newer' doesn't lose fresh data from Drive).
    resync_flags="--resync --resync-mode newer"
    echo "[resync] $f  (baseline; union without deleting, the newest wins)"
  else
    echo "[$MODE] $f  (reconciles both ways)"
  fi

  # COMMON / resync_flags have no spaces in their values -> the word splitting is intentional.
  # shellcheck disable=SC2086
  if ! rclone bisync "$local_path" "$remote_path" $COMMON $resync_flags \
        --backup-dir1 "$REPO_ROOT/.drive-backups/$STAMP/$f" \
        --backup-dir2 "${REMOTE}:${REMOTE_DIR}/.backups/$STAMP/$f"; then
    echo "  ! bisync failed on '$f'." >&2
    if [ "$MODE" != "resync" ]; then
      echo "    If it's the first time on this machine (or you changed settings), run:" >&2
      echo "      ./scripts/drive-sync.sh resync" >&2
    fi
    rc=1
  fi
done

# Post-run: any conflicts left unresolved?
confs="$(scan_conflicts)"
if [ -n "$confs" ]; then
  n="$(printf '%s\n' "$confs" | grep -c .)"
  echo ""
  echo "################################################################"
  echo "#  CONFLICTS: $n file(s) changed on BOTH sides."
  echo "#  bisync left the two versions (.conflict-local / .conflict-drive)."
  echo "#  THEY HAVE TO BE MERGED (ideally by the LLM running the sync):"
  printf '%s\n' "$confs" | while IFS= read -r p; do [ -n "$p" ] && echo "#    $p"; done
  echo "#  Merge each pair into the base file, delete the .conflict-*, and push."
  echo "################################################################"
  [ "$rc" = "0" ] && rc=2
fi

echo ""
if [ "$rc" = "0" ]; then
  echo "Done ($MODE) - no conflicts."
elif [ "$rc" = "2" ]; then
  echo "Done ($MODE) BUT with conflicts to resolve (see above)."
else
  echo "Finished with errors ($MODE). See the messages above."
fi
exit $rc
