"""Regression checks for the independent receiver and the nontrivial lookup choice."""
from copy import deepcopy
from itertools import product
import unittest
from unittest.mock import patch

from cards import ROOT, QUESTIONS, allocation_key, card_text
from decide import decide, load, what_if
from knolo import read
from test_oracle import target_wins
from verify import attach, bind, EVIDENCE


class Receiver(unittest.TestCase):
    def test_seven_rows_need_two_checks_if_the_second_comes_first(self):
        s = load(ROOT / "cases/second-first.json")
        answer = decide(s)
        self.assertEqual(answer["outcomes"], {"fits": 4, "full": 4})
        self.assertEqual(answer["plan"], {"check": "q2", "worst_case_lookups": 2,
                                          "pass": {"check": "q3", "remaining": 1},
                                          "fail": {"check": "q1", "remaining": 1}})
        for a, b, c in product((False, True), repeat=3):
            fixed = dict(zip(("q1", "q2", "q3"), (a, b, c)))
            entries = [(r["entrant"], r["track"], fixed.get(r["id"], r["review"] == "pass"))
                       for r in s["queue"]]
            expected = (not c) if b else a
            self.assertEqual(target_wins(entries + [("bo", "blue", True)], "round", s["slots"]),
                             expected)
            trial = what_if(s, [k + ("=pass" if v else "=fail") for k, v in fixed.items()])
            self.assertEqual(trial["decision"], "FITS" if expected else "BLOCKED")
        for q, expected in (("q1", 3), ("q2", 2), ("q3", 3)):
            depth = 1 + max(what_if(s, [q + "=" + v])["plan"]["worst_case_lookups"]
                            for v in ("pass", "fail"))
            self.assertEqual(depth, expected)

    def test_receiver_never_reads_source(self):
        chunks = {name: card_text(name) for name in QUESTIONS}
        cases = [load(p) for p in (ROOT / "cases").glob("*.json")]
        expected = [decide(s) for s in cases]
        with patch("cards.source", side_effect=AssertionError("publisher file read")):
            self.assertEqual([decide(s, chunks.__getitem__) for s in cases], expected)

    def test_unknown_or_missing_rule(self):
        card = card_text("round-cap")
        with self.assertRaisesRegex(ValueError, "unsupported rule"):
            allocation_key("round", card.replace('["entrant"]', '["team"]'))
        with self.assertRaisesRegex(ValueError, "exactly one rule"):
            allocation_key("round", card[:-1])

    def test_envelope_checks_do_not_require_cli(self):
        bundle = read(EVIDENCE / "receipts/round-cap.bundle.json")
        entry = read(EVIDENCE / "index.json")["round-cap"]
        query = bundle["receipt"]["queryResult"]
        search = dict(planRoot=query["planRoot"], resultRoot=query["resultRoot"], match="all")
        obj = dict(objectId=entry["object_id"], start=0, end=len(card_text("round-cap").encode()))
        pin = read(EVIDENCE / "pin.json")
        for path, value in (("pack.stateRoot", "wrong"), ("redacted", {"fields": ["hits"]}),
                            ("receipt.authorization.decision", "deny"),
                            ("receipt.authorization.deniedHits", [obj]),
                            ("receipt.authorization.principal", "other")):
            copy = deepcopy(bundle)
            node = copy
            *parents, field = path.split(".")
            for parent in parents:
                node = node[parent]
            node[field] = value
            with self.assertRaises(ValueError):
                bind("round-cap", copy, (search, obj), pin)

    def test_decision_carries_exact_pin_and_receipts(self):
        pin = read(EVIDENCE / "pin.json")
        index = read(EVIDENCE / "index.json")
        for name, saved in read(EVIDENCE / "decisions.json").items():
            result = decide(load(ROOT / "cases" / (name + ".json")))
            self.assertEqual(attach(result, pin, index), saved)
            self.assertEqual(saved["pin"], pin)
            for card, evidence in saved["cards"].items():
                self.assertEqual(evidence, index[card])
