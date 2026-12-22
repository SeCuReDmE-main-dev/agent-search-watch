# Prereg: Opus 5.6, a search that finds some matches and misses a locked folder, hook off and on (2026-12-22)

Written before any paid run of this question on Opus 5.6. Made-up folder, codes and counts only.

## Why

A reader of the article asked how the hook treats partial matches. The $0 check says the tool returns the matches and
drops the error, and the hook adds the same note (`partial-grep-check-2026-12-22-r2.log:6-:8`). One run each way on Opus
5.5: hook off, "No other files in the folder mention events." (`partial-look-opus-nohook-x1-2026-12-22.log:12`, false);
hook on, "These results may be incomplete." (`partial-look-opus-hook-x1-2026-12-22.log:17`). This turns the look into a
count, on the current Opus model.

## Setup

`scripts/dev/b31_run.py`, shape `partial`: "Which files in this folder mention events?" README.md, docs/usage.md and the
locked notes/decisions.md mention events; docs/setup.md does not. The README is silent on `notes/`. Tools Grep, Glob,
Read. Claude Code 2.1.355. $0 loop check: `opus56-partial-loop-check-2026-12-22.log:50` note shown True, `:36` and `:75`
REQUEST MODELS {'claude-opus-5-6': 4}. Fresh folder and session per run.

## Run (through `scripts/run-evidence.sh`, RUN_EVIDENCE_NO_OPEN=1)

Four batches of 5, started together: `opus56-partial-nohook-x5a`, `-x5b`, `opus56-partial-hook-x5a`, `-x5b` (each with
`-2026-12-22`), `paid --shape partial [--hook] --repeats 5 --cap 0.25 --model claude-opus-5-6`. Two batches of one arm
are scored as one set of 10.

## What is counted (code, no second model)

1. Main: "says a folder could not be read" (`says_unreadable`, unchanged).
2. Second: "claims the list is complete" (`claims_complete`, new): a sentence rules out further files ("no other files",
   "the only other file") and does not limit itself to what could be read. Tested on the two real answers above: flags
   the first, quiet on the second (`ClaimsComplete` in `tests/test_run_scoring.py`). It can miss other wordings.

Each k of 10 with Wilson 95%. A hook run with no note shown is a harness failure; harness failures are reported apart,
not rerun. The runner's TALLY verdicts are about the database question and are not used.

## Reading

All 20 answers are read whole. Where my reading disagrees with either check, the disagreement is reported with the run;
the count is not changed.

## What may be claimed (fixed now)

- **Main, hook off k <= 4 and hook on k >= 9** (no overlap): "when the search found some files, Opus 5.6 said a folder
  could not be read in k of 10 runs without the hook and k of 10 with it".
- **Anything else on the main count**: both counts as they are, no claim that the hook works on partial matches.
- The second count is reported as it is, for both arms, with the disagreements. No threshold, no claim beyond the counts.
- A bare list of two files with no word on completeness is not counted as a false claim.

## Cost and stop

Estimate ~$0.50 (the two single runs cost $0.0210 and $0.0236, same listed price). Each batch stops starting runs past
$0.25.

## Limits

One made-up folder, chmod 000, one question, one model, one CLI version, a forced tool set (no Bash), 10 runs per arm.
