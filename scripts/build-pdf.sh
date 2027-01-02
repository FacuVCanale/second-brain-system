#!/bin/bash
# Rebuilds docs/guia.es.pdf and docs/guide.en.pdf from their Markdown.
# Needs: pandoc 3.8+, pdftotext (poppler), Google Chrome (or CHROME=<binary>) and network access (Mermaid loads from a CDN).
set -euo pipefail
cd "$(dirname "$0")/.."
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
for cmd in pandoc pdftotext; do
  command -v "$cmd" >/dev/null || { echo "$cmd not found; install it first" >&2; exit 1; }
done
[ -x "$CHROME" ] || { echo "Chrome not found at $CHROME; set CHROME=<binary>" >&2; exit 1; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/head.html" <<'HTML'
<style>
  @page { size: A4; margin: 16mm 14mm; }
  .mermaid, .mermaid * { hyphens: none; }
  html { font: 10.5px/1.6 "Helvetica Neue", Helvetica, Arial, sans-serif; color: #1f2328; }
  body { max-width: none; margin: 0; padding: 0; }
  header#title-block-header { display: none; }
  h1 { font-size: 22px; border-bottom: 2px solid #4f46e5; padding-bottom: 6px; }
  h2 { font-size: 15px; border-bottom: 1px solid #d0d7de; padding-bottom: 4px; margin-top: 26px; }
  h3 { font-size: 12.5px; margin-top: 18px; }
  h1, h2, h3 { break-after: avoid; line-height: 1.3; }
  a { color: #4f46e5; text-decoration: none; }
  hr { border: 0; border-top: 1px solid #d0d7de; margin: 18px 0; }
  code, pre { font-family: Menlo, monospace; font-size: 8.6px; }
  code { background: #f6f8fa; border: 1px solid #e3e7eb; border-radius: 3px; padding: 0 3px; overflow-wrap: anywhere; }
  pre { background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 6px; padding: 8px 10px; line-height: 1.5;
        white-space: pre-wrap; break-inside: avoid; }
  pre code { background: none; border: 0; padding: 0; }
  pre.tree { font-size: 7.2px; white-space: pre; }
  pre.tree code { font-size: inherit; }
  blockquote { margin: 12px 0; padding: 4px 12px; border-left: 3px solid #4f46e5; background: #f8f8ff; color: #57606a;
               break-inside: avoid; }
  table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 9.6px; display: table; }
  th, td { border: 1px solid #d0d7de; padding: 5px 8px; text-align: left; vertical-align: top; }
  th { background: #f6f8fa; } tr { break-inside: avoid; }
  td:first-child, th { hyphens: none; } col { width: auto !important; }
  .mermaid { text-align: center; border: 1px solid #d0d7de; border-radius: 6px; padding: 8px; margin: 12px 0;
             break-inside: avoid; }
  .mermaid svg { max-width: 100% !important; max-height: 215mm; height: auto; }
</style>
HTML

cat > "$TMP/tail.html" <<'HTML'
<p id="pending">diagrams-not-rendered</p>
<script type="module">
  import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
  for (const pre of document.querySelectorAll('pre')) if (pre.textContent.includes('├──')) pre.classList.add('tree');
  mermaid.initialize({ startOnLoad: false, theme: 'neutral', 
    flowchart: { htmlLabels: true, rankSpacing: 32, wrappingWidth: 300,
                 subGraphTitleMargin: { top: 4, bottom: 14 } } });
  // Explicit ids: under Chrome's virtual time, Mermaid's time-based ids collide and the diagrams overlap.
  let n = 0;
  for (const pre of document.querySelectorAll('pre.mermaid')) {
    const div = document.createElement('div');
    div.className = 'mermaid';
    div.innerHTML = (await mermaid.render(`diagram-${n++}`, pre.textContent)).svg;
    pre.replaceWith(div);
  }
  document.getElementById('pending').remove();
</script>
HTML

build() {  # source, output, language, title
  pandoc "$1" -f gfm+yaml_metadata_block -t html5 -s --syntax-highlighting=none -V lang="$3" \
    --metadata title="$4" -H "$TMP/head.html" -A "$TMP/tail.html" -o "$TMP/$3.html"
  "$CHROME" --headless=new --disable-gpu --user-data-dir="$TMP/chrome-$3" --virtual-time-budget=60000 \
    --no-pdf-header-footer --print-to-pdf="$TMP/$3.pdf" "file://$TMP/$3.html" 2> "$TMP/$3.log" \
    || { cat "$TMP/$3.log" >&2; exit 1; }
  [ -s "$TMP/$3.pdf" ] || { echo "$2: Chrome produced no PDF" >&2; cat "$TMP/$3.log" >&2; exit 1; }
  # The page removes this marker once every diagram is drawn.
  pdftotext "$TMP/$3.pdf" "$TMP/$3.txt"
  if grep -q 'diagrams-not-rendered' "$TMP/$3.txt"; then
    echo "$2: a Mermaid diagram was not rendered (no network, or a syntax error in it). No PDF was replaced." >&2
    exit 1
  fi
}

build docs/guia.es.md docs/guia.es.pdf es "Guía del Second Brain"
build docs/guide.en.md docs/guide.en.pdf en "Second Brain Guide"
mv "$TMP/es.pdf" docs/guia.es.pdf
mv "$TMP/en.pdf" docs/guide.en.pdf
