"""Independent reference and review alignment checks."""
from itertools import product
import unittest
from unittest.mock import patch

from cards import ROOT
from compare import assess, compare, questions
from decide import decide, load, strategy


def pair():
    return load(ROOT / "cases/second-first.json"), load(ROOT / "examples/corrected.json")


class Contrast(unittest.TestCase):
    def test_counterexample(self):
        a, b = pair()
        self.assertEqual(a["revision"], b["revision"])
        a["queue"][4]["track"] = "red"
        self.assertEqual(a, b)
        diff = compare(*pair())
        self.assertEqual(diff["before"]["costs"], dict(q1=3, q2=2, q3=3))
        self.assertEqual(diff["after"]["costs"], dict(q1=2, q2=3, q3=3))
        self.assertEqual(diff["before"]["fits"], diff["after"]["fits"])
        self.assertEqual(diff["flips"], [
            dict(reviews=dict(q1="fail", q2="pass", q3="pass"), before="full", after="fits"),
            dict(reviews=dict(q1="pass", q2="fail", q3="pass"), before="fits", after="full")])

    def test_all_boolean_tables_through_three_questions(self):
        for n in range(4):
            ids = tuple("abc"[:n])
            for truth in product((False, True), repeat=2 ** n):
                worlds = {tuple((i >> j) & 1 for j in range(n)): "fits" if yes else "full"
                          for i, yes in enumerate(truth)}
                refs = dict(sorted(worlds.items()))
                self.assertEqual(questions(ids, refs)[0], strategy(truth, ids)[0])

    def test_all_examples_and_refusals(self):
        for path in list((ROOT / "cases").glob("*.json")) + [ROOT / "examples/corrected.json"]:
            s = load(path)
            expected = decide(s)
            expected.pop("cards")
            if "reason" in expected:
                with self.assertRaisesRegex(ValueError, expected["reason"]):
                    assess(s)
            else:
                self.assertEqual(assess(s)[0], expected, path.name)

    def test_does_not_invoke_producer(self):
        with patch("decide.strategy", side_effect=AssertionError), patch("decide.replay", side_effect=AssertionError):
            self.assertEqual(len(compare(*pair())["flips"]), 2)

    def test_physical_row_order_ignored(self):
        a, b = pair()
        b["queue"].reverse()
        self.assertEqual(compare(a, b), compare(*pair()))

    def test_alignment_uses_ids_even_when_priority_changes(self):
        a, b = pair()
        b["queue"][0]["position"], b["queue"][1]["position"] = 2, 1
        self.assertEqual(compare(a, b)["flips"], compare(*pair())["flips"])

    def test_changed_pending_identity_and_target_refused(self):
        for field in ("id", "entrant", "track", "review"):
            a, b = pair()
            b["queue"][0][field] = {"track": "green", "review": "pass"}.get(field, "someone")
            with self.assertRaisesRegex(ValueError, "unmatched"):
                compare(a, b)
        a, b = pair()
        b["target"]["entrant"] = "someone"
        with self.assertRaisesRegex(ValueError, "target"):
            compare(a, b)

    def test_ten_pending_and_256_rows(self):
        a, b = pair()
        rows = [dict(a["queue"][0], id=f"r{i}", position=i, entrant=f"e{i}", track="blue",
                     review="pending" if i <= 10 else "fail") for i in range(1, 257)]
        a.update(ahead=256, queue=rows)
        result, costs, _, _ = assess(a)
        self.assertEqual(result["scenarios"], 1024)
        self.assertEqual(costs, {f"r{i}": 10 for i in range(1, 11)})
        self.assertEqual(result["outcomes"]["fits"], 1)

    def test_no_pending_flip(self):
        s = load(ROOT / "cases/round.json")
        t = dict(s, slots={"blue": 0, "red": 1})
        self.assertEqual(compare(s, t)["flips"], [dict(reviews={}, before="fits", after="full")])
