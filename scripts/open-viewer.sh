#!/usr/bin/env bash
# Starts the viewer (if it isn't running) and opens the front end in the browser.
# /plan-today calls it at the end, but you can also run it on its own:  bash scripts/open-viewer.sh [port]
set -e
PORT="${1:-5173}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# is a viewer already answering on that port?
is_the_viewer() { curl -s "http://localhost:$PORT/api/dates" | grep -q '"plans"'; }
is_current() { curl -s "http://localhost:$PORT/api/dates" | grep -qE '"format": *2\b'; }
# One left running since before an update gives the new pages the old data: it has to start again.
if is_the_viewer && ! is_current; then
  old="$(lsof -nP -ti "tcp:$PORT" -sTCP:LISTEN 2>/dev/null | head -1 || true)"
  case "$([ -n "$old" ] && ps -o command= -p "$old")" in
    *viewer/serve.js*) kill "$old"; for i in $(seq 1 15); do is_the_viewer || break; sleep 0.2; done ;;
    *) echo "The viewer on port $PORT is from an older version. Close it and run this again." >&2; exit 1 ;;
  esac
fi
if ! is_the_viewer; then
  if curl -s -o /dev/null "http://localhost:$PORT/"; then
    echo "Something else is using port $PORT. Try: bash scripts/open-viewer.sh 5174" >&2
    exit 1
  fi
  ( cd "$ROOT" && nohup node viewer/serve.js "$PORT" >/tmp/second-brain-system-viewer.log 2>&1 & )
  # wait for it to come up (~3s at most)
  for i in $(seq 1 15); do
    sleep 0.2
    is_the_viewer && break
  done
fi

URL="http://localhost:$PORT/"
# open it in the browser (macOS: open; Linux: xdg-open)
open "$URL" 2>/dev/null || xdg-open "$URL" 2>/dev/null || echo "Viewer at $URL"
echo "Viewer ready at $URL"
