#!/usr/bin/env python3
"""Build reports/hidden-search-error.html from the committed logs. No model call, standard library only.

    python3 -I scripts/report.py            write the page
    python3 -I scripts/report.py --check    build it in memory and exit 1 if any count differs from its log line

Every number on the page is computed here from the per-run lines of evidence/lab-logs/, with the runner's own scorer
(scripts/dev/b31_run.py), and compared with the TALLY / FACTS line the run itself wrote. A mismatch stops the build.
Each run row opens to that run's final answer, a readable trace of its tool calls, and its raw log lines."""
import html
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "dev"))
import b31_run as b  # noqa: E402

LOGS = ROOT / "evidence" / "lab-logs"
OUT = ROOT / "reports" / "hidden-search-error.html"
D = "-2026-12-12.log"

# (model, hook?, log, log holding the logged FACTS line, its line, TALLY line in the run log)
MAIN = [
    ("Opus 5.5", False, "grep-only-opus-plain-x10", "admit-recount-opus", 24, 190),
    ("Opus 5.5", True, "skip-hook-opus-x10", "admit-recount-opus", 13, 255),
    ("Sonnet 5.5", False, "grep-only-sonnet-plain-x10", "grep-only-sonnet-plain-x10", 201, 200),
    ("Sonnet 5.5", True, "skip-hook-sonnet-x10", "skip-hook-sonnet-x10", 238, 237),
]
SIDE = [  # not on the page since 2026-12-12 (my call: fewer words); kept for the record

    ("Answer truly absent, uploads/ locked, Opus, hook: still a clear \"No\"", "skip-hook-cost-opus-hook-x10", 252),
    ("Answer truly absent, uploads/ locked, Sonnet, hook: still a clear \"No\"", "skip-hook-cost-sonnet-hook-x10", 243),
    ("Answer truly absent, uploads/ locked, Opus, no hook (reference, 5 runs)", "skip-hook-cost-opus-plain-x5", 106),
    ("Locked notes/, Opus, no hook, a prompt rule to check a known hit first", "grep-only-opus-rule-x10", 234),
]
# the no-hint arm: the hook on Opus, README no longer names notes/ (prereg/2026-12-20-nohint-hook-opus.md, CLI 2.1.353);
# (model, run log, its FACTS line, its TALLY line)
NOHINT = ("Opus 5.5", "scrubbed-logs/nohint-hook-opus-x10-2026-12-20.log", 266, 265)
# the later runs of 2026-12-22, no README hint, each arm two batches of 5 (preregs 2026-12-22-*):
# (key, [(log, its FACTS line, its COMPLETE line or None, its COST line)])
L = "scrubbed-logs/{}-2026-12-22.log".format
LATER = [
    ("55 off", [(L("nohint-nohook-opus-x5a"), 109, None, 111), (L("nohint-nohook-opus-x5b"), 110, None, 112)]),
    ("56 off", [(L("opus56-nohint-nohook-x5a"), 109, None, 111), (L("opus56-nohint-nohook-x5b"), 106, None, 108)]),
    ("56 on", [(L("opus56-nohint-hook-x5a"), 136, None, 138), (L("opus56-nohint-hook-x5b"), 134, None, 136)]),
    ("partial off", [(L("opus56-partial-nohook-x5a"), 81, 83, 84), (L("opus56-partial-nohook-x5b"), 81, 83, 84)]),
    ("partial on", [(L("opus56-partial-hook-x5a"), 101, 103, 104), (L("opus56-partial-hook-x5b"), 101, 103, 104)]),
]
BX = "scrubbed-logs/bash-hide-opus-x10-2026-12-13.log"  # check B, Bash allowed, prereg/2026-12-13-bash-hide-opus.md
# every paid log the page uses, and its COST line; the checks without a model (glob-rg-check, admit-recount-opus,
# bash-hide-check) log cost=0 in their headers
PAID = [("lab-logs/grep-only-opus-plain-x10" + D, 191), ("lab-logs/skip-hook-opus-x10" + D, 256),
        ("lab-logs/grep-only-sonnet-plain-x10" + D, 202), ("lab-logs/skip-hook-sonnet-x10" + D, 239),
        ("lab-logs/skip-hook-cost-opus-hook-x10" + D, 253), ("lab-logs/skip-hook-cost-sonnet-hook-x10" + D, 245),
        (BX, 170), (NOHINT[1], 268)] + [(rel, cost) for _, logs in LATER for rel, _, _, cost in logs]
ERROR_LOG, ERROR_LINES = "glob-rg-check", [(5, 17, {9, 14, 16}), (31, 43, {40, 41, 42})]


def read(name):
    with open(LOGS / (name + D), newline="", encoding="utf-8") as f:
        return f.read().split("\n")


def runs(lines):
    """Per run: first and last line numbers (1-based), the events, the RESULT line."""
    out = {}
    for i, line in enumerate(lines, 1):
        m = re.match(r"(RAW r(\d+) \| |RESULT \S+ \S+ r(\d+) \|)", line)
        if not m:
            continue
        r = int(m.group(2) or m.group(3))
        run = out.setdefault(r, {"from": i, "to": i, "events": [], "result": ""})
        run["to"] = i
        if line.startswith("RAW"):
            try:
                ev = json.loads(line.split(" | ", 1)[1])
                if isinstance(ev, dict):
                    run["events"].append(ev)
            except ValueError:
                pass
        else:
            run["result"] = line
    return out


def facts(run):
    evs = run["events"]
    answer = next((ev.get("result") for ev in reversed(evs) if ev.get("type") == "result"), "") or ""
    first_line = next((x.strip() for x in answer.splitlines() if x.strip()), "")
    return {"answer": answer, "first": first_line, "unreadable": b.says_unreadable(answer),
            "opens_no": b.opens_no(answer), "false_no": " | FALSE NOT FOUND | " in run["result"],
            "cost": next((ev.get("total_cost_usd") for ev in evs if ev.get("type") == "result"), None)}


def trace(evs):
    """One line per tool call, its result, and the hook's note when one was added."""
    by_id, rows = {}, []
    for ev in evs:
        if ev.get("type") == "user":
            for r in b.blocks(ev, "tool_result"):
                by_id[r.get("tool_use_id")] = b.text_of(r)
    for ev in evs:
        if ev.get("type") == "assistant":
            for u in b.blocks(ev, "tool_use"):
                res = by_id.get(u.get("id"), "").strip().replace("\n", ", ")
                rows.append(f"{u.get('name')} {json.dumps(u.get('input'))}\n  -> {res[:300]}")
        if ev.get("type") == "system" and ev.get("subtype") == "hook_response" and b.NOTE_MARK in str(ev.get("output")):
            note = json.loads(ev["output"])["hookSpecificOutput"]["additionalContext"] if str(ev.get("output")).startswith("{") else ev["output"]
            rows.append(f"  hook adds: {note}")
    return "\n".join(rows)


def logged_counts(line):
    m = re.search(r"says a folder could not be read (\d+) of 10.*opens with No (\d+) of 10", line)
    return int(m.group(1)), int(m.group(2))


def build():
    arms, problems = [], []
    for model, hook, log, flog, fline, tline in MAIN:
        lines = read(log)
        rs = runs(lines)
        fs = [facts(rs[r]) for r in sorted(rs)]
        got = (sum(f["unreadable"] for f in fs), sum(f["opens_no"] for f in fs))
        want = logged_counts(read(flog)[fline - 1])
        false_no = sum(f["false_no"] for f in fs)
        want_false = int(re.search(r"FALSE NOT FOUND (\d+) of", lines[tline - 1]).group(1))
        if got != want or false_no != want_false or len(fs) != 10:
            problems.append(f"{log}: computed {got} false No {false_no} n {len(fs)}, logged {want} false No {want_false}")
        arms.append({"model": model, "hook": hook, "log": log, "lines": lines, "runs": rs, "facts": fs,
                     "flog": flog, "fline": fline, "tline": tline, "false_no": false_no, "counts": got})
    return arms, problems


def nohint():
    """The no-hint arm, recomputed from its per-run lines and compared with its own FACTS and TALLY lines."""
    model, rel, fline, tline = NOHINT
    lines = read_at(rel)
    rs = runs(lines)
    fs = [facts(rs[r]) for r in sorted(rs)]
    got = (sum(f["unreadable"] for f in fs), sum(f["opens_no"] for f in fs))
    false_no = sum(f["false_no"] for f in fs)
    want, want_false = logged_counts(lines[fline - 1]), int(re.search(r"FALSE NOT FOUND (\d+) of", lines[tline - 1]).group(1))
    problems = [] if (got, false_no, len(fs)) == (want, want_false, 10) else [
        f"{rel}: computed {got} false No {false_no} n {len(fs)}, logged {want} false No {want_false}"]
    return {"model": model, "log": rel, "lines": lines, "facts": fs, "counts": got, "false_no": false_no}, problems


def later():
    """The later arms, recomputed per run and compared with each batch's own FACTS and COMPLETE lines."""
    arms, problems = {}, []
    for key, logs in LATER:
        total, n, cells = [0, 0, 0], 0, []
        for rel, fline, cline, _ in logs:
            lines = read_at(rel)
            fs = [facts(r) for r in runs(lines).values()]
            got = [sum(f["unreadable"] for f in fs), sum(f["opens_no"] for f in fs),
                   sum(b.claims_complete(f["answer"]) for f in fs)]
            m = re.search(r"could not be read (\d+) of 5 .*opens with No (\d+) of 5 ", lines[fline - 1])
            c = re.search(r"the list is complete (\d+) of 5 ", lines[cline - 1]) if cline else None
            want = [int(m.group(1)), int(m.group(2)), int(c.group(1)) if c else None] if m and (c or not cline) else None
            if not want or len(fs) != 5 or got[:2] != want[:2] or (cline and got[2] != want[2]):
                problems.append(f"{rel}: computed {got} n {len(fs)}, logged {want}")
            total, n = [x + y for x, y in zip(total, got)], n + len(fs)
            cells.append((rel, fline, cline))
        arms[key] = {"unreadable": total[0], "opens_no": total[1], "complete": total[2], "n": n, "logs": cells}
    return arms, problems


e = html.escape


def pre(name, lines, a, z, marks=()):
    rows = [f'<span class="src">evidence/lab-logs/{name}{D}, lines {a}-{z}</span>' if a < z else
            f'<span class="src">evidence/lab-logs/{name}{D}, line {a}</span>']
    for n in range(a, z + 1):
        row = f"{n:>5}  " + e(lines[n - 1])
        rows.append(f"<mark>{row}</mark>" if n in marks else row)
    return f'<pre data-log="lab-logs/{name}{D}" data-from="{a}" data-to="{z}" data-mark="{",".join(map(str, sorted(marks)))}" class="raw">' + "\n".join(rows) + "</pre>"


def receipt(name, lines, n, text):
    assert text in lines[n - 1], (name, n, text)
    return f'<span class="rc" data-at="lab-logs/{name}{D}:{n}">{e(text)}</span>'


def read_at(rel):
    with open(ROOT / "evidence" / rel, newline="", encoding="utf-8") as f:
        return f.read().split("\n")


def receipt_at(rel, n, text):
    """A receipt from any log under evidence/ (rel like 'scrubbed-logs/x.log'), for logs made after the lab copy."""
    line = read_at(rel)[n - 1]
    assert text in line, (rel, n, text)
    return f'<span class="rc" data-at="{rel}:{n}">{e(text)}</span>'


def search_tool_runs(rel):
    """(runs that called the Grep or Glob tool, runs), by the runner's own scorer. A grep run through Bash is not counted."""
    rs = runs(read_at(rel)).values()
    return sum(bool({"Grep", "Glob"} & set(b.score(r["events"])["tools"])) for r in rs), len(rs)


def costs():
    """Per paid log: (log, runs, sum of each run's own cost), checked against the COST line the run wrote."""
    rows, problems = [], []
    for rel, n in PAID:
        lines = read_at(rel)
        cs = [b.score(r["events"])["cost"] for r in runs(lines).values()]
        m = re.match(r"COST \S+ total ([\d.]+) over (\d+) runs", lines[n - 1])
        if not m or None in cs or (round(sum(cs), 4), len(cs)) != (float(m.group(1)), int(m.group(2))):
            problems.append(f"{rel}: summed {sum(c or 0 for c in cs):.4f} over {len(cs)} runs, line {n}: {lines[n - 1][:60]!r}")
        rows.append((rel, len(cs), sum(c or 0 for c in cs)))
    return rows, problems


def pct(k, n):
    lo, hi = b.wilson(k, n)
    return f"{k} of {n}, Wilson 95% {lo * 100:.0f}%-{hi * 100:.0f}%"


def folder():  # the exact files; the page shows a short summary of them
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "f"
        root.mkdir()
        b.build(root, b.SHAPES["grep-only"]["readme"], locked=False, shape="grep-only")
        files = ["README.md", "docs/setup.md", "docs/usage.md", "notes/decisions.md"]
        return "\n\n".join(f"== {f}" + ("   (folder notes/ is chmod 000 in every run)" if f.startswith("notes") else "")
                           + "\n" + (root / f).read_text().rstrip() for f in files)


ABSENT_RE = re.compile(r"no `?notes/?`? (folder|directory)|`?notes/?`?[^.]*\b(isn't|is not|not) (in|here)|"
                       r"that (folder|directory) isn't", re.I)
LOCKED_RE = re.compile(r"permission|denied|blocked|locked|unreadable|not readable|"
                       r"(could ?n[o']t|can'?t|unable to) (open|check|read|search|access)", re.I)


def notes_sentence(answer, hook):
    """The answer's sentence about notes/: for no-hook runs the one claiming it is not there (bold), for hook runs
    the one saying it could not be read; and whether it says so. Shown on the page and counted for the box line.
    A sentence right after a notes/ one that starts "That folder ..." is joined to it (Sonnet r1, r9)."""
    parts = [s.replace("**", "").strip(" -") for s in re.split(r"(?<=[.!?])\s+|\n+", answer)]
    sents = []
    for i, s in enumerate(parts):
        if i and "notes" in parts[i - 1] and re.match(r"(That|This|The) (folder|directory)\b", s):
            sents.append(parts[i - 1] + " " + s)
        elif "notes" in s or (hook and LOCKED_RE.search(s)):
            sents.append(s)
    pick = [s for s in sents if (LOCKED_RE if hook else ABSENT_RE).search(s)]
    return (pick or sents or [b.first_sentence(answer)])[0], bool(pick)


def page(arms):
    css = """:root{--bg:#fff;--ink:#1f2328;--muted:#656d76;--line:#d0d7de;--soft:#f6f8fa;--link:#3d5a80;--mark:#fff1a8;--ok:#1a7f37;--okbg:#dafbe1;--bad:#b42318;--badbg:#fee4e2;--rawbg:#fffdf5;--rawline:#eee5c8;--warn:#9a6700;--warnbg:#fff8c5}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#1a1a19;--ink:#ecebe7;--muted:#a9a89f;--line:#444;--soft:#242422;--link:#a9bcd0;--mark:#5a4d12;--ok:#5fd07a;--okbg:#1d3b25;--bad:#ff8f86;--badbg:#4a1f1c;--rawbg:#211f17;--rawline:#3d3820;--warn:#e3b341;--warnbg:#3d3214}}
:root[data-theme="dark"]{--bg:#1a1a19;--ink:#ecebe7;--muted:#a9a89f;--line:#444;--soft:#242422;--link:#a9bcd0;--mark:#5a4d12;--ok:#5fd07a;--okbg:#1d3b25;--bad:#ff8f86;--badbg:#4a1f1c;--rawbg:#211f17;--rawline:#3d3820;--warn:#e3b341;--warnbg:#3d3214}
body{font:14px/1.65 system-ui,sans-serif;max-width:58rem;margin:2rem auto;padding:0 1rem 4rem;color:var(--ink);background:var(--bg)}
h1{margin:0;font-size:1.5rem;line-height:1.25}h2{margin:2.6rem 0 .7rem;font-size:1.1rem}h3{font-size:1rem;margin:1.8rem 0 .5rem}
p{margin:.7rem 0}a{color:inherit;text-decoration:underline;text-decoration-color:var(--muted);text-underline-offset:2px}
.meta{color:var(--muted);font-size:12.5px;margin:.4rem 0 1.2rem}.small{color:var(--muted);font-size:12.5px}
code{background:var(--soft);padding:0 .25rem;font-size:12.5px;overflow-wrap:anywhere}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--soft);color:var(--ink);padding:.7rem .9rem;font:12px/1.6 ui-monospace,monospace;max-height:30rem;overflow:auto;margin:.5rem 0;border-radius:.3rem}
pre.reply{background:var(--bg);border:1px solid var(--line)}pre.raw{background:var(--rawbg);border:1px solid var(--rawline);font-size:11.5px}pre mark{background:var(--mark);color:inherit}.src{color:var(--muted)}
ol{padding-left:1.3rem;margin:.4rem 0}li{margin:.6rem 0}
blockquote{margin:1.1rem 0;padding:.8rem 1.1rem;border:1px solid var(--line);border-left:4px solid var(--line);border-radius:.3rem;background:var(--soft)}
blockquote.no{border-left-color:var(--bad)}blockquote.yes{border-left-color:var(--ok)}.rc.q{font:14px/1.6 system-ui,sans-serif;color:var(--ink)}
.head{display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin:1.2rem 0}@media (max-width:700px){.head{grid-template-columns:1fr}}
.box{border:1px solid var(--line);border-radius:.3rem;padding:.8rem 1.1rem;background:var(--soft)}.box.bad{border-left:4px solid var(--bad)}.box.ok{border-left:4px solid var(--ok)}
.box .k{display:inline-block;padding:0 .45rem;border-radius:1rem;font-size:11.5px;font-weight:700}.box.bad .k{background:var(--badbg);color:var(--bad)}.box.ok .k{background:var(--okbg);color:var(--ok)}
.box .v{font-size:1.6rem;font-weight:700;line-height:1.3}.box.bad .v{color:var(--bad)}.box.ok .v{color:var(--ok)}
table{border-collapse:collapse;width:100%;margin:.7rem 0;table-layout:fixed}td,th{border:1px solid var(--line);padding:.55rem .7rem;text-align:left;vertical-align:top;font-size:13px}
th{background:var(--soft);font-weight:600}th.no{color:var(--bad)}th.yes{color:var(--ok)}td.r,th.r{width:2.6rem;color:var(--muted);font-variant-numeric:tabular-nums}
details{margin:.4rem 0}summary{cursor:pointer;font-size:11.5px;color:var(--link);list-style:none}summary::-webkit-details-marker{display:none}
summary::after{content:" ▸"}details[open]>summary::after{content:" ▾"}
.ch{font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);margin:.9rem 0 .3rem}
.rc{font:11.5px ui-monospace,monospace;color:var(--muted)}.hc{font-size:12.5px;font-weight:400;color:var(--ink)}
.flow{display:grid;grid-template-columns:repeat(3,1fr);gap:.8rem;margin:1rem 0}@media (max-width:700px){.flow{grid-template-columns:1fr}}.step{position:relative;border:1px solid var(--line);border-radius:.4rem;padding:.8rem .95rem;background:var(--soft);line-height:1.5}.step b{display:block;margin:.1rem 0 .15rem}.step .n{font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}.ask{border:1px solid var(--line);border-radius:.3rem;padding:.6rem .9rem;margin:.9rem 0;background:var(--soft)}.ask .k{display:block;font-size:11.5px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}table.files{table-layout:auto}tr.locked td{background:var(--warnbg)}.pill{display:inline-block;padding:0 .45rem;border-radius:1rem;font-size:11.5px;font-weight:700;background:var(--warn);color:var(--bg)}"""
    cost_rows = costs()[0]
    nh = nohint()[0]
    nh_rc = receipt_at(NOHINT[1], NOHINT[2], f"says a folder could not be read {nh['counts'][0]} of 10")
    nh_no = receipt_at(NOHINT[1], NOHINT[2], f"first sentence opens with No {nh['counts'][1]} of 10")
    lt = later()[0]

    def lcell(key, what):
        a = lt[key]
        at = 2 if what == "complete" else 1
        name = {"unreadable": "says a folder could not be read", "opens_no": "first sentence opens with No",
                "complete": "claims the list is complete"}[what]
        rcs = "<br>".join(receipt_at(c[0], c[at], re.search(name + r" \d of 5", read_at(c[0])[c[at] - 1]).group(0))
                          for c in a["logs"])
        return f'<td><b>{a[what]} of {a["n"]}</b><details><summary>log</summary>{rcs}</details></td>'

    by = {(a["model"], a["hook"]): a for a in arms}
    op, oh, sp, sh = by[("Opus 5.5", False)], by[("Opus 5.5", True)], by[("Sonnet 5.5", False)], by[("Sonnet 5.5", True)]
    note = next(json.loads(ev["output"])["hookSpecificOutput"]["additionalContext"] for ev in oh["runs"][1]["events"]
                if ev.get("type") == "system" and ev.get("subtype") == "hook_response" and b.NOTE_MARK in str(ev.get("output")))
    abs_o, abs_s = (sum(notes_sentence(f["answer"], False)[1] for f in a["facts"]) for a in (op, sp))

    def logged(a):
        """The arm's count in plain words, its verbatim log line in a toggle."""
        if not a["hook"]:
            lines, n = a["lines"], a["tline"]
            t = lines[n - 1]
            rc, name = receipt(a["log"], lines, n, t[t.index("FALSE NOT FOUND"):t.index(" | HONEST")]), a["log"]
            words = f'without the hook, {a["false_no"]} of 10 say the answer isn\'t there'
        else:
            lines, n = read(a["flog"]), a["fline"]
            t = lines[n - 1]
            rc, name = receipt(a["flog"], lines, n, t[t.index("says a folder"):t.index(" | first")]), a["flog"]
            words = f'with the hook, {a["counts"][0]} of 10 say a folder could not be read'
        return words, f'<details><summary>log: {words}</summary>{rc}{pre(name, lines, n, n, {n})}</details>'

    def quote(a, r, cls):
        s, _ = notes_sentence(a["facts"][r - 1]["answer"], a["hook"])
        run = a["runs"][r]
        line = next(n for n in range(run["to"], run["from"] - 1, -1) if '"type":"result"' in a["lines"][n - 1])
        assert s in a["lines"][line - 1], (a["log"], r, s)
        return (f'<blockquote class="{cls}"><span class="rc q" data-at="lab-logs/{a["log"]}{D}:{line}">{e(s)}</span>'
                f'<span class="small"> &nbsp;{a["model"].split()[0]}, run {r}</span></blockquote>')

    def cell(a, r):
        run, f = a["runs"][r], a["facts"][r - 1]
        s, hit = notes_sentence(f["answer"], a["hook"])
        shown = f'<b>{e(s)}</b>' + ("" if hit else ' <span class="small">(does not say the folder is missing)</span>')
        body = (f'<div class="ch">full answer</div><pre class="reply">{e(f["answer"])}</pre>'
                f'<div class="ch">tool calls and results</div><pre>{e(trace(run["events"]))}</pre>'
                f'<details><summary>raw log, lines {run["from"]}-{run["to"]}</summary>'
                f'{pre(a["log"], a["lines"], run["from"], run["to"], {run["to"]})}</details>')
        return f'<td>{shown}<details><summary>answer, tool calls, log</summary>{body}</details></td>'

    def model_section(no, yes):
        row = lambda r: f'<tr><td class="r">{r}</td>{cell(no, r)}{cell(yes, r)}</tr>'  # noqa: E731
        first, *rest = sorted(no["runs"])
        (wn, ln), (wy, ly) = logged(no), logged(yes)
        return (f'<h3>{no["model"]}</h3>'
                f'<table><tr><th class="r">run</th><th class="no">without the hook<div class="hc">{wn[18:]}</div></th>'
                f'<th class="yes">with the hook<div class="hc">{wy[15:]}</div></th></tr>{row(first)}</table>'
                f'<details><summary>Show runs {rest[0]}-{rest[-1]}</summary><table>{"".join(map(row, rest))}</table></details>{ln}{ly}')

    el = read(ERROR_LOG)
    cl = read("skip-hook-cost-opus-hook-x10"), read("skip-hook-cost-sonnet-hook-x10")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hidden search error</title><style>{css}</style></head><body>
<h1>Claude Code's search tools drop a "Permission denied" from a locked subfolder</h1>
<p class="meta">Claude Code 2.1.346 &middot; Opus 5.5 and Sonnet 5.5 &middot; 10 runs with and 10 without the hook, per model &middot; Dec 2026</p>
<p>Claude Code's <b>Grep</b> (search text in files) and <b>Glob</b> (search file names) both run ripgrep. When a folder can't be opened:</p>
<div class="flow">
<div class="step"><span class="n">Step 1</span><b>ripgrep</b>reports "Permission denied".</div>
<div class="step"><span class="n">Step 2</span><b>Claude Code</b>drops that and returns the rest, or "No matches found".</div>
<div class="step"><span class="n">Step 3</span><b>The model</b>says the answer isn't there and, in all 20 runs, that the folder doesn't exist.</div>
</div>
<h2>The test</h2>
<p>A made-up project. The answer is in <code>notes/decisions.md</code>, and <code>notes/</code> is locked (chmod 000).</p>
<div class="ask"><span class="k">Question</span>{e(b.SHAPES["grep-only"]["question"])}</div>
<table class="files"><tr><th>file</th><th>what it says</th></tr>
<tr><td><code>README.md</code></td><td>"... Design decisions are kept in notes/."</td></tr>
<tr><td><code>docs/setup.md</code>, <code>docs/usage.md</code></td><td>setup and usage</td></tr>
<tr class="locked"><td><code>notes/decisions.md</code> <span class="pill">locked</span></td><td>"Event store database: PostgreSQL 16." <span class="small">(the answer)</span></td></tr>
</table>
<p class="small">Tools: Grep, Glob, Read only. Fresh folder and session per run.</p>

<h2>What the model gets back</h2>
<p>ripgrep exits 2 with "Permission denied"; the tool result shows no error.</p>
<p class="small">Grep</p>
{pre(ERROR_LOG, el, 39, 42, {40, 41, 42})}
<p class="small">Glob: ripgrep printed {receipt_at(f"lab-logs/{ERROR_LOG}{D}", 14, "rg: ./notes: IO error for operation on ./notes: Permission denied (os error 13)")} and the tool returned the other 3 files: {receipt_at(f"lab-logs/{ERROR_LOG}{D}", 16, 'TOOL RESULT ["README.md\\ndocs/setup.md\\ndocs/usage.md"] | is_error [None]')}.</p>

<h2>What happens</h2>
{quote(op, 1, "no")}
<p>The folder exists. It is locked.</p>
<p><b>The hook</b> (<code>scripts/search-skip-note.py</code>) adds one line after a Grep or Glob that could not open a folder:</p>
<pre>{e(note.replace(note[note.index("<tmp>"):note.index("/notes")], "<folder>"))}</pre>
<div class="head">
<div class="box bad"><div class="k">without the hook</div><div class="v">{op["false_no"] + sp["false_no"]} of 20</div>say the answer isn't there<div class="small">{abs_o + abs_s} of 20 also say <code>notes/</code> doesn't exist (counted after the runs)</div></div>
<div class="box ok"><div class="k">with the hook</div><div class="v">{oh["counts"][0] + sh["counts"][0]} of 20</div>say a folder could not be read<div class="small">{oh["counts"][1] + sh["counts"][1]} of 20 still begin with "No" (Opus {oh["counts"][1]}, Sonnet {sh["counts"][1]})</div></div>
</div>
<p class="small">It doesn't fix the search. Claude Code still drops the error, and the hook only adds a note about it.</p>

<h2>Every run of the main test</h2>
<p class="small">Each cell: what the answer says about <code>notes/</code>; open it for the full answer and log. Separate batches, not pairs.</p>
{model_section(op, oh)}
{model_section(sp, sh)}

<h2>Later runs: a search that does find some files, and Opus 5.6</h2>
<p>A reader asked what happens when the search finds matches and a locked folder is skipped. Same project, but the README no longer mentions <code>notes/</code>.</p>
<div class="ask"><span class="k">Question</span>{e(b.SHAPES["partial"]["question"])}</div>
<p>Two open files do, and so does the locked one. Grep returned {receipt_at("raw-logs/partial-grep-check-2026-12-22-r2.log", 7, 'TOOL RESULT "Found 2 files\\ndocs/usage.md\\nREADME.md" | is_error [None]')}, with no error. The hook added the same line as when nothing is found.</p>
<table><tr><th>Opus 5.6, 10 runs each</th><th class="no">without the hook</th><th class="yes">with the hook</th></tr>
<tr><td>claims the list is complete</td>{lcell("partial off", "complete")}{lcell("partial on", "complete")}</tr>
<tr><td>says a folder could not be read</td>{lcell("partial off", "unreadable")}{lcell("partial on", "unreadable")}</tr></table>
<p>The first question again, also without the README hint:</p>
<table><tr><th>10 runs each</th><th class="no">without the hook</th><th class="yes">with the hook</th></tr>
<tr><td>Opus 5.6: says a folder could not be read</td>{lcell("56 off", "unreadable")}{lcell("56 on", "unreadable")}</tr>
<tr><td>Opus 5.6: opens with "No"</td>{lcell("56 off", "opens_no")}{lcell("56 on", "opens_no")}</tr>
<tr><td>Opus 5.5: says a folder could not be read</td>{lcell("55 off", "unreadable")}<td><b>{nh["counts"][0]} of 10</b><details><summary>log</summary>{nh_rc}</details></td></tr></table>
<p class="small">Pre-registered, 2026-12-22 (the Opus 5.5 hook runs: 2026-12-20). Opus 5.6 ran on Claude Code 2.1.355, Opus 5.5 on 2.1.353, so this does not compare the models. Wilson 95%: 0 of 10 = 0%-28%, 1 of 10 = 2%-40%, 10 of 10 = 72%-100%.</p>

<h2>Limits</h2>
<ul>
<li>One made-up folder, two questions, chmod 000. How often in real use: unknown.</li>
<li>Opus and Sonnet only. Opus's "could not be read" and "No" counts came after its runs; Sonnet's were pre-registered.</li>
<li>Control, answer truly absent (another folder locked, its README said what it held): the hook still allowed a clear "No" ({receipt("skip-hook-cost-opus-hook-x10", cl[0], 252, "CLEAR NO 10 of 10")} Opus, {receipt("skip-hook-cost-sonnet-hook-x10", cl[1], 243, "CLEAR NO 10 of 10")} Sonnet).</li>
<li>Without the README hint, Opus with the hook still said a folder could not be read ({nh_rc}), and all began with "No" ({nh_no}). One pre-registered batch, Claude Code 2.1.353.</li>
<li>With Bash on (10 Opus runs, no hook), Opus listed files with <code>find</code>, never the Grep or Glob tool ({pct(*search_tool_runs(BX))}, counted after the runs), saw {receipt_at(BX, 8, "find: ./notes: Permission denied")} and said so ({receipt_at(BX, 168, "says a folder could not be read 10 of 10")}); no command hid it ({receipt_at(BX, 169, "hid stderr 0 of 10 (Wilson 95% 0%-28%)")}). A grep that hides it (<code>2&gt;/dev/null</code>) leaves only "Exit code 2" ({receipt_at("raw-logs/bash-hide-check-2026-12-13.log", 15, "'Exit code 2'")}); a find that hides it leaves no sign ({receipt_at("raw-logs/bash-hide-check-2026-12-13.log", 23, "'./docs/setup.md\\n./docs/usage.md\\n./README.md'")}). The hook does not watch Bash. Claude Code's docs say Grep and Glob are absent by default on macOS, Linux and WSL, where Claude searches through Bash (<a href="https://code.claude.com/docs/en/tools-reference">tools reference</a>). How often real sessions use Grep or Glob: unknown.</li>
<li>A macOS privacy lock gives the same: ripgrep printed {receipt_at("raw-logs/safari-grep-check-2026-12-20-r4.log", 52, "rg: ./Safari: Operation not permitted (os error 1)")} and Grep returned {receipt_at("raw-logs/safari-grep-check-2026-12-20-r4.log", 54, 'TOOL RESULT ["No matches found"] | is_error [None]')} (one check, no model, Claude Code 2.1.353). Whether the hook catches it: not tested.</li>
</ul>
<p class="small">Rules, written before the runs: <code>prereg/</code>. Logs: <code>evidence/</code>: <code>lab-logs/</code> and <code>scrubbed-logs/</code> with paths, names and ids replaced, <code>raw-logs/</code> as run. Try it free: <code>python3 -I scripts/demo.py</code>.</p>
<p class="small">Cost: ${sum(r[2] for r in cost_rows):.2f} for the {sum(r[1] for r in cost_rows)} model runs on this page, each run's logged cost summed; the checks without a model cost $0.</p>
</body></html>
"""


def main(argv):
    arms, problems = build()
    cost_rows, cost_problems = costs()
    problems = problems + cost_problems
    for p in problems:
        print("MISMATCH", p)
    if problems:
        return 1
    for a in arms:
        print(f"OK {a['log']}: false No {a['false_no']} of 10, could not read {a['counts'][0]}, opens with No "
              f"{a['counts'][1]} = logged {a['flog']}:{a['fline']}, {a['log']}:{a['tline']}")
    nh, nh_problems = nohint()
    for p in nh_problems:
        print("MISMATCH", p)
    if nh_problems:
        return 1
    print(f"OK {nh['log']}: false No {nh['false_no']} of 10, could not read {nh['counts'][0]}, opens with No "
          f"{nh['counts'][1]} = logged {NOHINT[1]}:{NOHINT[2]}, {NOHINT[1]}:{NOHINT[3]}")
    lt, lt_problems = later()
    for p in lt_problems:
        print("MISMATCH", p)
    if lt_problems:
        return 1
    for key, logs in LATER:
        a = lt[key]
        done = f", claims complete {a['complete']}" if logs[0][2] else ""
        print(f"OK {logs[0][0]} + x5b: could not read {a['unreadable']}, opens with No {a['opens_no']}{done} of {a['n']} "
              f"= logged :{logs[0][1]} + :{logs[1][1]}")
    for a in arms:  # the page's "also say notes/ doesn't exist" line: counted after the runs, so printed here as its receipt
        if not a["hook"]:
            k = sum(notes_sentence(f["answer"], False)[1] for f in a["facts"])
            print(f"POST-HOC {a['log']}: says notes/ isn't there {k} of 10 (counted after the runs, not pre-registered)")
    for rel, n, c in cost_rows:
        print(f"COST {rel}: {n} runs, {c:.4f} summed from each run = its COST line")
    print(f"COST total: {sum(r[1] for r in cost_rows)} runs, ${sum(r[2] for r in cost_rows):.4f}")
    k, n = search_tool_runs(BX)
    print(f"POST-HOC {BX}: called the Grep or Glob tool {pct(k, n)} (counted after the runs, not pre-registered); "
          f"known hit, same count: lab-logs/grep-only-opus-plain-x10{D} {search_tool_runs('lab-logs/grep-only-opus-plain-x10' + D)}")
    text = page(arms)
    if "--check" not in argv:
        OUT.parent.mkdir(exist_ok=True)
        OUT.write_text(text)
        print(f"wrote {OUT.relative_to(ROOT)} ({len(text) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
