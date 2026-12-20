#!/usr/bin/env bash
# Capture a run's FULL stdout+stderr to a durable evidence log - the tier-3
# MECHANISM behind the "preserve the full run log, never truncate through
# tail/head" rule in CLAUDE.md. The raw log carries the receipts a claim later
# rests on (here: the READ lines and per-row tables; in an API project: the
# provider request_id / batch_id, verbatim usage, per-item traces).
#
# Usage: scripts/run-evidence.sh <name> --eta "<estimate (source)>" --cost "<estimate (source)>" -- <command...>
#   e.g. scripts/run-evidence.sh stakes-triage-01-opus55 \
#          --eta "2-10m (smoke: 2 req batch in 91s)" --cost "~\$0.19 (smoke: \$0.0047/req)" -- python3 ...
#
# --eta and --cost are a tier-2 gate: the run does not start without an estimate
# that names a number, and both land in the log header. The exit line records the
# ACTUAL elapsed time beside the predicted ETA, so every log checks the estimate.
# A local run still states its cost: --cost "0 (local)".
#
# Writes the whole combined stream to evidence/raw-logs/<name>.log (or
# $RUN_EVIDENCE_LOGDIR/<name>.log) via tee
# (NOT `tee | tail`), so nothing is discarded, and preserves the command's exit
# code so a mid-run failure still surfaces.
set -uo pipefail

usage='usage: scripts/run-evidence.sh <name> --eta "<estimate (source)>" --cost "<estimate (source)>" -- <command...>'
[ "$#" -ge 1 ] || { echo "$usage" >&2; exit 2; }
name="$1"; shift
eta=""; cost=""
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do
  case "$1" in
    --eta) eta="${2:-}"; shift 2 ;;
    --cost) cost="${2:-}"; shift 2 ;;
    *) echo "unknown option: $1" >&2; echo "$usage" >&2; exit 2 ;;
  esac
done
[ "$#" -ge 2 ] && [ "$1" = "--" ] || { echo "$usage" >&2; exit 2; }
shift
for pair in "eta:$eta" "cost:$cost"; do
  label="${pair%%:*}"; val="${pair#*:}"
  if ! printf '%s' "$val" | grep -q '[0-9]'; then
    echo "run-evidence: refusing to start - --$label must state an estimate with a number, got '${val}'" >&2
    echo "$usage" >&2
    exit 2
  fi
done

# Sanitize the name to a safe basename (finding-id / topic, per the naming rule).
safe_name=$(printf '%s' "$name" | tr -c 'A-Za-z0-9._-' '_')

repo_root=$(cd "$(dirname "$0")/.." && pwd)
# RUN_EVIDENCE_LOGDIR overrides the target dir - for a run in a sibling repo whose
# log must stay inside that repo (e.g. a private, gitignored evidence path).
logdir="${RUN_EVIDENCE_LOGDIR:-$repo_root/evidence/raw-logs}"
mkdir -p "$logdir"
logfile="$logdir/${safe_name}.log"
if [ -e "$logfile" ]; then
  echo "run-evidence: refusing to start - $logfile exists; a log is evidence and is never overwritten (pick a new name)" >&2
  exit 2
fi

# Clean at the source (2026-12-20): the lines this script writes show the repo, home and temp folders short, so a
# log needs no scrubbing for them. What the command prints is never changed: the privacy line below counts it.
tidy() {
  sed -E -e "s#${repo_root}/##g" -e "s#${HOME}#~#g" -e 's#(/private)?/var/folders/[^/ ]+/[^/ ]+/T#<tmp>#g' \
    -e 's#/private/tmp/claude-[0-9]+/[^ ]*#<tmp>#g'
}

start=$(date +%s)
printf '[run-evidence] %s | %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tidy | tee "$logfile"
printf '[run-evidence] predicted eta=%s | cost=%s\n' "$eta" "$cost" | tee -a "$logfile"
# RUN_EVIDENCE_LOG tells the command its output is logged and its page opened here (probe.py then opens nothing)
RUN_EVIDENCE_LOG="$logfile" "$@" 2>&1 | tee -a "$logfile"
status=${PIPESTATUS[0]}
# The log path as the repo sees it, so the folders above the repo (a home folder's name) never land in a log
shown="${logfile#"$repo_root"/}"
shown="${shown/#"$HOME"/~}"
printf '[run-evidence] exit=%s elapsed=%ss (predicted eta=%s) log=%s\n' \
  "$status" "$(( $(date +%s) - start ))" "$eta" "$shown" | tidy | tee -a "$logfile"

# The check after each run (2026-12-20): count the log lines that hold a home or temp path, the user name, a session
# or API id or a key. Counted, never removed; a log with any goes to the private lab, and the script gets fixed.
private="/Users/[^/ ]+|/home/[^/ ]+|/var/folders/|/private/tmp/claude-|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
private="$private|(^|[^A-Za-z0-9])(req|msg)_[0-9A-Za-z]{10,}|sk-ant-|(^|[^A-Za-z0-9])${USER:-nouser}([^A-Za-z0-9]|$)"
n=$(grep -Eic "$private" "$logfile")
first=$(grep -Ein "$private" "$logfile" | head -1 | cut -d: -f1)
word="lines"; [ "$n" = "1" ] && word="line"
if [ "$n" -gt 0 ]; then
  printf '[run-evidence] privacy: %s %s with a private string (first :%s)\n' "$n" "$word" "$first" | tee -a "$logfile"
  echo "run-evidence: this log holds private strings - do not commit it; fix the script's output and rerun" >&2
else
  printf '[run-evidence] privacy: 0 lines with a private string\n' | tee -a "$logfile"
fi

# Every run ends on screen: the log itself is opened. No page per run (2026-11-29: 47 pages, read as reports, were
# receipts); RUN_EVIDENCE_PAGE=1 still builds one with run_report.py. Nothing below touches the log or the exit status.
# RUN_EVIDENCE_NO_OPEN=1 skips the open (a canned test, a batch that opens its own summary).
report=""
if [ -n "${RUN_EVIDENCE_PAGE:-}" ] && [ -f "$repo_root/run_report.py" ]; then
  if python3 "$repo_root/run_report.py" "$logfile" && [ -f "${logfile%.log}-report.html" ]; then
    report="${logfile%.log}-report.html"
  else
    echo "run-evidence: page failed, opening the log instead" >&2
  fi
fi
if [ -z "${RUN_EVIDENCE_NO_OPEN:-}" ]; then
  if command -v open >/dev/null 2>&1 && open "${report:-$logfile}"; then
    echo "run-evidence: opened ${report:-$logfile}"
  else
    echo "run-evidence: could not open ${report:-$logfile} - open it by hand" >&2
  fi
fi
exit "$status"
