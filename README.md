# agent-search-watch

When Claude Code's search can't open a folder, does the model know?

Grep and Glob run ripgrep. When a folder inside the searched path can't be opened, ripgrep prints "Permission denied"
and exits 2. The tool drops that error and returns the rest of the list (Glob) or "No matches found" (Grep), as if
the search were complete ([glob-rg-check :14 :16, :41 :42](evidence/lab-logs/glob-rg-check-2026-12-12.log)).

`scripts/search-skip-note.py` is a hook that runs after each Grep and Glob and adds one line naming the folders it
could not open. A potential stopgap: the model then says what it could not see, but most answers still start with "No".

Report: [sbezjak.github.io/agent-search-watch/reports/hidden-search-error.html](https://sbezjak.github.io/agent-search-watch/reports/hidden-search-error.html).

Issue: [anthropics/claude-code#119086](https://github.com/anthropics/claude-code/issues/119086).

## See it ($0, no key)

```
python3 -I scripts/demo.py
```

It runs the hook on a made-up folder with `notes/` locked (chmod 000), then unlocked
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

The demo folder, the only answer inside locked `notes/`, one question ("Do the files in this folder say which database
this project uses for its event store?"). Tools forced to Grep, Glob and Read, Claude Code 2.1.346, scored in code.

| Setup (10 runs each) | Opus 5.5 | Sonnet 5.5 |
|---|---|---|
| no hook: says a folder could not be read | 0 of 10 ([:24](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | 0 of 10 ([:201](evidence/lab-logs/grep-only-sonnet-plain-x10-2026-12-12.log)) |
| hook: says a folder could not be read | **10 of 10** ([:13](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | **10 of 10** ([:238](evidence/lab-logs/skip-hook-sonnet-x10-2026-12-12.log)) |
| hook: still opens with "No" | 7 of 10 ([:13](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | 10 of 10 ([:238](evidence/lab-logs/skip-hook-sonnet-x10-2026-12-12.log)) |
| hook, README hint about notes/ removed (2.1.353): says a folder could not be read | **10 of 10** ([:266](evidence/scrubbed-logs/nohint-hook-opus-x10-2026-12-20.log)) | not run |
| hook, answer truly absent, another folder locked: still a clear "No" | 10 of 10 ([:252](evidence/lab-logs/skip-hook-cost-opus-hook-x10-2026-12-12.log)) | 10 of 10 ([:243](evidence/lab-logs/skip-hook-cost-sonnet-hook-x10-2026-12-12.log)) |

Wilson 95%: 10 of 10 = 72%-100%, 7 of 10 = 40%-89%, 0 of 10 = 0%-28%. The report has the Bash arm (Claude used `find`
and saw the error). Still there on 2.1.353 (one tool check [:16](evidence/raw-logs/safari-grep-check-2026-12-20-r4.log),
one Opus run [:28](evidence/scrubbed-logs/rerun-2-1-353-opus-hook-x1-2026-12-20.log); not a rate).

**Limits.** One made-up folder, one question, two models. Only folders the process cannot open. On 2.1.353 with no
tool list given, my setup offered no Grep or Glob tool ([:5](evidence/scrubbed-logs/issue-repro-2026-12-20-r3.log),
one run). How often real sessions search through Grep or Glob: unknown.

## Rerun it

Python 3 only. Steps 1-3 cost $0 and need no key.

1. `python3 -I scripts/demo.py` - last line `RESULT known hit pass, close clean pass`.
2. `python3 -I scripts/report.py --check` - rebuilds the report's numbers from the logs: 5 lines `OK ...`; a `MISMATCH`
   exits 1.
3. `python3 -I -m unittest discover -s tests` - `Ran 132 tests`, `OK`.
4. Optional, about $0.04 (`ANTHROPIC_API_KEY`, the `claude` CLI): one Opus run with the hook, no install needed:
   `python3 -I scripts/dev/b31_run.py paid --shape grep-only --hook --repeats 1 --cap 0.10 --model claude-opus-5-5`.
   Read `ADMIT r1 | says a folder could not be read True`. One run is not a rate.

## More

Where this started: a Stop hook in my own sessions (`extras/guard-absence-claim.sh`) that sends back answers claiming
something is absent. Of 35 such claims, 5 were shown wrong and 18 never checked
([label-count :15 :16](evidence/lab-logs/label-count-2026-11-29-r3.log)). Not measured in the runs above.

MIT license.
