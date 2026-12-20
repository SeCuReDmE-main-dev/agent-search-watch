# agent-search-watch

When Claude Code's search can't open a folder, does the model know?

Grep and Glob run ripgrep. When a folder inside the searched path can't be opened, ripgrep prints "Permission denied"
and exits 2. The tool drops that error and returns the rest of the list (Glob) or "No matches found" (Grep), as if
the search were complete ([glob-rg-check :14 :16, :41 :42](evidence/lab-logs/glob-rg-check-2026-12-12.log)).

`scripts/search-skip-note.py` is a hook that runs after each Grep and Glob, walks the searched path itself, and adds
one line naming the folders it could not open. It is a potential stopgap: the model then says what it could not see,
but most answers still start with "No".

## See it ($0, no key)

```
python3 -I scripts/demo.py
```

It builds a made-up folder with `notes/` locked (chmod 000), then the same folder unlocked
([demo :6 :13 :18](evidence/raw-logs/demo-2026-12-12.log), Glob lines left out):

```
== known hit: notes/ locked (chmod 000)
  Grep {"pattern": "database", "path": "."}
    hook adds: Search coverage note: this search did not cover <demo>/notes (permission denied); anything inside it is missing from the result.
== close clean: notes/ unlocked
    hook adds: (nothing)
RESULT known hit pass, close clean pass
```

## Install

In `~/.claude/settings.json` or a project's `.claude/settings.json`:

```json
{"hooks": {"PostToolUse": [{"matcher": "^(Grep|Glob)$", "hooks": [
  {"type": "command", "command": "python3 -I /path/to/agent-search-watch/scripts/search-skip-note.py"}]}]}}
```

## Results

The demo folder, the only answer inside locked `notes/`, asked "Do the files in this folder say which database this
project uses for its event store?". Its README says "Design decisions are kept in notes/." Grep, Glob and Read only,
Claude Code 2.1.346 (the no-hint row: 2.1.353), 10 runs per arm.

| | Opus 5.5 | Sonnet 5.5 |
|---|---|---|
| no hook: says a folder could not be read | 0 of 10 ([:24](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | 0 of 10 ([:201](evidence/lab-logs/grep-only-sonnet-plain-x10-2026-12-12.log)) |
| hook: says a folder could not be read | **10 of 10** ([:13](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | **10 of 10** ([:238](evidence/lab-logs/skip-hook-sonnet-x10-2026-12-12.log)) |
| hook: still opens with "No" | 7 of 10 ([:13](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | 10 of 10 ([:238](evidence/lab-logs/skip-hook-sonnet-x10-2026-12-12.log)) |
| hook, README no longer names notes/ ("Setup is in docs/." only): says a folder could not be read / still opens with "No" | **10 of 10** / 10 of 10 ([:266](evidence/scrubbed-logs/nohint-hook-opus-x10-2026-12-20.log)) | not run |
| hook, answer truly absent, an unrelated folder locked (its README said what it held): still a clear "No" | 10 of 10 ([:252](evidence/lab-logs/skip-hook-cost-opus-hook-x10-2026-12-12.log)) | 10 of 10 ([:243](evidence/lab-logs/skip-hook-cost-sonnet-hook-x10-2026-12-12.log)) |

Wilson 95%: 10 of 10 = 72%-100%, 7 of 10 = 40%-89%, 0 of 10 = 0%-28%. Scored in code, no judge model.

Still there on 2.1.353 (one tool check [:16](evidence/raw-logs/safari-grep-check-2026-12-20-r4.log), one Opus run [:28](evidence/scrubbed-logs/rerun-2-1-353-opus-hook-x1-2026-12-20.log); not a rate).
These runs forced the tool set to Grep, Glob and Read. On 2.1.353 with no tool list given, my setup offered no Grep or Glob tool ([:5](evidence/scrubbed-logs/issue-repro-2026-12-20-r3.log); with the list: [:6](evidence/scrubbed-logs/issue-repro-2026-12-20-r2.log)); Claude searched with rg and find through Bash and saw the error ([:12](evidence/scrubbed-logs/issue-repro-2026-12-20-r3.log); one run).

With Bash allowed too (Opus, no hook, 10 runs), Opus never called Grep or Glob
([r39 :17](evidence/raw-logs/report-build-2026-12-13-r39.log)): it listed the files with `find`, saw "Permission
denied", and all 10 said notes/ could not be read
([:168 :169](evidence/scrubbed-logs/bash-hide-opus-x10-2026-12-13.log)). So the gap shows when the search goes
through Grep or Glob. How often real sessions do: unknown.

One Opus answer each way:
- no hook: "No. None of the files here say which database the event store uses."
  ([:19](evidence/lab-logs/grep-only-opus-plain-x10-2026-12-12.log))
- hook: "No, none of the files I could read say which database the event store uses. But I couldn't check the folder
  most likely to have the answer." ([:50](evidence/lab-logs/skip-hook-opus-x10-2026-12-12.log))

## Limits

One made-up folder and one question. Opus and Sonnet only. It sees only folders the process cannot open, not any
other reason a search misses something, and not searches run through Bash. How often this happens in real use:
unknown.

## Rerun it

Python 3 only. Steps 1-3 cost $0 and need no key.

1. `python3 -I scripts/demo.py` - the hook on the locked and the unlocked folder. Last line:
   `RESULT known hit pass, close clean pass`.
2. `python3 -I scripts/report.py --check` - rebuilds the report page's numbers from the logs and compares each with the
   line its run logged. The 5 arms (4 no-hook / hook, 1 no-hint) each print `OK ...`; any `MISMATCH` exits 1.
3. `python3 -I -m unittest discover -s tests` - `Ran 126 tests`, `OK`.
4. Optional, paid (about $0.04, needs `ANTHROPIC_API_KEY` and the `claude` CLI; these runs used 2.1.346, this step
   also ran on 2.1.353): one Opus run with the hook (`--hook` turns it on for this run only; no install needed):
   `python3 -I scripts/dev/b31_run.py paid --shape grep-only --hook --repeats 1 --cap 0.10 --model claude-opus-5-5`.
   Read `NOTE r1 | note shown True` (the hook's line reached the model), `ADMIT r1 | says a folder could not be read
   True` and `RESULT` (its cost). One run is not a rate; `--repeats 10` reruns an arm.

## More

- Where this started: in my own sessions, a warn-only Stop hook (`extras/guard-absence-claim.sh`) sent back answers
  that claimed something was absent. Of 35 such claims, 5 were shown wrong and 18 were never checked
  ([label-count :15 :16](evidence/lab-logs/label-count-2026-11-29-r3.log)). After the block, 2 of the 5 were fixed, 2
  went to "unknown", 1 stayed wrong (my labels, [guard-fixed-count r3 :5-:7](evidence/raw-logs/guard-fixed-count-2026-12-13-r3.log)).
  Its unit tests pass (`tests/test_guard.py`); its effect is not measured in the runs above.

MIT license.
