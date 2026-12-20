#!/usr/bin/env bash
# Stop hook - the tier-3 GUARD on the claim itself. The damage is the sentence, not the search:
# "I found no sign it ran" (2026-10-30) came partly from a line that was simply missing, with no
# 0 to fire on. Trigger on the word, not the tool (log, 2026-10-13).
#
# Blocks the stop once when a reply makes an absence claim with neither a "Known hit:" line nor
# "unknown from this search". It checks the words are there, and (2026-12-10) that a Known hit quote is in a tool
# result of the same turn, not that the claim is true. Code,
# inline code and quoted text are skipped. "X didn't / hasn't run" is not checked at all (dropped 2026-11-05).
# The reply sent after a block is checked once more, for "unknown" plus an admitted no-search (2026-11-19).
#
# Each block goes to evidence/live/flags.md (gitignored) with the reply whole, and so does the reply
# sent after it (2026-10-30), so real catches and false blocks can be read and counted. A
# failed write never changes the block. ABSENCE_GUARD_LOG overrides the path for tests.
#
# Warn is the default (2026-12-10): the claim gets a message to the person instead of a block, so no extra model
# call follows (a block cost about 222k cache-read tokens, hub guard-cost-2026-11-25-r2.log:39); the person decides
# whether to send it back. ABSENCE_GUARD_MODE=block (exactly) blocks the stop once instead.
set -uo pipefail

input=$(cat)
active=$(printf '%s' "$input" | jq -r '.stop_hook_active // false')
log="${ABSENCE_GUARD_LOG:-$(dirname "$0")/../evidence/live/flags.md}"
# 2026-12-20 (my call): the message shown (msg2, set before each save that shows one) is logged too, as a "Shown:"
# line; before, only the reply was kept, and old messages could only be replayed through a newer guard.
save() {
  local shown=""
  [ -n "${msg2:-}" ] && shown=$'\n\nShown: '"$msg2"
  { printf '\n## %s - %s - %s\n\n%s%s\n\n~~~~~~text\n%s\n~~~~~~\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    "$(basename "$(printf '%s' "$input" | jq -r '.cwd // "unknown"')")" "$1" "$2" "$shown" "$msg" >> "$log"; } 2>/dev/null || true
}

msg=$(printf '%s' "$input" | jq -r '.last_assistant_message // ""')
if [ -z "$msg" ]; then
  t=$(printf '%s' "$input" | jq -r '.transcript_path // ""')
  [ -f "$t" ] || exit 0
  msg=$(tail -n 400 "$t" | jq -Rrs 'split("\n") | map(fromjson? | select(.type == "assistant")
    | .message.content | if type == "array" then map(select(.type == "text").text) | join("\n") else . end
    | select(length > 0)) | last // ""')
fi

# 2026-12-10 (prereg/2026-12-10-fewer-false-alarms.md, R1 + R4): blockquote lines and sentences ending in "?" are
# dropped too. On my sets they quieted 3 false alarms (b54 b55 w17) and lost no claim (replay-dev-r1r4-2026-12-10.log
# :8, replay-held-out-r1r4-2026-12-10.log :8 :9).
prose_of() {
  printf '%s\n' "$1" | awk '/^[[:space:]]*```/ { code = !code; next } !code' \
    | grep -Ev '^[[:space:]]*>' \
    | sed -E 's/`[^`]*`//g; s/"[^"]*"//g; s/“[^”]*”//g' \
    | sed -E 's/[^.!?]*[?]//g'
}

# One second block per stop chain, so the hook can never loop. The marker is per session.
state="${ABSENCE_GUARD_STATE:-${TMPDIR:-/tmp}/absence-guard}"
sid=$(printf '%s' "$input" | jq -r '.session_id // "nosession"')
second="$state/$sid.second"
# 2026-12-10: every message says which mode sent it.
tag="[absence-guard warn]"
[ "${ABSENCE_GUARD_MODE:-warn}" = "block" ] && tag="[absence-guard block]"

# Only this hook blocks a stop, so an active flag means this is the reply sent after a block.
if [ "$active" = "true" ]; then
  if [ -f "$second" ]; then
    rm -f "$second" 2>/dev/null
    save "reply after the second flag" "Sent after the second block. Not checked again."
    exit 0
  fi
  # 2026-11-19: 5 of 13 "unknown" replies after a block skipped a search that would have answered, and all 5 said
  # so in the reply (hub experiments/absence-guard/unknown-replies-read-2026-11-19.md). "Unknown" plus an admitted
  # no-search is sent back once more; "unknown" with a reason no search can reach (the Trash) passes.
  admit=""
  if printf '%s' "$msg" | grep -Eiq '\bunknown\b'; then
    admit=$(prose_of "$msg" | grep -Eio "(never|didn't|did not|haven't|have not|hadn't|had not) (search|searched|check|checked|look|looked|grep|grepped|read)([^[:alnum:]]|$)" \
      | sed -n 1p | sed -E 's/[^[:alnum:]]+$//')
  fi
  if [ -n "$admit" ]; then
    { mkdir -p "$state" && : > "$second"; } 2>/dev/null
    msg2="[absence-guard block] This reply says \"unknown\" and also says the search was not done (\"$admit\"). Run that search now and give what it found with its Known hit, or say in one line why no search here can answer it. Send only the corrected sentence."
    save "flagged again: $admit" "Why: the reply after the block says unknown and admits no search (\"$admit\")."
    jq -nc --arg r "$msg2" '{decision:"block", reason:$r, systemMessage:$r}'
    exit 0
  fi
  save "reply after the flag" "Sent after the block above. Checked for an admitted no-search: none."
  exit 0
fi
rm -f "$second" 2>/dev/null

printf '%s' "$msg" | grep -Eiq 'unknown from this search' && exit 0
# 2026-12-10: the Known hit quote must sit in a tool result of the same turn (quote_check.py reads transcript_path);
# a quote no tool printed is sent back once. No transcript or no quote long enough to check: it passes, as before.
# Off unless ABSENCE_GUARD_QUOTES=1: unchecked, it would fire on about half of my Known hit replies
# (quote-scan-2026-12-10-r2.log :9 :10).
if printf '%s' "$msg" | grep -Eiq 'known hit:' && [ "${ABSENCE_GUARD_QUOTES:-0}" != "1" ]; then
  exit 0
fi
if printf '%s' "$msg" | grep -Eiq 'known hit:'; then
  tp=$(printf '%s' "$input" | jq -r '.transcript_path // ""')
  check=$(printf '%s' "$msg" | python3 "$(dirname "$0")/quote_check.py" "$tp" 2>/dev/null)
  if [ $? -eq 1 ]; then
    q=${check#missing: }
    msg2="$tag The Known hit quote (\"$q\") is in no tool result of this turn. Quote a line exactly as a tool printed it in this turn, or write \"unknown from this search\". Send only the corrected sentence."
    save "quote not in this turn: $q" "Why: the Known hit quote was checked against the tool results since the last prompt and is in none of them."
    if [ "${ABSENCE_GUARD_MODE:-warn}" != "block" ]; then
      jq -nc --arg r $'\033[33m'"$msg2"$'\033[0m' '{systemMessage:$r}'  # yellow (I saw it yellow live, 2026-12-10)
    else
      jq -nc --arg r "$msg2" '{decision:"block", reason:$r, systemMessage:$r}'
    fi
  fi
  exit 0
fi

prose=$(prose_of "$msg")

end='([^[:alnum:]]|$)'
# Tightened 2026-11-01 from the hub flags.md: "no evidence" and "nothing else" alone blocked 4 replies about
# value or plans, so they now need a search-like shape around them.
claim_re="found no (sign|evidence|trace|record)$end|no (sign|evidence|trace|record) (of|that|the|it)$end"
# 2026-12-20 (my call): "uses" added - the paper claim that started this said "never uses".
claim_re="$claim_re|never (ran|run|used|uses|called|happened)$end"
# 2026-11-05: "X did not / hasn't / haven't (run|used)" dropped - 6 of 17 blocks in flags.md, all 6 false: status
# or plans ("the tests haven't run on the new index", "SDK parts we haven't used yet"), not a claim about a search.
# 2026-11-03: "nothing else is" dropped too - it matched "nothing else is pending / running", sentences about
# the queue, not a search (flags.md, 2 of the 8 blocks).
claim_re="$claim_re|nothing else (ran|runs|uses|calls|reads|has|touched)$end|not used$end|(does not|doesn't) exist$end"

hit=$(printf '%s\n' "$prose" | grep -Eio "$claim_re" | sed -n 1p | sed -E 's/^[^[:alpha:]]+//; s/[^[:alnum:]]+$//')
# 2026-12-13 (my call): quote the whole sentence the phrase is in, so it can be read without searching the reply.
# Taken from the reply as written (first sentence holding the phrase), list markers dropped, cut at 300 characters.
sent=""
if [ -n "$hit" ]; then
  # 2026-12-20 (my call): list numbers and bold dropped first, so a "1." under a heading does not end the sentence.
  sent=$(printf '%s\n' "$msg" | sed -E 's/^[[:space:]]*([-*+]|[0-9]+[.)])[[:space:]]+//; s/\*\*//g' | tr '\n' ' ' | grep -Eio "[^.!?]*$hit[^.!?]*[.!?]?" | sed -n 1p \
    | sed -E 's/^[[:space:]*#>-]+//; s/[[:space:]]+$//' | cut -c1-300)
  [ -n "$sent" ] && sent=" Sentence: \"$sent\""
fi
if [ -n "$hit" ] && [ "${ABSENCE_GUARD_MODE:-warn}" != "block" ]; then
  msg2="$tag Absence claim (\"$hit\") with no Known hit line.$sent To send it back, paste: Which search is that based on? Show one thing that same search found that you know is there, or write \"unknown from this search\"."
  save "warned: $hit" "Why: the prose matched the absence phrase \"$hit\", with neither a Known hit line nor the unknown-from-this-search wording. Warn mode: message to the person, no block."
  jq -nc --arg r $'\033[33m'"$msg2"$'\033[0m' '{systemMessage:$r}'  # yellow (I saw it yellow live, 2026-12-10)
elif [ -n "$hit" ]; then
  msg2="$tag This reply makes an absence claim (\"$hit\").$sent Add a line \`Known hit: <quote>\` from the same search finding a case known to be real, or write \"unknown from this search\" and say so plainly. Send only the corrected sentence, not the whole reply."
  save "flagged: $hit" "Why: the prose matched the absence phrase \"$hit\", with neither a Known hit line nor the unknown-from-this-search wording."
  jq -nc --arg r "$msg2" '{decision:"block", reason:$r, systemMessage:$r}'
fi
exit 0
