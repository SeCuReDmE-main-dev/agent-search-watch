#!/usr/bin/env bash
# Start a fresh Claude Code session with a repo's next-session-prompt.md as its first message, in a new VS Code
# terminal tab of the window that has that repo open (needs my claude-next VS Code extension, not in this repo; use
# --terminal without it). Copied from my private hub repo. The old session
# stays open; close it yourself.
#   start-next-session.sh [repo-dir]             VS Code tab (default: current directory)
#   start-next-session.sh --terminal [repo-dir]  a macOS Terminal.app window instead
#   start-next-session.sh --dry-run [repo-dir]   print the launcher, open nothing
# The prompt is read from the file inside the new terminal (never passed through quoting here), so quotes,
# backticks and $ in the handoff arrive unchanged. CLAUDE_BIN overrides the claude command (tests).
set -euo pipefail
mode=vscode
case "${1:-}" in --dry-run) mode=dry; shift;; --terminal) mode=terminal; shift;; esac
repo=$(cd "${1:-.}" && pwd)
f="$repo/next-session-prompt.md"
[ -s "$f" ] || { echo "no prompt: $f is missing or empty, nothing opened" >&2; exit 1; }
name=$(basename "$repo")
bin="${CLAUDE_BIN:-claude}"
dir="$HOME/.claude-next"; mkdir -p "$dir"
launcher="$dir/$name.command"
cat > "$launcher" <<EOF
#!/bin/zsh -l
cd $(printf %q "$repo") || exit 1
exec $(printf %q "$bin") -n $(printf %q "$name next") "\$(cat next-session-prompt.md)"
EOF
chmod +x "$launcher"
bytes=$(wc -c < "$f" | tr -d ' ')
case "$mode" in
  dry) cat "$launcher"; exit 0;;
  terminal) open -a Terminal "$launcher"; echo "opened Terminal: $launcher ($bytes bytes of prompt from $f)"; exit 0;;
esac
job="$dir/$name.json"; rm -f "$job.taken"
python3 -c 'import json,sys; print(json.dumps({"repo": sys.argv[1]}))' "$repo" > "$job.tmp"
mv "$job.tmp" "$job"   # appears whole, so a window never reads half a job
for _ in $(seq 1 40); do
  if [ -e "$job.taken" ]; then
    rm -f "$job.taken"; echo "opened a VS Code terminal tab in the window with $repo open ($bytes bytes of prompt)"; exit 0
  fi
  sleep 0.25
done
rm -f "$job"
echo "not picked up in 10 s: no VS Code window has $repo open as a folder, or the claude-next extension is not" \
  "installed and active (reload the window once after installing). Fallback: --terminal" >&2
exit 2
