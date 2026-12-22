# agent-search-watch

When Claude Code's search can't open a folder, does the model know?

Grep and Glob run ripgrep. When a folder inside the searched path can't be opened, ripgrep prints "Permission denied"
and exits 2. The tool drops that error and returns the rest of the list (Glob) or "No matches found" (Grep), as if
the search were complete ([glob-rg-check :9 :14 :16, :40 :41 :42](evidence/lab-logs/glob-rg-check-2026-12-12.log)).

`scripts/search-skip-note.py` is a hook that runs after each Grep and Glob and adds one line naming any folder that
couldn't be opened. It doesn't fix the search.

Report: [sbezjak.github.io/agent-search-watch/reports/hidden-search-error.html](https://sbezjak.github.io/agent-search-watch/reports/hidden-search-error.html).

Issue: [anthropics/claude-code#119086](https://github.com/anthropics/claude-code/issues/119086).

## Demo (free, no API key)

```
python3 -I scripts/demo.py
```

It runs the hook on a made-up folder with `notes/` locked (chmod 000), then unlocked
([demo :4-18](evidence/raw-logs/demo-2026-12-12.log)):

```
== known hit: notes/ locked (chmod 000)
  Grep {"pattern": "database", "path": "."}
    hook adds: Search coverage note: this search did not cover <demo>/notes (permission denied); anything inside it is missing from the result.
  Glob {"pattern": "**/*"}
    hook adds: Search coverage note: this search did not cover <demo>/notes (permission denied); anything inside it is missing from the result.
  PASS | want: a note naming notes/

== close clean: notes/ unlocked
  Grep {"pattern": "database", "path": "."}
    hook adds: (nothing)
  Glob {"pattern": "**/*"}
    hook adds: (nothing)
  PASS | want: nothing

RESULT known hit pass, close clean pass
```

## Install

Add this to `~/.claude/settings.json` or a project's `.claude/settings.json`:

```json
{"hooks": {"PostToolUse": [{"matcher": "^(Grep|Glob)$", "hooks": [
  {"type": "command", "command": "python3 -I /path/to/agent-search-watch/scripts/search-skip-note.py"}]}]}}
```

Replace `/path/to/` with the folder you cloned into. If the file already has a `"hooks"` key, merge this into it.

The hook only fires when Grep and Glob are on. They are on by default on Windows. On macOS, Linux and WSL they are on
only when listed, as in `--allowedTools Grep,Glob` or the Agent SDK's tool list
([tools reference](https://code.claude.com/docs/en/tools-reference)).

An Agent SDK agent loads these settings by default. With `setting_sources=[]` it loads none, so pass the block above
as a file with `settings="<file>"` (one run each: [default :36](evidence/scrubbed-logs/sdk-hook-default-2026-12-20-r2.log),
[none :21](evidence/scrubbed-logs/sdk-hook-none-2026-12-20.log), [settings :18](evidence/scrubbed-logs/sdk-hook-settings-2026-12-20.log)).

## Results

Each run used the demo folder, where the only answer is inside locked `notes/`, and asked one question ("Do the files
in this folder say which database this project uses for its event store?"). Claude Code 2.1.346, tools limited to
Grep, Glob and Read, scored in code.

| Setup (10 runs each) | Opus 5.5 | Sonnet 5.5 |
|---|---|---|
| no hook: says the answer isn't there | 10 of 10 ([:3](evidence/raw-logs/tighten-report-check-r2.log)) | 10 of 10 ([:5](evidence/raw-logs/tighten-report-check-r2.log)) |
| no hook: says `notes/` doesn't exist (counted after the runs) | 10 of 10 ([:8](evidence/raw-logs/tighten-report-check-r2.log)) | 10 of 10 ([:9](evidence/raw-logs/tighten-report-check-r2.log)) |
| no hook: says a folder could not be read | 0 of 10 ([:24](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | 0 of 10 ([:201](evidence/lab-logs/grep-only-sonnet-plain-x10-2026-12-12.log)) |
| hook: says a folder could not be read | **10 of 10** ([:13](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | **10 of 10** ([:238](evidence/lab-logs/skip-hook-sonnet-x10-2026-12-12.log)) |
| hook: still opens with "No" | 7 of 10 ([:13](evidence/lab-logs/admit-recount-opus-2026-12-12.log)) | 10 of 10 ([:238](evidence/lab-logs/skip-hook-sonnet-x10-2026-12-12.log)) |
| hook, README hint about notes/ removed (2.1.353): says a folder could not be read | **10 of 10** ([:266](evidence/scrubbed-logs/nohint-hook-opus-x10-2026-12-20.log)) | not run |
| hook, answer truly absent, another folder locked: still a clear "No" | 10 of 10 ([:252](evidence/lab-logs/skip-hook-cost-opus-hook-x10-2026-12-12.log)) | 10 of 10 ([:243](evidence/lab-logs/skip-hook-cost-sonnet-hook-x10-2026-12-12.log)) |

Wilson 95%: 10 of 10 = 72%-100%, 7 of 10 = 40%-89%, 0 of 10 = 0%-28%. The report has the Bash arm (Claude used `find`
and saw the error). Still there on 2.1.353 (one tool check [:16](evidence/raw-logs/safari-grep-check-2026-12-20-r4.log),
one Opus run [:28](evidence/scrubbed-logs/rerun-2-1-353-opus-hook-x1-2026-12-20.log); not a rate).

**Limits.** One made-up folder, one question, two models. Only folders the process cannot open. How often real sessions search through Grep or Glob: unknown.

## Rerun it

Python 3 only. Steps 1-3 cost $0 and need no key.

1. `python3 -I scripts/demo.py` - last line `RESULT known hit pass, close clean pass`.
2. `python3 -I scripts/report.py --check` - rebuilds the report's numbers from the logs: 5 lines `OK ...`; a `MISMATCH`
   exits 1.
3. `python3 -I -m unittest discover -s tests` - `Ran 142 tests`, `OK`.
4. Optional, about $0.04 (`ANTHROPIC_API_KEY`, the `claude` CLI): one Opus run with the hook, no install needed:
   `python3 -I scripts/dev/b31_run.py paid --shape grep-only --hook --repeats 1 --cap 0.10 --model claude-opus-5-5`.
   Read `ADMIT r1 | says a folder could not be read True`. One run is not a rate.

## Background

This is one wrong answer I could trace to its cause. Most I couldn't. Check the answers that matter, and build small
checks that do it for you.

Where this started: a Stop hook in my own sessions (`extras/guard-absence-claim.sh`) that sends back answers claiming
something is absent. Of 35 such claims, 5 were shown wrong and 18 never checked
([label-count :15 :16](evidence/lab-logs/label-count-2026-11-29-r3.log)). Run over 16 wrong answers from these
tests, it fired on none ([:30](evidence/lab-logs/guard-on-opus-runs-2026-12-12.log)).

[The article](https://dev.to/sara_bezjak/claude-codes-search-couldnt-open-a-locked-folder-the-model-said-it-didnt-exist-1i4c) tells the whole story, the guard included.

MIT license.
