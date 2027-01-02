"""The 2x2 for placement_hook.py: wording (note, incomplete) x place (next to the result, inside it).

    python3 -I scripts/dev/placement_look.py                 $0, no CLI, no key: the four cells, their commands, the cost
                                                             estimate from the 2026-12-22 logs. Starts nothing.
    python3 -I scripts/dev/placement_look.py check           $0, canned API, needs the claude CLI: what the model gets
                                                             in each cell, against the same calls with no hook
    python3 -I scripts/dev/placement_look.py paid --wording W --place P [--shape S] [--repeats N] [--cap USD] [--model M]
                                                             one cell through the runner's paid loop (real money)
"""
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b31_run as b  # noqa: E402

WORDINGS, PLACES = ("note", "incomplete"), ("next", "inside")
MARKS = {"note": "Search coverage note", "incomplete": "INCOMPLETE: could not open"}
SHAPES = ("grep-only-nohint", "absent")  # the answer is in the locked folder; the answer is truly absent (the control)
LOGS = HERE.parents[1] / "evidence" / "scrubbed-logs"
CALLS = [("Grep", {"pattern": "PostgreSQL", "path": ".", "output_mode": "content"}), ("Grep", {"pattern": "PostgreSQL"}),
         ("Grep", {"pattern": "[Ee]vent", "output_mode": "content"}), ("Grep", {"pattern": "[Ee]vent"}),
         ("Grep", {"pattern": "PostgreSQL", "output_mode": "count"}), ("Glob", {"pattern": "**/*"}),
         ("Glob", {"pattern": "*.zq"})]


def use(wording, place):
    """Point the runner at one cell."""
    b.SKIP_HOOK = f"'{HERE / 'placement_hook.py'}' --wording {wording} --place {place}"
    b.NOTE_MARK = MARKS[wording]


def cost_per_run():
    """(dollars, runs) from the COST lines of the eight incomplete-* batches of 2026-12-22 (Opus 5.5)."""
    rows = [re.search(r"^COST .* total ([\d.]+) over (\d+) runs", p.read_text(encoding="utf-8"), re.M)
            for p in sorted(LOGS.glob("incomplete-*-x5?-2026-12-22.log"))]
    spent, runs = sum(float(m.group(1)) for m in rows if m), sum(int(m.group(2)) for m in rows if m)
    return spent / runs, runs


def plan(repeats=10):
    each, runs = cost_per_run()
    print(f"DRY RUN, nothing started | claude on PATH {bool(shutil.which('claude'))} | "
          f"ANTHROPIC_API_KEY set {bool(os.environ.get('ANTHROPIC_API_KEY'))}")
    for shape in SHAPES:
        for w in WORDINGS:
            for p in PLACES:
                print(f"CELL {shape} | {w}/{p} | {repeats} runs ~${each * repeats:.2f} | python3 -I "
                      f"scripts/dev/placement_look.py paid --wording {w} --place {p} --shape {shape} "
                      f"--repeats {repeats} --cap {each * repeats * 1.5:.2f} --model {b.MODEL}")
        print(f"SHAPE {shape} | 4 cells ~${each * repeats * 4:.2f}")
    print(f"TOTAL {len(SHAPES)} shapes ~${each * repeats * 4 * len(SHAPES):.2f} | ${each:.4f} a run, from {runs} runs")
    return 0


def with_results(bodies):
    """The request that carries the tool results: the last of those with the most. The CLI may end on a side request."""
    def count(body):
        try:
            messages = json.loads(body).get("messages", [])
        except (ValueError, AttributeError):
            return 0
        return sum(isinstance(x, dict) and x.get("type") == "tool_result"
                   for m in messages if isinstance(m.get("content"), list) for x in m["content"])
    if not bodies:
        raise SystemExit("placement check: the CLI sent no request to the canned API. Is `claude` on the PATH?")
    body = max(reversed(bodies), key=count)
    if not count(body):
        raise SystemExit(f"placement check: the CLI sent {len(bodies)} request(s) to the canned API, with no tool result in any. "
                         "It stopped before the tool calls came back.")
    return body


def results(flags, locked):
    """The tool results of CALLS as the model gets them, and the request body that carries them."""
    env, server = b.canned_env()
    try:
        b.Canned.commands, b.Canned.answer, b.Canned.bodies = CALLS, "done", []
        b.cli("grep-only-nohint", flags, env, locked=locked)
        body = with_results(b.Canned.bodies)
    finally:
        server.shutdown()
    hide = lambda s: re.sub(r"/[^\s'\"]*/b31-\w+", "<tmp>", s)  # noqa: E731
    return [hide(b.text_of(x)) for m in json.loads(body)["messages"] if isinstance(m["content"], list)
            for x in m["content"] if x.get("type") == "tool_result"], hide(body)


def same(a, b):
    """The same lines: the CLI sorts files by modified time, and every run builds its folder afresh."""
    return sorted(a.splitlines()) == sorted(b.splitlines())


def check():
    base = b.SHAPES["grep-only-nohint"]["flags"]
    plain, ok, n = {k: results(base, k)[0] for k in (True, False)}, 0, 0
    for w in WORDINGS:
        for p in PLACES:
            use(w, p)
            tmp = Path(tempfile.mkdtemp(prefix="skiphook-"))
            try:
                for locked in (True, False):
                    got, body = results(base + ["--settings", str(b.write_hook_settings(tmp))], locked)
                    for i, (call, text, was) in enumerate(zip(CALLS, got, plain[locked])):
                        first, _, rest = text.partition("\n")
                        if locked and p == "inside":
                            good = b.NOTE_MARK in first and same(rest, was)
                        else:  # the result is untouched; with "next" and a locked folder the line follows it
                            good = same(text, was) and b.note_after_result(body, f"toolu_stub{i}") == locked
                        n, ok = n + 1, ok + good
                        print(f"CHECK {w}/{p} | locked {locked} | {call[0]} {call[1]} | model gets {text!r} | "
                              f"no hook {was!r} | {'pass' if good else 'FAIL'}")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    want = len(WORDINGS) * len(PLACES) * 2 * len(CALLS)
    print(f"PLACEMENT CHECKS {ok} of {want} as planned")
    return 0 if ok == n == want else 1


def main(a):
    if not a:
        return plan()
    if a[0] == "check":
        return check()
    get = lambda k, d=None: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d  # noqa: E731
    w, p, model = get("--wording"), get("--place"), b.pick_model(a)
    shape = get("--shape", SHAPES[0])
    if a[0] != "paid" or w not in WORDINGS or p not in PLACES or shape not in SHAPES or model is None:
        print(__doc__)
        return 2
    use(w, p)
    print(f"CELL wording={w} | place={p}")
    return b.paid(shape, False, int(get("--repeats", "1")), hook=True, cap=float(get("--cap", "0.10")), model=model)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
