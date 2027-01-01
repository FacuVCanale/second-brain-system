# Sync between devices

Your personal data (`state/`, `plans/`, `log/`, `reviews/`) lives outside the public repo: all of it is `.gitignored`. To have it on more than one computer, it has to be synced to a separate private place.

The recommended route uses **rclone** + **Google Drive**: one CLI, free, cross-platform (Windows + Mac + Linux), with no Drive desktop app to install and no drives to mount. You upload and download with one command.

## Architecture (rclone + Drive)

```
Google Drive (private)
└── life-planner/
    ├── state/    plans/    log/    reviews/
    └── .backups/<timestamp>/   ← safety net

<this repo>/
├── state/ plans/ log/ reviews/   ← real folders, they stay here
└── scripts/drive-sync.{ps1,sh}   ← upload/download against Drive
```

The data **doesn't move** out of the repo. The skills and the viewer write to `state/`, `plans/`, etc. as always. rclone **reconciles** those folders (both ways, through `rclone bisync`) against `Drive:/life-planner/` when you run `pull`/`push`/`sync`. No symlinks, no changes in the code.

> **Why bisync and not `rclone sync`:** `rclone sync` mirrors *blindly* (it makes the destination identical to the source). With that, a `pull` overwrote your local copy with the Drive one **even if the local one was newer** → recurring data loss. `bisync` detects the changes on **each side** since the last baseline and propagates them in both directions; on conflict it leaves both versions for you to merge (see below).

Syncing is optional. With `"drive": false` in `state/config.json` (the example comes that way), `drive-sync` does nothing and the data stays only on that machine. To use Drive, remove that line before the first `resync` (step 3).

## Setup (first device: the one with the data)

### 1. Install rclone

- **Windows:** `scoop install rclone` (or `winget install Rclone.Rclone`)
- **Mac:** `brew install rclone`
- **Linux:** `curl https://rclone.org/install.sh | sudo bash`

### 2. Connect your Google Drive (once)

**First, your own key.** rclone comes with one shared by all its users, and [from April 1, 2027 it will be very limited](https://forum.rclone.org/t/google-drive-and-google-photos-users-action-required/54005/28). Your own is free, and you create it with [rclone's steps](https://rclone.org/drive/#making-your-own-client-id). Don't skip "Publish app": without it, the permission expires after a week. At the end you get a client ID and a client secret.

**Then, the connection**, with those two values:

```bash
rclone config create gdrive drive client_id "YOUR_ID" client_secret "YOUR_SECRET"
```

It opens the browser: sign in with your Google account and accept. Google warns that the app isn't verified; it's the one you just created, so you can go on. You end up with a remote called `gdrive`: `rclone listremotes` has to show `gdrive:`.

If you had already connected it with the shared key, there's no need to start over:

```bash
rclone config update gdrive client_id "YOUR_ID" client_secret "YOUR_SECRET" scope drive
```

> If the terminal can't open a browser (a server), run `rclone authorize "drive" "YOUR_ID" "YOUR_SECRET"` on a machine that can, and paste the token. See https://rclone.org/drive/.

### 3. First `resync` (set the baseline)

The **first run on each machine** is `resync`: bisync has no baseline yet, and it needs one to know what changed afterwards. The `resync` makes a **union without deleting** (it joins what's on both sides) and, on conflict, the newest wins.

On Mac and Linux:

```bash
./scripts/drive-sync.sh resync
```

On Windows:

```powershell
.\scripts\drive-sync.ps1 resync
```

It reconciles `state/ plans/ log/ reviews/` with `gdrive:life-planner/`. The first time, it creates the folders. After this, daily use is `pull`/`push` (see below).

## Setup (second device, e.g. the Mac)

1. Clone **this** repo. Don't load data with `/onboarding`, don't run `/intake` and don't copy the examples before the `resync`: the newest file wins, and one you just created would beat your data.
2. Install rclone (`brew install rclone`).
3. Connect the same Drive. Two options:
   - **Connect again:** the same `rclone config create` as in step 2, with the same client ID and client secret.
   - **Copy the config** from the other computer: copy the file that `rclone config file` prints (on Windows it's usually `%APPDATA%\rclone\rclone.conf`) to its equivalent on the Mac (`~/.config/rclone/rclone.conf`). That way you don't have to sign in again.
4. Set the baseline of **this** machine (each device needs its own `resync` the first time):
   ```bash
   ./scripts/drive-sync.sh resync
   ```

That's it: the Mac now has the same data. From then on, use `pull`/`push`.

## Daily use

The data syncs on demand, not in real time. With bisync, `pull` and `push` do **the same thing** (they reconcile in both directions); the two names stay only out of habit:

- **`pull` when you start** working (you get the latest from Drive and upload whatever was pending).
- **`push` when you finish** (you upload what you changed and download whatever there is).

On Mac and Linux they are `./scripts/drive-sync.sh pull` and `./scripts/drive-sync.sh push`; on Windows, `.\scripts\drive-sync.ps1 pull` and `.\scripts\drive-sync.ps1 push`.

Since you use one computer at a time (not both in parallel) and bisync no longer overwrites what's new, the order matters much less than before. It's still a good idea to `pull` when you start, so you begin with the latest.

### Conflicts

A **conflict** is the same file changed on **both** sides since the last sync (rare if you use one computer at a time, but it can happen). Instead of blindly picking a winner, bisync leaves **both versions**:

```
tasks.md.conflict-local   ← this machine's version (Path1)
tasks.md.conflict-drive   ← Drive's version (Path2)
```

…and the plain `tasks.md` disappears until it's resolved. The idea is to **merge them by meaning** (join the changes from both sides, not discard one), ideally with the LLM that runs the sync. How to resolve them:

1. `./scripts/drive-sync.sh conflicts` lists the pending pairs.
2. Merge each `*.conflict-local` + `*.conflict-drive` pair into the base file (`tasks.md`).
3. Delete the two `.conflict-*`.
4. `push` to propagate the merge and the deletions to Drive.

`state/intake.json` is the exception: it merges by itself the next time `/intake` runs.

If you run the sync by hand with no LLM and there's a conflict, the script **warns you loudly and exits with code 2** so you aren't left silently broken.

### Safety net

The scripts use `rclone bisync` with `--backup-dir1`/`--backup-dir2`: if a run overwrites or deletes something, the old version is archived with a timestamp instead of being lost.
- Drive side → `gdrive:life-planner/.backups/<date>/`
- local side → `<repo>/.drive-backups/<date>/` (gitignored)

Also, `--resilient --recover` make an interrupted run recover by itself on the next one; if bisync ends up in a state it can't reconcile, run `resync` to rebuild the baseline.

### Automate it (optional)

You can hang the sync on a scheduled task (Windows Task Scheduler / `launchd` on Mac), or run it from a Claude Code hook. Careful: if you automate it with no LLM in the loop, a conflict stays as unresolved `.conflict-*` files until someone merges them.

## Privacy

The `gdrive` remote points to **your** private Drive. This (public) repo never sees your data: `state/`, `plans/`, `log/`, `reviews/` stay in `.gitignore`, and rclone uploads to a private folder in your account. The OAuth token lives in your local `rclone.conf`: don't commit it.

---

## See it in Obsidian

The data stays in this repo; the vault shows it through a link, `~/second-brain/life-planner`. `python3 scripts/setup.py vault` creates it, and also recreates it if you moved the repo.

If you built the vault on your own, add `/life-planner` to its `.gitignore`, so the data doesn't get into another repo that way.

## Troubleshooting

- **Windows: "script is not digitally signed / execution policy"** → run the script with a one-off bypass: `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\drive-sync.ps1 push`. Or allow scripts for your user once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- **`rclone: command not found`** → it isn't in the PATH. Reopen the terminal or check the installation.
- **`There is no 'gdrive:' remote in rclone`** → Drive isn't connected yet (step 2).
- **The browser doesn't open** → `rclone authorize "drive" "YOUR_ID" "YOUR_SECRET"` on another machine and paste the token; see https://rclone.org/drive/.
- **Mac: `permission denied`** → `chmod +x scripts/drive-sync.sh`.
- **Recover something that was overwritten** → look in `.backups/<date>/` (Drive) or `.drive-backups/<date>/` (local).
- **`cannot find prior Path1 or Path2 listings`** → there's no baseline on this machine (first time, or it got corrupted). Run `resync`.
- **`.conflict-local` / `.conflict-drive` files left behind** → there was a conflict that wasn't resolved. List them with `drive-sync.sh conflicts`, merge them into the base file, delete the `.conflict-*` and `push`.
- **`Error 403: ... rateLimitExceeded` / Drive API quota** → it's almost always rclone's shared key: use your own, as step 2 says. The scripts already go slowly (`--tpslimit 10`).
