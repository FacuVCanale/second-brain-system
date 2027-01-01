#!/usr/bin/env bash
# Opens Claude Code on a model that runs on this machine, for this session only. It needs no Claude account, and
# what it reads is not sent to Anthropic. Setup and limits: docs/setup.en.md#which-model-runs-it
#
#   scripts/local.sh                       the same as `claude`, and it takes the same arguments
#   scripts/local.sh -p "/capture call the accountant before Wednesday"
#
# It expects a server that speaks Anthropic's API (llama.cpp, LM Studio, Ollama). If yours isn't the default:
#   LOCAL_URL       where it listens (http://localhost:8080)
#   LOCAL_MODEL     which of its models (the first one it lists)
#   LOCAL_CONTEXT   the context it was started with, in tokens (llama.cpp says it; for the others, 64000)
set -euo pipefail

URL="${LOCAL_URL:-http://localhost:8080}"
URL="${URL%/}"
if ! models="$(curl -fsS -m 5 "$URL/v1/models" 2>/dev/null)"; then
  echo "No model server answers at $URL. Start it, or set LOCAL_URL. How: docs/setup.en.md#which-model-runs-it" >&2
  exit 1
fi
# The context has to be told: for a model it doesn't know, Claude Code assumes a million tokens and never compacts.
if ! found="$(LOCAL_MODEL="${LOCAL_MODEL:-}" LOCAL_CONTEXT="${LOCAL_CONTEXT:-}" python3 -c '
import json, os, sys
models = json.load(sys.stdin).get("data") or []
name = os.environ["LOCAL_MODEL"] or next((m["id"] for m in models), "")
meta = next((m.get("meta") or {} for m in models if m["id"] == name), {})
print(name)
print(os.environ["LOCAL_CONTEXT"] or meta.get("n_ctx") or 64000)
' <<<"$models" 2>/dev/null)" || [ -z "$(head -1 <<<"$found")" ]; then
  echo "The server at $URL has no model loaded. Load one, or name it in LOCAL_MODEL." >&2
  exit 1
fi
MODEL="$(sed -n 1p <<<"$found")"
CONTEXT="$(sed -n 2p <<<"$found")"
if [ "$CONTEXT" -lt 32000 ]; then
  echo "The server started $MODEL with $CONTEXT tokens of context. It needs 32000 at the very least, and 64000 to work well." >&2
  exit 1
fi
echo "Model: $MODEL at $URL, $CONTEXT tokens of context." >&2

unset ANTHROPIC_API_KEY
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
# The same again as settings: an `env` in the user's settings.json would win over the exports, and could point elsewhere.
SETTINGS="$(python3 -c '
import json, os
print(json.dumps({"skipWebFetchPreflight": True, "env": {k: v for k, v in os.environ.items() if k in """
ANTHROPIC_BASE_URL ANTHROPIC_AUTH_TOKEN ANTHROPIC_MODEL ANTHROPIC_DEFAULT_OPUS_MODEL ANTHROPIC_DEFAULT_SONNET_MODEL
ANTHROPIC_DEFAULT_HAIKU_MODEL ANTHROPIC_DEFAULT_FABLE_MODEL CLAUDE_CODE_SUBAGENT_MODEL CLAUDE_CODE_MAX_CONTEXT_TOKENS CLAUDE_CODE_MAX_OUTPUT_TOKENS
CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC CLAUDE_CODE_ATTRIBUTION_HEADER LOCAL_SESSION""".split()}}))')"
exec claude --settings "$SETTINGS" "$@"
