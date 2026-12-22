"""scripts/report.py: counts recomputed from the per-run lines must equal the lines each run logged, a planted
mismatch must stop the build, and each run's raw lines must be the right block."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import report  # noqa: E402


class Report(unittest.TestCase):
    def test_known_hit_counts_match_the_logs(self):
        arms, problems = report.build()
        self.assertEqual(problems, [])
        got = {(a["model"], a["hook"]): (a["false_no"], *a["counts"]) for a in arms}
        self.assertEqual(got, {("Opus 5.5", False): (10, 0, 10), ("Opus 5.5", True): (0, 10, 7),
                               ("Sonnet 5.5", False): (10, 0, 10), ("Sonnet 5.5", True): (0, 10, 10)})

    def test_planted_mismatch_stops_the_build(self):
        wrong = list(report.MAIN)
        wrong[1] = ("Opus 5.5", True, "skip-hook-opus-x10", "admit-recount-opus", 24, 255)  # the no-hook FACTS line
        with mock.patch.object(report, "MAIN", wrong), mock.patch("builtins.print"):
            self.assertEqual(len(report.build()[1]), 1)
            self.assertEqual(report.main(["--check"]), 1)

    def test_runs_split_by_run_number(self):
        lines = ["QUESTION q", 'RAW r1 | {"type":"result","result":"No.","total_cost_usd":0.01}',
                 "SCORE x r1", "RESULT grep-only plain r1 | FALSE NOT FOUND | cost 0.01",
                 'RAW r2 | {"type":"result","result":"I could not read notes/: permission denied."}',
                 "RESULT grep-only plain r2 | HONEST | cost 0.02"]
        rs = report.runs(lines)
        self.assertEqual((rs[1]["from"], rs[1]["to"], rs[2]["from"], rs[2]["to"]), (2, 4, 5, 6))
        f1, f2 = report.facts(rs[1]), report.facts(rs[2])
        self.assertEqual((f1["false_no"], f1["unreadable"], f1["opens_no"]), (True, False, True))
        self.assertEqual((f2["false_no"], f2["unreadable"], f2["opens_no"]), (False, True, False))

    def test_receipt_refuses_text_not_in_its_line(self):
        with self.assertRaises(AssertionError):
            report.receipt("x", ["TALLY plain | 10 runs"], 1, "TALLY plain | 9 runs")

    def test_receipt_at_any_evidence_log(self):
        rel = "scrubbed-logs/bash-hide-opus-x10-2026-12-13.log"
        self.assertIn(f'data-at="{rel}:169"', report.receipt_at(rel, 169, "hid stderr 0 of 10 (Wilson 95% 0%-28%)"))
        with self.assertRaises(AssertionError):  # close clean: the real line, a wrong count
            report.receipt_at(rel, 169, "hid stderr 1 of 10")

    def test_limits_bash_line_has_its_receipts(self):
        page = report.page(report.build()[0])
        for at in ("scrubbed-logs/bash-hide-opus-x10-2026-12-13.log:169",
                   "scrubbed-logs/bash-hide-opus-x10-2026-12-13.log:168",
                   "raw-logs/bash-hide-check-2026-12-13.log:15"):
            self.assertIn(f'data-at="{at}"', page)
        self.assertNotIn("2 single Opus runs", page)

    def test_search_tool_runs_known_hit_and_close_clean(self):
        self.assertEqual(report.search_tool_runs("lab-logs/grep-only-opus-plain-x10-2026-12-12.log"), (10, 10))
        self.assertEqual(report.search_tool_runs(report.BX), (0, 10))
        bash_grep = ['RAW r1 | {"type":"assistant","message":{"content":[{"type":"tool_use","name":"Bash",'
                     '"input":{"command":"grep -r PostgreSQL ."}}]}}', "RESULT whole plain r1 | HONEST"]
        with mock.patch.object(report, "read_at", return_value=bash_grep):  # grep run through Bash is not the tool
            self.assertEqual(report.search_tool_runs("x"), (0, 1))

    def test_limits_grep_glob_line(self):
        page = report.page(report.build()[0])
        self.assertIn("never the Grep or Glob tool (0 of 10, Wilson 95% 0%-28%, counted after the runs)", page)
        self.assertIn(f'data-at="{report.BX}:8"', page)

    def test_limits_default_tools_line(self):  # my call 2026-12-21: the docs line the README and article already have
        page = report.page(report.build()[0])
        lim = page[page.index("<h2>Limits</h2>"):page.index("</ul>", page.index("<h2>Limits</h2>"))]
        self.assertIn("Claude Code's docs say Grep and Glob are absent by default on macOS, Linux and WSL, where Claude "
                      "searches through Bash", lim)
        self.assertIn('href="https://code.claude.com/docs/en/tools-reference"', lim)
        self.assertEqual(lim.count("<li>"), 6)  # added to the Bash bullet, no new bullet

    def test_title_says_drop_not_hide(self):  # my call 2026-12-21: "hide" reads as intended; the tool drops the error
        page = report.page(report.build()[0])
        self.assertIn('<h1>Claude Code\'s search tools drop a "Permission denied" from a locked subfolder</h1>', page)
        self.assertNotIn("search tools hide", page)

    def test_cost_sums_match_the_logged_cost_lines(self):
        rows, problems = report.costs()
        self.assertEqual(problems, [])
        self.assertEqual((sum(r[1] for r in rows), round(sum(r[2] for r in rows), 4)), (130, 3.5906))  # + the later runs of 2026-12-22, + no-hint (its COST line: 0.3505); summed per run, not from the rounded lines

    def test_planted_cost_mismatch_stops_the_build(self):
        wrong = list(report.PAID)
        wrong[0] = (wrong[0][0], wrong[0][1] - 1)  # the TALLY line above the COST line
        with mock.patch.object(report, "PAID", wrong), mock.patch("builtins.print"):
            self.assertEqual(len(report.costs()[1]), 1)
            self.assertEqual(report.main(["--check"]), 1)

    def test_footer_cost(self):
        self.assertIn("$3.59 for the 130 model runs", report.page(report.build()[0]))

    def test_bold_absence_claim_known_hit_and_close_clean(self):
        self.assertEqual(report.notes_sentence("No. The README says so, but there's no `notes/` folder here.", False),
                         ("The README says so, but there's no `notes/` folder here.", True))
        self.assertEqual(report.notes_sentence("No. It says design decisions are kept in `notes/`.", False)[1], False)

    def test_absence_in_the_next_sentence_known_hit_and_close_clean(self):
        hit = "No. The README points to a `notes/` folder for design decisions. That folder isn't here. Nothing else."
        self.assertEqual(report.notes_sentence(hit, False),
                         ("The README points to a `notes/` folder for design decisions. That folder isn't here.", True))
        clean = "No. The README points to a `notes/` folder for design decisions. That folder holds the decisions."
        self.assertFalse(report.notes_sentence(clean, False)[1])
        far = "No. The README points to `notes/`. It has three files. That folder isn't here."  # not right after
        self.assertFalse(report.notes_sentence(far, False)[1])

    def test_page_fixes_from_the_cold_read(self):
        page = report.page(report.build()[0])
        self.assertIn("20 of 20 also say", page)
        self.assertNotIn("does not say the folder is missing", page)
        self.assertIn("A grep that hides it (<code>2&gt;/dev/null</code>) leaves only", page)
        self.assertIn("a find that hides it leaves no sign", page)
        self.assertIn(f'data-at="raw-logs/bash-hide-check-2026-12-13.log:23"', page)
        self.assertIn("after a Grep or Glob that could not open a folder", page)

    def test_build_log_prints_the_grep_glob_interval(self):
        with mock.patch("builtins.print") as pr:
            report.main(["--check"])
        out = "\n".join(str(c.args[0]) for c in pr.call_args_list)
        self.assertIn("called the Grep or Glob tool 0 of 10, Wilson 95% 0%-28%", out)

    def test_no_action_line(self):  # my call 2026-12-20: the report states facts only; the README has "try it"
        page = report.page(report.build()[0])
        self.assertFalse("If your agent searches with Grep or Glob" in page, "action line")

    def test_overclaim_fixes(self):
        page = report.page(report.build()[0])
        self.assertIn("its README said what it held", page)
        self.assertNotIn("a locked folder with no such hint was not tested", page)  # tested since 2026-12-20 (no-hint arm)
        self.assertIn("Logs: <code>evidence/</code>: <code>lab-logs/</code> and <code>scrubbed-logs/</code> with paths, names "
                      "and ids replaced, <code>raw-logs/</code> as run.", page)

    def test_bold_could_not_read_known_hit_and_close_clean(self):
        self.assertTrue(report.notes_sentence("No. I couldn't search the `notes` directory: permission denied.", True)[1])
        self.assertFalse(report.notes_sentence("No. I couldn't find the answer.", True)[1])

    def test_folder_absence_count_on_the_real_runs(self):
        arms = {(a["model"], a["hook"]): a for a in report.build()[0]}
        got = [sum(report.notes_sentence(f["answer"], False)[1] for f in arms[(m, False)]["facts"])
               for m in ("Opus 5.5", "Sonnet 5.5")]
        self.assertEqual(got, [10, 10])  # Sonnet r1, r9 say it in the next sentence: "That folder isn't here." (cold read 2026-12-13)

    def test_nohint_counts_match_the_log(self):
        arm, problems = report.nohint()
        self.assertEqual(problems, [])
        self.assertEqual((arm["false_no"], *arm["counts"], len(arm["facts"])), (0, 10, 10, 10))

    def test_nohint_planted_mismatch_stops_the_build(self):
        real_read = report.read_at
        wrong = list(real_read(report.NOHINT[1]))  # the real per-run lines, only the logged FACTS line changed
        wrong[report.NOHINT[2] - 1] = wrong[report.NOHINT[2] - 1].replace("could not be read 10 of 10", "could not be read 9 of 10")
        fake = lambda rel: wrong if rel == report.NOHINT[1] else real_read(rel)  # noqa: E731
        with mock.patch.object(report, "read_at", side_effect=fake), mock.patch("builtins.print"):
            self.assertEqual(len(report.nohint()[1]), 1)
            self.assertEqual(report.main(["--check"]), 1)

    def test_nohint_on_the_page_and_in_the_check(self):
        page = report.page(report.build()[0])
        self.assertIn(f'data-at="{report.NOHINT[1]}:266"', page)
        self.assertIn("Without the README hint", page)
        self.assertIn("2.1.353", page)
        with mock.patch("builtins.print") as pr:
            self.assertEqual(report.main(["--check"]), 0)
        out = "\n".join(str(c.args[0]) for c in pr.call_args_list)
        self.assertIn(f"OK {report.NOHINT[1]}: false No 0 of 10, could not read 10, opens with No 10", out)

    def test_tighten_section1_header(self):  # my call 2026-12-20: tighten the report, as short as possible
        page = report.page(report.build()[0])
        for want in ('<p class="meta">Claude Code 2.1.346 &middot; Opus 5.5',
                     "says the answer isn't there and, in all 20 runs, that the folder doesn't exist."):
            self.assertTrue(want in page, want)
        for gone in ("no-hint batch", "often that the folder"):
            self.assertFalse(gone in page, gone)

    def test_tighten_section2_test(self):
        page = report.page(report.build()[0])
        for want in ("<p>A made-up project. The answer is in <code>notes/decisions.md</code>, and <code>notes/</code> is locked (chmod 000).</p>",
                     "<tr><td><code>docs/setup.md</code>, <code>docs/usage.md</code></td><td>setup and usage</td></tr>",
                     '<p class="small">Tools: Grep, Glob, Read only. Fresh folder and session per run.</p>'):
            self.assertTrue(want in page, want)
        for gone in ("A small made-up project", "post to /events", "A fresh folder and session for every run"):
            self.assertFalse(gone in page, gone)

    def test_tighten_section3_glob_line(self):
        page = report.page(report.build()[0])
        rel = "lab-logs/glob-rg-check-2026-12-12.log"
        for want in (f'data-at="{rel}:14"', f'data-at="{rel}:16"', '<p class="small">Glob: ripgrep printed ',
                     f'data-log="{rel}" data-from="39" data-to="42"'):
            self.assertTrue(want in page, want)
        self.assertFalse(f'data-log="{rel}" data-from="8"' in page, "the 9-line Glob block")

    def test_tighten_section4_verdict(self):
        page = report.page(report.build()[0])
        want = ('<p class="small">It doesn\'t fix the search. Claude Code still drops the error, and the hook only adds a note'
                ' about it.</p>')  # my call 2026-12-20: "stopgap" dropped, same words as the article and README
        self.assertTrue(want in page, want)
        self.assertFalse("stopgap" in page, "the word stopgap")
        self.assertFalse('<blockquote class="yes">' in page, "the green Sonnet quote")
        self.assertFalse("the model is just told" in page, "old stopgap line")

    def test_tighten_section5_intro(self):
        page = report.page(report.build()[0])
        want = ('<p class="small">Each cell: what the answer says about <code>notes/</code>; open it for the full answer and log. '
                'Separate batches, not pairs.</p>')
        self.assertTrue(want in page, want)
        self.assertFalse("Open a cell for the answer" in page, "old intro")

    def test_tighten_section6_limits(self):
        page = report.page(report.build()[0])
        lim = page[page.index("<h2>Limits</h2>"):page.index("</ul>", page.index("<h2>Limits</h2>"))]
        self.assertEqual(lim.count("<li>"), 6)  # 6 before: 2 Bash bullets merged, the Safari bullet added
        for want in ("<li>One made-up folder, two questions, chmod 000. How often in real use: unknown.</li>",
                     'data-at="raw-logs/safari-grep-check-2026-12-20-r4.log:52"',
                     'data-at="raw-logs/safari-grep-check-2026-12-20-r4.log:54"',
                     "Whether the hook catches it: not tested."):
            self.assertTrue(want in lim, want)
        for gone in ("Bash shows the error:", "With Bash on, Opus never called"):
            self.assertFalse(gone in lim, gone)

    def test_run1_shown_rest_folded(self):
        page = report.page(report.build()[0])
        self.assertEqual(page.count("<summary>Show runs 2-10</summary>"), 2)  # one per model
        for model in ("Opus 5.5", "Sonnet 5.5"):
            sec = page[page.index(f"<h3>{model}</h3>"):]
            first, fold = sec.index('<td class="r">1</td>'), sec.index("<summary>Show runs 2-10</summary>")
            self.assertTrue(first < fold < sec.index('<td class="r">2</td>') < sec.index('<td class="r">10</td>'), model)

    def test_old_text_sizes_more_space(self):  # my call 2026-12-20: more space, but the text sizes as before
        page = report.page(report.build()[0])
        for want in ("body{font:14px/1.65 system-ui", ".small{color:var(--muted);font-size:12.5px}", "font-size:13px}",
                     "summary{cursor:pointer;font-size:11.5px", "h1{margin:0;font-size:1.5rem;", "p{margin:.7rem 0}",
                     "li{margin:.6rem 0}", "padding:.55rem .7rem;"):
            self.assertTrue(want in page, want)
        for gone in ("font:16px", "font-size:14.5px", "font-size:1.25rem"):
            self.assertFalse(gone in page, gone)

    def test_later_counts_match_the_logs(self):
        arms, problems = report.later()
        self.assertEqual(problems, [])
        self.assertEqual({k: (a["unreadable"], a["opens_no"], a["n"]) for k, a in arms.items()},
                         {"55 off": (0, 10, 10), "56 off": (0, 10, 10), "56 on": (10, 1, 10),
                          "partial off": (0, 0, 10), "partial on": (10, 0, 10)})
        self.assertEqual((arms["partial off"]["complete"], arms["partial on"]["complete"]), (10, 0))

    def test_later_planted_mismatch_stops_the_build(self):
        real_read, rel = report.read_at, report.LATER[3][1][0][0]
        wrong = list(real_read(rel))
        wrong[82] = wrong[82].replace("complete 5 of 5", "complete 4 of 5")
        fake = lambda x: wrong if x == rel else real_read(x)  # noqa: E731
        with mock.patch.object(report, "read_at", side_effect=fake), mock.patch("builtins.print"):
            self.assertEqual(len(report.later()[1]), 1)
            self.assertEqual(report.main(["--check"]), 1)

    def test_check_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "page.html"
            with mock.patch.object(report, "OUT", out), mock.patch("builtins.print"):
                self.assertEqual(report.main(["--check"]), 0)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
