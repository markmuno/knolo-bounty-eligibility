"""Fast unit checks. The real MCP handoff exercise runs in handoff_test.py."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from audit import IMAGE, POLICY, checked_file, document, inspect_claim
from cards import ROOT, sha
from compare import assess
from decide import load
from knolo import read

E = ROOT / "evidence"


class Audit(unittest.TestCase):
    def setUp(self):
        self.claim = read(E / "decisions.json")["second-first"]
        self.expected, self.prices, _, _ = assess(load(ROOT / "cases/second-first.json"))
        names = ["round-cap", "clock-check", "entry-rights", "snapshot", "work-left", "ask-next"]
        index = read(E / "index.json")
        self.expected.update(pin=read(E / "pin.json"), cards={k: index[k] for k in names})

    def check(self):
        return inspect_claim(self.claim, self.expected, self.prices)

    def test_trust_anchors(self):
        self.assertEqual(sha((E / "skills.v5").read_bytes()), IMAGE)
        self.assertEqual(sha((E / "policy.json").read_bytes()), POLICY)
        self.assertEqual(self.check()["status"], "accepted")

    def test_wrong_first_question_with_optimistic_depth(self):
        self.claim["plan"]["check"] = "q1"
        r = self.check()
        self.assertEqual((r["field"], r["first"], r["costs"]["q1"]), ("plan", "q2", 3))

    def test_both_branches_checked(self):
        for branch in ("pass", "fail"):
            c = deepcopy(self.claim)
            c["plan"][branch]["check"] = "q2"
            self.assertEqual(inspect_claim(c, self.expected, self.prices)["field"], "plan")

    def test_false_matches_from_python_equality(self):
        self.claim["version"] = True
        self.assertEqual(self.check()["field"], "version")
        self.claim["version"] = 1.0
        self.assertEqual(self.check()["field"], "version")

    def test_forged_trace(self):
        self.claim["witnesses"][0]["steps"][1]["left"] = 999
        self.assertEqual(self.check()["field"], "witnesses")

    def test_missing_card(self):
        self.claim["cards"].pop("snapshot")
        self.assertEqual(self.check()["field"], "cards")

    def test_wrong_counts(self):
        self.claim["outcomes"].update(fits=5, full=3)
        self.assertEqual(self.check()["field"], "outcomes")

    def test_unexpected_command_field(self):
        self.claim["op"] = "submit"
        self.assertEqual(self.check()["error"], "fields")

    def test_duplicate_and_oversize(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "message.json"
            path.write_text('{"plan":{"check":"q1","check":"q2"}}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                document(path)
            with self.assertRaisesRegex(ValueError, "oversized"):
                checked_file(path, 5)
