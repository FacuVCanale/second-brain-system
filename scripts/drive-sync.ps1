#!/usr/bin/env pwsh
# second-brain-system - syncs your personal data with Google Drive via rclone BISYNC (Windows).
#
# Your personal data (state/, plans/, log/, reviews/) does NOT travel with the repo
# (it's gitignored). This script reconciles it (both ways) against a private folder
# in your Drive.
#
# Usage:
#   .\scripts\drive-sync.ps1 pull      # reconciles local <-> Drive (what changed on each side wins)
#   .\scripts\drive-sync.ps1 push      # same: with bisync both reconcile in both directions
#   .\scripts\drive-sync.ps1 sync      # explicit alias for the reconciliation
#   .\scripts\drive-sync.ps1 resync    # FIRST TIME / recovery: rebuilds the baseline
#   .\scripts\drive-sync.ps1 conflicts # lists the files in conflict, without syncing
#
# Why bisync (and not `rclone sync`):
#   `rclone sync` mirrors src->dst BLINDLY: a `pull` overwrote your local copy with the
#   Drive one EVEN IF the local one was newer (recurring data loss). bisync is truly
#   bidirectional: it detects the changes on each side since the last baseline and
#   propagates them.
#
# Conflict handling (--conflict-resolve none, the default):
#   A "conflict" = the SAME file changed on BOTH sides since the last sync.
#   bisync leaves BOTH versions renamed and copied to both sides:
#       tasks.md.conflict-local   (Path1 = this machine)
#       tasks.md.conflict-drive   (Path2 = Drive)
#   ...and the plain file no longer exists until it's resolved. The idea: the LLM
#   running the sync MERGES them, rewrites the base, deletes the .conflict-*, and
#   pushes. If you run it by hand with no LLM, this script WARNS you and exits with
#   code 2 (you aren't left silently broken).
#
# First time on THIS machine (or after changing settings / recovering from an error):
#   .\scripts\drive-sync.ps1 resync
#   (bisync keeps a baseline PER MACHINE. Each device needs its own resync the first
#    time. The resync makes a UNION without deleting and on conflict the newest wins:
#    --resync-mode newer.)
#
# Safety net: whatever is overwritten/deleted is archived with a timestamp
#   - local side : <repo>\.drive-backups\<stamp>\
#   - Drive side : gdrive:life-planner/.backups/<stamp>/
#
# Needs an rclone remote called 'gdrive' (see docs/SYNC.md).

param(
  [Parameter(Mandatory)][ValidateSet("pull", "push", "sync", "resync", "conflicts")][string]$Mode,
  [string]$Remote = "gdrive",
  [string]$RemoteDir = "life-planner"
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Folders = @("state", "plans", "log", "reviews")
$Stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"

function Get-Conflicts {
  $found = @()
  foreach ($f in $Folders) {
    $dir = Join-Path $RepoRoot $f
    if (Test-Path $dir) {
      $found += Get-ChildItem -Path $dir -Recurse -File -Include "*.conflict-local", "*.conflict-drive" -ErrorAction SilentlyContinue
    }
  }
  return $found
}

# 'conflicts' subcommand: only lists (local, doesn't touch the network) and exits.
if ($Mode -eq "conflicts") {
  $confs = Get-Conflicts
  if ($confs.Count -eq 0) {
    Write-Host "No conflicts pending." -ForegroundColor Green
  }
  else {
    Write-Host "Conflicts waiting to be merged ($($confs.Count)):" -ForegroundColor Yellow
    $confs | ForEach-Object { Write-Host "  $($_.FullName)" }
    Write-Host ""
    Write-Host "To resolve them: merge each .conflict-local + .conflict-drive pair into the base file,"
    Write-Host "delete the two .conflict-*, and run a push to propagate."
  }
  exit 0
}

# Sanity: does the remote exist?
$ConfigFile = Join-Path $RepoRoot "state/config.json"
if ((Test-Path $ConfigFile) -and ((Get-Content $ConfigFile -Raw) -match '"drive"\s*:\s*false')) {
  Write-Host 'Drive is off ("drive": false in state/config.json): nothing is synced.'
  exit 0
}

$remotes = rclone listremotes 2>$null
if ($remotes -notcontains "${Remote}:") {
  Write-Host "There is no '${Remote}:' remote in rclone." -ForegroundColor Red
  Write-Host "You connect it only once: step 2 of docs/SYNC.md." -ForegroundColor Yellow
  exit 1
}

# Common robustness flags (recommended by the bisync docs).
$Common = @(
  "--create-empty-src-dirs",
  "--conflict-resolve", "none",
  "--conflict-loser", "pathname",
  "--conflict-suffix", "conflict-local,conflict-drive",
  "--resilient", "--recover", "--max-lock", "2m",
  "--tpslimit", "10",
  "--progress"
)

$rc = 0
foreach ($f in $Folders) {
  $local = Join-Path $RepoRoot $f                 # Path1 = local  -> .conflict-local
  $remotePath = "${Remote}:${RemoteDir}/$f"       # Path2 = Drive  -> .conflict-drive
  New-Item -ItemType Directory -Force -Path $local | Out-Null

  $resyncFlags = @()
  if ($Mode -eq "resync") {
    $resyncFlags = @("--resync", "--resync-mode", "newer")
    Write-Host "[resync] $f  (baseline; union without deleting, the newest wins)" -ForegroundColor Cyan
  }
  else {
    Write-Host "[$Mode] $f  (reconciles both ways)" -ForegroundColor Cyan
  }

  $backup1 = Join-Path $RepoRoot ".drive-backups\$Stamp\$f"
  $backup2 = "${Remote}:${RemoteDir}/.backups/$Stamp/$f"

  rclone bisync $local $remotePath @Common @resyncFlags --backup-dir1 $backup1 --backup-dir2 $backup2
  if ($LASTEXITCODE -ne 0) {
    Write-Host "  ! bisync failed on '$f'." -ForegroundColor Red
    if ($Mode -ne "resync") {
      Write-Host "    If it's the first time on this machine (or you changed settings), run:" -ForegroundColor Yellow
      Write-Host "      .\scripts\drive-sync.ps1 resync" -ForegroundColor Yellow
    }
    $rc = 1
  }
}

# Post-run: any conflicts left unresolved?
$confs = Get-Conflicts
if ($confs.Count -gt 0) {
  Write-Host ""
  Write-Host "################################################################" -ForegroundColor Yellow
  Write-Host "#  CONFLICTS: $($confs.Count) file(s) changed on BOTH sides." -ForegroundColor Yellow
  Write-Host "#  bisync left the two versions (.conflict-local / .conflict-drive)." -ForegroundColor Yellow
  Write-Host "#  THEY HAVE TO BE MERGED (ideally by the LLM running the sync):" -ForegroundColor Yellow
  $confs | ForEach-Object { Write-Host "#    $($_.FullName)" -ForegroundColor Yellow }
  Write-Host "#  Merge each pair into the base file, delete the .conflict-*, and push." -ForegroundColor Yellow
  Write-Host "################################################################" -ForegroundColor Yellow
  if ($rc -eq 0) { $rc = 2 }
}

Write-Host ""
if ($rc -eq 0) {
  Write-Host "Done ($Mode) - no conflicts." -ForegroundColor Green
}
elseif ($rc -eq 2) {
  Write-Host "Done ($Mode) BUT with conflicts to resolve (see above)." -ForegroundColor Yellow
}
else {
  Write-Host "Finished with errors ($Mode). See the messages above." -ForegroundColor Red
}
exit $rc
