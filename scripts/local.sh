#!/usr/bin/env bash
# Opens Claude Code on a model that runs on this machine, for this session only. It needs no Claude account, and
# what it reads is not sent to Anthropic. Setup and limits: docs/setup.en.md#which-model-runs-it
#
#   scripts/local.sh                       the same as `claude`, and it takes the same arguments
#   scripts/local.sh -p "/capture call the accountant before Wednesday"
#
# It expects a server that speaks Anthropic's API (llama.cpp, LM Studio, Ollama). If yours isn't the default:
#   LOCAL_URL       where it listens (http://localhost:8080)
#   LOCAL_MODEL     which of its models, if it has more than one
#   LOCAL_CONTEXT   the context it was started with, in tokens (llama.cpp says it; for the others, 64000)
set -euo pipefail

URL="${LOCAL_URL:-http://localhost:8080}"
URL="${URL%/}"; URL="${URL%/v1}"
case "$URL" in [Hh][Tt][Tt][Pp]://*|[Hh][Tt][Tt][Pp][Ss]://*) ;; *) URL="http://$URL" ;; esac
# With a proxy configured, Claude Code sends it even what goes to localhost: the whole conversation would leave the machine.
host="$(python3 -c 'import sys, urllib.parse; print(urllib.parse.urlsplit(sys.argv[1]).hostname or "")' "$URL")"
NO_PROXY="${NO_PROXY:-${no_proxy:-}}"
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}localhost,127.0.0.1,$host"
export no_proxy="$NO_PROXY"
for arg in "$@"; do
  case "$arg" in
    --settings|--settings=*) echo "scripts/local.sh needs --settings for itself. Put yours in .claude/settings.local.json." >&2; exit 64 ;;
  esac
done
if ! models="$(curl -fsS -m 5 "$URL/v1/models" 2>/dev/null)"; then
  echo "No model server answers at $URL. Start it, or set LOCAL_URL. How: docs/setup.en.md#which-model-runs-it" >&2
  exit 1
fi
# The context has to be told: for a model it doesn't know, Claude Code assumes a million tokens and never compacts.
found="$(URL="$URL" LOCAL_MODEL="${LOCAL_MODEL:-}" LOCAL_CONTEXT="${LOCAL_CONTEXT:-}" python3 -c '
import json, os, sys
url, name, context = (os.environ[k] for k in ("URL", "LOCAL_MODEL", "LOCAL_CONTEXT"))
try:
    models = [m for m in json.load(sys.stdin).get("data") or [] if m.get("id")]
except (ValueError, AttributeError):
    sys.exit(f"What answers at {url} is not a model server. Set LOCAL_URL.")
if not models:
    sys.exit(f"The server at {url} has no model. Load one, or download it first. How: docs/setup.en.md#which-model-runs-it")
have = ", ".join(x["id"] for x in models)
if not name and len(models) > 1:
    sys.exit(f"The server at {url} has several models: {have}. Say which one with LOCAL_MODEL.")
# Ollama lists qwen3.5:latest and also takes qwen3.5.
m = next((m for m in models if not name or name in (m["id"], m["id"].split(":")[0])), None)
if not m:
    sys.exit(f"The server at {url} does not have {name}. It has: {have}.")
if context and not context.isdigit():
    sys.exit(f"LOCAL_CONTEXT is a number of tokens, like 64000, not {context}.")
print(name or m["id"])
try:
    print(context or int(m["meta"]["n_ctx"]) or 64000)
except (KeyError, TypeError, ValueError):
    print(64000)
' <<<"$models")" || exit 1
MODEL="$(sed -n 1p <<<"$found")"
CONTEXT="$(sed -n 2p <<<"$found")"
if [ "$CONTEXT" -lt 32000 ]; then
  echo "The server started $MODEL with $CONTEXT tokens of context. It needs 32000 at the very least, and 64000 to work well." >&2
  exit 1
fi
echo "Model: $MODEL at $URL, $CONTEXT tokens of context." >&2

unset ANTHROPIC_API_KEY ANTHROPIC_UNIX_SOCKET
export ANTHROPIC_BASE_URL="$URL" ANTHROPIC_AUTH_TOKEN=local
export LOCAL_SESSION=1  # input/intake.py skips the calendar and the mail, which need a Claude account
# Every name Claude Code can ask for, including the ones it uses in the background, is the same local model.
export ANTHROPIC_MODEL="$MODEL" ANTHROPIC_DEFAULT_OPUS_MODEL="$MODEL" ANTHROPIC_DEFAULT_SONNET_MODEL="$MODEL" \
  ANTHROPIC_DEFAULT_HAIKU_MODEL="$MODEL" ANTHROPIC_DEFAULT_FABLE_MODEL="$MODEL" CLAUDE_CODE_SUBAGENT_MODEL="$MODEL"
export CLAUDE_CODE_MAX_CONTEXT_TOKENS="$CONTEXT"
# A small model sometimes gets stuck repeating itself: this cuts it in minutes, and not after 32000 tokens.
export CLAUDE_CODE_MAX_OUTPUT_TOKENS="${CLAUDE_CODE_MAX_OUTPUT_TOKENS:-8000}"
# No telemetry, error reports or updates, and no header that changes on each call and spoils the server's cache.
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 CLAUDE_CODE_ATTRIBUTION_HEADER=0
# What that one doesn't cover: the user's own OpenTelemetry, which can carry what they write, and looking for the plugin marketplace.
export CLAUDE_CODE_ENABLE_TELEMETRY="" ENABLE_BETA_TRACING_DETAILED="" BETA_TRACING_ENDPOINT="" CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL=1
# Its own notes stay in ~/.claude, where the next session of plain `claude` in this folder reads them, and sends them to Anthropic.
export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
# The same again as settings: an `env` in the user's settings.json would win over the exports, and could point elsewhere.
# The cloud providers go off in both places: with one of them on, Claude Code ignores the address above.
CLOUDS="BEDROCK VERTEX FOUNDRY MANTLE ANTHROPIC_AWS ANTHROPIC_GOOGLE_CLOUD GATEWAY"
for cloud in $CLOUDS; do unset "CLAUDE_CODE_USE_$cloud"; done
SETTINGS="$(CLOUDS="$CLOUDS" python3 -c '
import json, os
env = {k: v for k, v in os.environ.items() if k in """
ANTHROPIC_BASE_URL ANTHROPIC_AUTH_TOKEN ANTHROPIC_MODEL ANTHROPIC_DEFAULT_OPUS_MODEL ANTHROPIC_DEFAULT_SONNET_MODEL
ANTHROPIC_DEFAULT_HAIKU_MODEL ANTHROPIC_DEFAULT_FABLE_MODEL CLAUDE_CODE_SUBAGENT_MODEL CLAUDE_CODE_MAX_CONTEXT_TOKENS
CLAUDE_CODE_MAX_OUTPUT_TOKENS CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC CLAUDE_CODE_ATTRIBUTION_HEADER CLAUDE_CODE_ENABLE_TELEMETRY
ENABLE_BETA_TRACING_DETAILED BETA_TRACING_ENDPOINT
CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL CLAUDE_CODE_DISABLE_AUTO_MEMORY NO_PROXY no_proxy LOCAL_SESSION""".split()}
env.update({"CLAUDE_CODE_USE_" + c: "" for c in os.environ["CLOUDS"].split()}, ANTHROPIC_API_KEY="", ANTHROPIC_UNIX_SOCKET="")
# Auto mode needs a Claude model to decide what is safe: without one, it asks before each change. And no list of allowed models replaces the local one.
print(json.dumps({"skipWebFetchPreflight": True, "disableAutoMode": "disable", "enforceAvailableModels": False, "env": env}))')"
[ -t 1 ] || exec claude --settings "$SETTINGS" "$@"
status=0
claude --settings "$SETTINGS" "$@" || status=$?
# Claude Code says goodbye with `claude --resume <id>`, which would send Anthropic everything this session read.
echo "This was a local session. To pick it up again: $0 --resume, not plain \`claude\`, which would send it to Anthropic." >&2
exit "$status"
