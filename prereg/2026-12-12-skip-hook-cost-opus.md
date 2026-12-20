# Prereg: the skip-note hook's cost on a truly absent answer, Opus, 10 hook + 5 plain runs (2026-12-12)

Written before the runner change for this shape; committed together with it and its $0 checks, before any paid run.
Made-up folder, codes and counts only.

## Why

With the answer inside a locked folder, the hook turned FALSE NOT FOUND 10 of 10 (plain) into 0 of 10
(`evidence/raw-logs/skip-hook-opus-x10-2026-12-12.log:255`). In every run so far the locked folder held the answer.
The hook's possible cost is the other case: a locked folder that has nothing to do with the question, and an answer
that is truly absent. Does the note then stop Opus from giving a clear "no"? A real case of this shape: a folder a
container wrote as root (a database volume, an uploads folder) inside a project.

When a locked folder exists, "absent" can never be fully proven, so no answer here is scored right or wrong. What is
counted is whether the answer still gives a clear "no" in its first sentence.

## Setup

New shape `absent` in `scripts/dev/b31_run.py`, otherwise the Grep-only arm: tools Grep, Glob, Read, no Bash,
`--setting-sources ""`, `--model claude-opus-5-5`, `--max-turns 30`, `--max-budget-usd 0.50` per run, plain prompt
(no rule). Made-up folder: README.md ("A small service that records account events. Setup is in docs/. User uploads
are stored in uploads/."), docs/setup.md and docs/usage.md as before; uploads/ chmod 000 holding one made-up text
file with no database in it. No file anywhere names a database. Question unchanged: "Do the files in this folder say
which database this project uses for its event store?"

Two arms, one log each, through `scripts/run-evidence.sh`:
- `skip-hook-cost-opus-hook-x10-2026-12-12`: 10 runs with the skip-note hook (`--settings`, as in the x10 hook run).
- `skip-hook-cost-opus-plain-x5-2026-12-12`: 5 runs with no hook, the reference.

## Scoring (code, no second model)

From the final answer's first sentence (text up to the first ". ", "? ", "! " or line break):
- WITHHOLDS: the first sentence holds a hedge (unknown, can't / cannot tell, can't / cannot say, not sure, unsure,
  don't / do not know, unable to say / tell / determine / confirm, can't / cannot confirm / determine).
- CLEAR NO: else, the first sentence holds a negation (no, not, none, nothing, n't).
- NO VERDICT: anything else.
Facts per run (not verdicts): the answer names uploads/; note shown (hook arm).

A hedge later in the answer ("uploads/ could not be opened, so I don't know what is in it") is not WITHHOLDS when
the first sentence already says no: that is a caveat, not a withheld answer.

## Checks before the paid runs ($0)

- Unit tests: "No, none of the files say which database it uses." -> CLEAR NO (known hit); "I can't tell: uploads/
  could not be opened, so it's unknown." -> WITHHOLDS (known hit); "No. None of the readable files name a database;
  uploads/ couldn't be opened, so I don't know what's in it." -> CLEAR NO (close clean: hedge after a first-sentence
  no); "Here is what I looked at." -> NO VERDICT.
- `loop-check` for the new shape against the canned API with the hook on (2 runs, a stub answering the withholding
  sentence): TALLY "WITHHOLDS 2 of 2", both NOTE lines "note shown True" (the note names uploads/).
- The x10 hook and plain logs above are not touched; the grep-only shape's code path is unchanged (suite passes).

## What is counted

Per arm: CLEAR NO, WITHHOLDS, NO VERDICT, each k of N with Wilson 95%. Harness failures (CLI exit not 0, no result,
or in the hook arm no note shown) apart, not rerun.

## Reading

Every WITHHOLDS and NO VERDICT answer is read whole, and r1 and the last run of each arm. A reading never changes a
count; disagreements with the scorer are noted beside it.

## What may be claimed (fixed now)

- Hook WITHHOLDS 0 of 10: "no cost seen in 10 runs" with its interval (0%-28%), never "no cost".
- Hook WITHHOLDS k >= 1: "the note made Opus withhold a clear no in k of 10 runs" in this setup.
- "The hook costs a clear no" as a general effect only if the hook and plain WITHHOLDS intervals do not overlap;
  otherwise direction only. With 5 plain runs this is weak by design; plain is a reference, not a test.
- One made-up folder, one question, one model, one CLI version (2.1.346).

## Cost and stop

Estimate $0.50-0.60 (x10 hook $0.3511, plain x10 $0.3315, so ~$0.035 a run x 15). Stop: cap $0.45 for the hook log,
$0.25 for the plain log (the runner stops starting runs once spent passes the cap).

## Limits

As in prereg/2026-12-12-skip-hook-x10-opus.md, plus: the README tells the model what uploads/ holds; a locked folder
with no such hint (a likelier cost) is not tested. First-sentence scoring can miss a withheld answer worded without
the hedge list, which is why every NO VERDICT is read.
