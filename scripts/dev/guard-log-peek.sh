#!/usr/bin/env bash
# PreToolUse(Bash) BLOCKING hook - the tier-3 GUARD for "a run log is read whole" (a grep summary
# of a smoke log was reported before the log was read, 2026-11-19). Denies grep / head / tail / cut / awk / sed when
# the same command segment names a .log file under evidence/raw-logs: a peek shows only the lines it was told to look
# for. Read the log whole (the Read tool), and count with scripts/count.py, which states its scope.
#
# The command must START a segment (split at && || ; | ( and newlines), so text that only mentions a log path, like a
# commit message, passes (2026-11-19: the first version denied such a commit message).
# Symlinks (2026-11-20: a reader grepped run logs through a folder of symlinks and this guard never
# fired): every word of a peek command that is a symlink, or a folder holding symlinks (2 levels down), is resolved
# from the hook's cwd; a target that is evidence/raw-logs or a .log in it is denied too. Real files in a folder are
# not looked at, so `grep -r x .` from the repo root still passes, as before.
# Not caught (limits): a log path reached through a variable or a loop (`for f in ...; grep $f`), python one-liners,
# `cat` / `less`, `xargs grep`, a command right after `do` / `then`, a quoted path with spaces, a hard link or copy.
# Allowed: `ls evidence/raw-logs | grep q07` (lists names, reads no log), scripts/count.py, run-evidence.sh.
#
# Reads the hook JSON on stdin; on a match, emits a deny decision as JSON on stdout and exits 0. Otherwise prints
# nothing (allow).
set -uo pipefail

input=$(cat)
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // ""' 2>/dev/null || printf '')
[ -z "$cmd" ] && exit 0

cwd=$(printf '%s' "$input" | jq -r '.cwd // ""' 2>/dev/null || printf '')
logs_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)/evidence/raw-logs"

deny() {
  local reason="[log-peek guard] This greps / cuts a run log in evidence/raw-logs$1. A run log is read whole (Read tool, in pages if long); counts go through scripts/count.py <regex> <paths>, which states its scope."
  jq -nc --arg r "$reason" '{hookSpecificOutput:{hookEventName:"PreToolUse", permissionDecision:"deny", permissionDecisionReason:$r}}'
  exit 0
}

# a word that is a symlink into evidence/raw-logs/*.log, or a folder holding one
links_to_log() {
  local w=$1 real l
  w=${w#\"}; w=${w%\"}; w=${w#\'}; w=${w%\'}
  if [ -L "$w" ]; then
    real=$(realpath "$w" 2>/dev/null) || return 1
    case "$real" in "$logs_dir"|"$logs_dir"/*) return 0 ;; esac
    [ -d "$real" ] || return 1
  fi
  if [ -d "$w" ]; then
    while IFS= read -r l; do
      real=$(realpath "$l" 2>/dev/null) || continue
      case "$real" in "$logs_dir"|"$logs_dir"/*.log) return 0 ;; esac
    done < <(find "$w" -maxdepth 2 -type l 2>/dev/null)
  fi
  return 1
}

peek_re='^[[:space:]]*(grep|egrep|head|tail|cut|awk|sed)[[:space:]][^|;&]*evidence/raw-logs/[^[:space:]|;&]*\.log'
cmd_re='^[[:space:]]*(grep|egrep|head|tail|cut|awk|sed)[[:space:]]'
parts=$cmd
for sep in '&&' '||' ';' '|' '('; do parts=${parts//"$sep"/$'\n'}; done
[ -n "$cwd" ] && [ -d "$cwd" ] && cd "$cwd"
set -f
while IFS= read -r part; do
  printf '%s' "$part" | grep -Eq "$peek_re" && deny ""
  if printf '%s' "$part" | grep -Eq "$cmd_re"; then
    for w in $part; do
      links_to_log "$w" && deny " (through the symlink $w)"
    done
  fi
done <<< "$parts"
exit 0
