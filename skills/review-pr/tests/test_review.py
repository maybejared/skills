import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["REVIEW_PR_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gates  # noqa: E402
import review  # noqa: E402

BUG, CTRL = "p.T.bug", "p.T.control"
PR_TEXT = "Quote postage\n\nThe quote always includes VAT for EU addresses."


def run(**cases):
    return {"built": True, "cases": {k.replace("_", "."): v for k, v in cases.items()}}


def runs(bug=None, control=None, built=True):
    cases = {k: v for k, v in ((BUG, bug), (CTRL, control)) if v}
    return [{"built": built, "cases": cases}] * 2


NO_BUILD = [{"built": False, "cases": {}}] * 2


class ProofRule(unittest.TestCase):
    def check(self, kind, head, base, control=CTRL, promise=""):
        return gates.proof_rule(kind, head, base, BUG, control, promise, PR_TEXT)[0]

    def test_regression_needs_fail_on_head_and_pass_on_base(self):
        self.assertTrue(self.check("regression", runs("fail"), runs("pass"), control=""))
        self.assertFalse(self.check("regression", runs("fail"), runs("fail"), control=""))
        self.assertFalse(self.check("regression", runs("pass"), runs("pass"), control=""))

    def test_runs_must_agree(self):
        flaky = [{"built": True, "cases": {BUG: "fail"}}, {"built": True, "cases": {BUG: "pass"}}]
        self.assertFalse(self.check("regression", flaky, runs("pass"), control=""))

    def test_skip_or_missing_never_proves(self):
        self.assertFalse(self.check("regression", runs("skip"), runs("pass"), control=""))
        self.assertFalse(self.check("regression", runs(), runs("pass"), control=""))
        self.assertFalse(self.check("regression", NO_BUILD, runs("pass"), control=""))

    def test_new_code_accepts_control_failing_or_not_building_on_base(self):
        self.assertTrue(self.check("new_code", runs("fail", "pass"), NO_BUILD))
        self.assertTrue(self.check("new_code", runs("fail", "pass"), runs("fail", "fail")))
        self.assertFalse(self.check("new_code", runs("fail", "pass"), runs("pass", "pass")))
        self.assertFalse(self.check("new_code", runs("fail", "fail"), NO_BUILD))
        self.assertFalse(self.check("new_code", runs("fail"), NO_BUILD, control=""))

    def test_promise_must_quote_the_pr(self):
        quote = "The quote always includes VAT for EU addresses."
        self.assertTrue(self.check("promise", runs("fail", "pass"), NO_BUILD, promise=quote))
        self.assertFalse(self.check("promise", runs("fail", "pass"), NO_BUILD, promise="always includes VAT"))
        self.assertFalse(self.check("promise", runs("fail", "pass"), NO_BUILD, promise="The quote never includes VAT for EU."))
        self.assertFalse(self.check("promise", runs("fail", "pass"), runs("pass", "pass"), promise=quote))


class FixRule(unittest.TestCase):
    before = {"built": True, "cases": {"a.A.x": "pass", "a.A.y": "fail", "p.T.bug": "fail"}}
    good_after = {"built": True, "cases": {"a.A.x": "pass", "a.A.y": "fail", "p.T.bug": "pass"}}

    def check(self, proof, after, changed, protected=("tests/*",)):
        return gates.fix_rule(proof, BUG, "", after, self.before, changed, list(protected), "p.T")[0]

    def test_good_fix_stands(self):
        self.assertTrue(self.check(run(p_T_bug="pass"), self.good_after, ["src/a.kt"]))

    def test_proof_must_pass(self):
        self.assertFalse(self.check(run(p_T_bug="fail"), self.good_after, ["src/a.kt"]))

    def test_no_new_suite_failures_or_lost_passes(self):
        broke = {"built": True, "cases": {"a.A.x": "fail", "a.A.y": "fail"}}
        self.assertFalse(self.check(run(p_T_bug="pass"), broke, ["src/a.kt"]))
        lost = {"built": True, "cases": {"a.A.y": "fail"}}
        self.assertFalse(self.check(run(p_T_bug="pass"), lost, ["src/a.kt"]))
        self.assertFalse(self.check(run(p_T_bug="pass"), {"built": False, "cases": {}}, ["src/a.kt"]))

    def test_protected_and_empty_patches_fail(self):
        self.assertFalse(self.check(run(p_T_bug="pass"), self.good_after, ["tests/a.kt"]))
        self.assertFalse(self.check(run(p_T_bug="pass"), self.good_after, []))


class Results(unittest.TestCase):
    def test_parses_junit_xml(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "TEST-x.xml").write_text(
                '<testsuite><testcase classname="p.T" name="bug()"><failure message="boom"/></testcase>'
                '<testcase classname="p.T" name="ok()"/>'
                '<testcase classname="p.T" name="off()"><skipped/></testcase></testsuite>')
            cases, messages = review.parse_results(Path(d), "*.xml")
        self.assertEqual(cases, {"p.T.bug": "fail", "p.T.ok": "pass", "p.T.off": "skip"})
        self.assertEqual(messages, {"p.T.bug": "boom"})


class Citations(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        (root / "AGENTS.md").write_text("Iterate with collection operations: forEach, map.\n")
        (root / "a.kt").write_text("val x = items.map { it.name }\n")
        (root / "b.kt").write_text("val y = items.map { it.name }\n")
        self.root = root

    def tearDown(self):
        self.dir.cleanup()

    def why(self, axis, citations, file="c.kt"):
        finding = {"axis": axis, "file": file, "citations": [dict(path=p, quote=q) for p, q in citations]}
        return review.cited(finding, self.root, PR_TEXT, ["c.kt"], ["AGENTS.md"])

    def test_doc_quote_stands(self):
        self.assertIsNone(self.why("standards", [("AGENTS.md", "Iterate with   collection operations")]))

    def test_invented_quote_is_dropped(self):
        self.assertIsNotNone(self.why("standards", [("AGENTS.md", "Never use for loops anywhere")]))

    def test_code_pattern_needs_two_files(self):
        self.assertIsNotNone(self.why("standards", [("a.kt", "items.map { it.name }")]))
        self.assertIsNone(self.why("standards", [("a.kt", "items.map { it.name }"), ("b.kt", "items.map { it.name }")]))

    def test_spec_needs_pr_quote(self):
        self.assertIsNone(self.why("spec", [("PR", "always includes VAT for EU")]))
        self.assertIsNotNone(self.why("spec", [("AGENTS.md", "Iterate with collection operations")]))

    def test_finding_must_sit_in_a_changed_file(self):
        self.assertIsNotNone(self.why("standards", [("AGENTS.md", "Iterate with collection operations")], file="z.kt"))


class Overrides(unittest.TestCase):
    def test_repo_files_win_and_global_fills_gaps(self):
        with tempfile.TemporaryDirectory() as d:
            local = Path(d) / ".agents" / "review"
            (local / "stages").mkdir(parents=True)
            (local / "stages" / "find.md").write_text("repo find")
            (local / "adapter.json").write_text(json.dumps({"suites": []}))
            (local / "gates.py").write_text("def proof_rule(*a):\n    return True, 'repo'\n")
            sources = review.Sources(Path(d), "nobody-nothing")
            self.assertEqual(sources.stage("find"), "repo find")
            self.assertIn("You prove one finding", sources.stage("prove"))
            self.assertEqual(sources.adapter(), {"suites": []})
            loaded = sources.gates()
            self.assertEqual(loaded.proof_rule(), (True, "repo"))
            self.assertIs(loaded.fix_rule, gates.fix_rule)
            self.assertTrue(sources.used["stage prove"].startswith(str(review.SKILL)))

    def test_unapproved_cached_adapter_stops_the_run(self):
        cached = review.HOME / "repos" / "test-unapproved.json"
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps({"approved": False}))
        try:
            with tempfile.TemporaryDirectory() as d, self.assertRaises(SystemExit):
                review.Sources(Path(d), "test-unapproved").adapter()
        finally:
            cached.unlink()


class DiffLines(unittest.TestCase):
    def test_right_side_lines(self):
        diff = ("diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1,2 +1,3 @@\n a\n-b\n+c\n+d\n"
                "diff --git a/y b/y\n--- a/y\n+++ b/y\n@@ -5 +5 @@\n-q\n+r\n")
        self.assertEqual(review.right_lines(diff), {"x": {1, 2, 3}, "y": {5}})


class ContractCheck(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.head = Path(self.dir.name)
        tests = self.head / "src" / "test"
        tests.mkdir(parents=True)
        (tests / "ProposalCompilerTest.kt").write_text("assertFailsWith<IllegalArgumentException> { compile() }\n")
        (tests / "RouterTest.kt").write_text("val c = ProposalCompiler()\n")
        (tests / "OtherTest.kt").write_text("unrelated\n")

    def tearDown(self):
        self.dir.cleanup()

    def test_related_tests_match_name_then_mentions(self):
        related = review.related_tests(self.head, "src/test", "src/main/ProposalCompiler.kt")
        self.assertEqual(related, ["src/test/ProposalCompilerTest.kt", "src/test/RouterTest.kt"])

    def test_contract_needs_a_verified_quote_when_related_tests_exist(self):
        related = ["src/test/ProposalCompilerTest.kt"]
        cite = lambda q: {"contract_check": [{"test_file": related[0], "quote": q, "why": "x"}]}
        self.assertTrue(review.contract_checked(cite("assertFailsWith<IllegalArgumentException>"), related, self.head)[0])
        self.assertFalse(review.contract_checked(cite("assertEquals(expected, actual)"), related, self.head)[0])
        self.assertFalse(review.contract_checked({"contract_check": []}, related, self.head)[0])
        self.assertTrue(review.contract_checked({"contract_check": []}, [], self.head)[0])


class Rendering(unittest.TestCase):
    finding = {
        "ref": "F1", "status": "proven", "headline": "h", "file": "a.kt", "line": 3, "evidence": "e",
        "why": "fails on head, passes on base", "proof": {"kind": "regression"}, "proof_source": "test",
        "runs": [{"tree": "head", "cmd": "t", "exit": 1, "built": True, "seconds": 1,
                  "counts": {"pass": 0, "fail": 1, "skip": 0}, "tests": {"p.T.bug": "fail"}}],
        "contract": {"checked": False, "note": "1 related test(s) exist; none cited", "related": ["x"], "cites": []},
        "fix": {"stands": True, "why": "suite holds", "patch": "+x", "summary": "s", "what_changed": "w",
                "not_checked": "Nothing was compiled or run",
                "runs": [{"tree": "fix", "cmd": "suite", "exit": 0, "built": True, "seconds": 1,
                          "counts": {"pass": 9, "fail": 0, "skip": 0}, "tests": {}}]},
    }

    def test_harness_runs_lead_and_agent_notes_are_marked_unverified(self):
        text = review.bug_detail(self.finding)
        self.assertIn("1. head: `t` exit 1: bug fail", text)
        self.assertIn("1. fix: `suite` exit 0: 9 pass, 0 fail, 0 skip", text)
        self.assertLess(text.index("Harness runs"), text.index("Fixing agent's notes (unverified)"))
        self.assertLess(text.index("Fixing agent's notes (unverified)"), text.index("Nothing was compiled or run"))

    def test_unchecked_contract_shows_in_the_status(self):
        self.assertEqual(review.status_label(self.finding), "proven, contract unchecked")


if __name__ == "__main__":
    unittest.main()
