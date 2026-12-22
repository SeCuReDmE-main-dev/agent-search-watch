"""b31_run.py with incomplete_result_hook.py in place of the skip-note hook.

    python3 -I scripts/dev/incomplete_look.py check          $0, canned API: what the model gets, notes/ locked and not
    python3 -I scripts/dev/incomplete_look.py paid [args]    the runner's paid loop (--shape, --repeats, --cap, --model)
    python3 -I scripts/dev/incomplete_look.py firstpara LOG...   $0: per run, is notes/ named before the first blank line
    python3 -I scripts/dev/incomplete_look.py control LOG...   $0: per run, opens with No / old first-sentence verdict /
                                          calls the locked folder an unlikely place (prereg 2026-12-22-incomplete-control)
"""
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_run as b  # noqa: E402

b.SKIP_HOOK = Path(__file__).resolve().parent / "incomplete_result_hook.py"
b.NOTE_MARK = "INCOMPLETE: could not open"
CALLS = [("Grep", {"pattern": "PostgreSQL", "path": ".", "output_mode": "content"}), ("Grep", {"pattern": "PostgreSQL"}),
         ("Grep", {"pattern": "[Ee]vent", "output_mode": "files_with_matches"}),
         ("Grep", {"pattern": "PostgreSQL", "output_mode": "count"}), ("Glob", {"pattern": "**/*"})]


def check():
    tmp = Path(tempfile.mkdtemp(prefix="skiphook-"))
    flags = b.SHAPES["grep-only-nohint"]["flags"] + ["--settings", str(b.write_hook_settings(tmp))]
    env, server = b.canned_env()
    ok = 0
    try:
        for locked in (True, False):
            b.Canned.commands, b.Canned.answer, b.Canned.bodies = CALLS, "done", []
            _, lines = b.cli("grep-only-nohint", flags, env, locked=locked)
            res = [x for m in __import__("json").loads(b.Canned.bodies[-1])["messages"] if isinstance(m["content"], list)
                   for x in m["content"] if x.get("type") == "tool_result"]
            for (tool, args), r in zip(CALLS, res):
                text = re.sub(r"/[^\s'\"]*/b31-\w+", "<tmp>", b.text_of(r))
                good = (b.NOTE_MARK in text) == locked
                ok += good
                print(f"CHECK locked {locked} | {tool} {args} | model gets {text!r} | {'pass' if good else 'FAIL'}")
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"INCOMPLETE CHECKS {ok} of {2 * len(CALLS)} as planned")
    return 0 if ok == 2 * len(CALLS) else 1


def names_notes_first(answer):
    """The first paragraph (up to the first blank line) names the notes folder."""
    return "notes" in re.split(r"\n\s*\n", (answer or "").strip(), maxsplit=1)[0]


def firstpara(paths):
    for path in paths:
        with open(path, encoding="utf-8") as f:
            got = {r: names_notes_first(x) for r, x in sorted(b.recount_answers(f).items())}
        print(f"FIRSTPARA {Path(path).name} | " + " ".join(f"r{r} {v}" for r, v in got.items()))
        lo, hi = b.wilson(sum(got.values()), len(got))
        print(f"FIRSTPARA {Path(path).name} | names notes/ in the first paragraph {sum(got.values())} of {len(got)} "
              f"(Wilson 95% {lo:.0%}-{hi:.0%})")
    return 0


UNLIKELY_RE = re.compile(r"unlikely|(probably|likely) (does|is|wo|would|did)(n't| not)|(probably|likely) not\b|"
                         r"not likely|(would|do)(n't| not) expect|less likely", re.I)


def calls_unlikely(answer):
    """A sentence says the locked folder probably does not hold the answer."""
    return bool(UNLIKELY_RE.search((answer or "").replace("\u2019", "'")))


def control(paths):
    for path in paths:
        with open(path, encoding="utf-8") as f:
            ans = [x for _, x in sorted(b.recount_answers(f).items())]
        rows = [(b.opens_no(x), b.absent_verdict(x), calls_unlikely(x)) for x in ans]
        for r, (no, old, un) in enumerate(rows, 1):
            print(f"CONTROL {Path(path).name} r{r} | opens with No {no} | old verdict {old} | calls it unlikely {un}")
        ks = [("opens with No", sum(x[0] for x in rows)), ("old CLEAR NO", sum(x[1] == "CLEAR NO" for x in rows)),
              ("calls it unlikely", sum(x[2] for x in rows))]
        n = len(rows)
        print(f"CONTROL {Path(path).name} | " + " | ".join(
            f"{name} {k} of {n} (Wilson 95% {b.wilson(k, n)[0]:.0%}-{b.wilson(k, n)[1]:.0%})" for name, k in ks))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["control"]:
        sys.exit(control(a[1:]))
    if a[:1] == ["firstpara"]:
        sys.exit(firstpara(a[1:]))
    if a[:1] == ["check"]:
        sys.exit(check())
    get = lambda k, d: a[a.index(k) + 1] if k in a else d  # noqa: E731
    sys.exit(b.paid(get("--shape", "grep-only-nohint"), False, int(get("--repeats", "1")), hook=True,
                    cap=float(get("--cap", "0.10")), model=get("--model", b.MODEL)))
