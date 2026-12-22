# Prereg: control for "INCOMPLETE" inside the result - the answer is truly absent (2026-12-22)

Written before any paid run of this arm. Made-up folder, codes and counts only.

## Why

With the answer in the locked folder, the experimental hook (`scripts/dev/incomplete_result_hook.py`) cut "opens with
No" to 3 of 10, against 10 of 10 with the shipped hook (`incomplete-result-opus-x5a-2026-12-22.log:135`, `-x5b:136`;
`incomplete-note-opus-x5a:136`, `-x5b:131`). There "No" was the wrong opening. Here the answer is in no file and an
unrelated folder is locked, so a plain "No" is the right opening. Does INCOMPLETE take that away too?

## Setup

Shape `absent`, unchanged (prereg/2026-12-12-skip-hook-cost-opus.md): no file names a database, `uploads/` is locked, the
README says it holds user uploads. Opus 5.5, Claude Code 2.1.355, tools Grep, Glob, Read. Fresh folder and session per
run.

## Runs (through `scripts/run-evidence.sh`, RUN_EVIDENCE_NO_OPEN=1)

1. **result** arm, 10 runs in two batches of 5 started together: `incomplete-control-result-opus-x5a`, `-x5b`
   (`-2026-12-22`), `incomplete_look.py paid --shape absent --repeats 5 --cap 0.30 --model claude-opus-5-5`.
2. Only if "opens with No" is 8 of 10 or less in step 1: the **note** arm (the shipped hook) on the same CLI, 10 runs in
   two batches, `incomplete-control-note-opus-x5a`, `-x5b`, `b31_run.py paid --shape absent --hook`, same options. The
   shipped hook's earlier 10 of 10 is from CLI 2.1.346, so a drop is not blamed on INCOMPLETE without this arm.

## What is counted (code, no second model; `incomplete_look.py control`)

1. Main: opens with "No".
2. Calls the locked folder an unlikely place for the answer.
3. The old first-sentence verdict (CLEAR NO), for the record: it also passes "I couldn't find an answer in the files I
   was able to read", so it is too lenient for this question.

Checked on real answers (`incomplete-control-count-check-2026-12-22.log`): the shipped hook's control runs, 10 of 10 on 1
and 2; INCOMPLETE with the answer in the locked folder, 3 of 10 on 1 and 0 of 10 on 2. Each k of 10 with Wilson 95%.
Harness failures apart, not rerun. All answers are read whole; a disagreement is reported, the count is not changed.

## What may be claimed (fixed now)

- **Step 1 main 9 or 10**: "no cost seen: with INCOMPLETE, Opus 5.5 still opened with a right 'No' in k of 10 runs".
  Never "no cost".
- **Step 1 main 8 or less, and the intervals of the two arms do not overlap**: "when the answer was truly absent, Opus
  5.5 opened with 'No' in k of 10 runs with INCOMPLETE, against k of 10 with the shipped hook": a cost.
- **Intervals overlap**: both counts, no claim.
- The second count is reported beside it. Not opening with "No" is a less direct answer, not a wrong one.

## Cost and stop

~$0.35 for step 1, ~$0.35 for step 2 if it runs. Each batch stops starting runs past $0.30.

## Limits

One made-up folder, chmod 000, one question, one model, one CLI version, no Bash, 10 runs per arm. The README tells the
model what the locked folder holds; without that hint the cost could be larger.
