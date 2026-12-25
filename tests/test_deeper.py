"""When the opening questions are identical, the allocation traces still matter."""
from copy import deepcopy
from itertools import product
import unittest

from cards import ROOT
from compare import assess, compare
from decide import decide, load
from test_oracle import target_wins


class Deeper(unittest.TestCase):
    def test_plan_and_counts_agree_while_four_answers_flip(self):
        old = load(ROOT / "cases/second-first.json")
        new = deepcopy(old)
        new["queue"][2]["track"] = "red"
        new["queue"][5]["entrant"] = "dev"
        a, b = (assess(x)[0] for x in (old, new))
        self.assertEqual(a["outcomes"], b["outcomes"])
        self.assertEqual(a["plan"], b["plan"])
        self.assertNotEqual(a["witnesses"], b["witnesses"])
        self.assertEqual(len(compare(old, new)["flips"]), 4)

    def test_opposite_priority_ties_and_target_repeat(self):
        # Vary the identity, destination and result of the last prior claim.
        # Compare the consumer with a subset oracle, across both cap scopes.
        template = load(ROOT / "cases/both-extremes-lie.json")
        count = 0
        for owner, track, review, scope, blue in product(
                ("ari","bo","dev"), ("red","blue"), ("pass","fail","pending"),
                ("round","track"), (0,1,2)):
            s = deepcopy(template)
            s.update(profile=scope, ahead=3)
            s["slots"]["blue"] = blue
            s["queue"].append(dict(s["queue"][0], id="last", position=3, entrant=owner,
                                   track=track, review=review))
            audit, _, ids, worlds = assess(s)
            answer = decide(s)
            answer.pop("cards")
            self.assertEqual(answer, audit)
            for values, outcome in worlds.items():
                facts = dict(zip(ids, values))
                claims = [(r["entrant"], r["track"], facts.get(r["id"], r["review"]) == "pass")
                          for r in s["queue"]]
                self.assertEqual(outcome == "fits", target_wins(claims + [("bo","blue",True)],
                                                              scope, s["slots"]))
                count += 1
        self.assertEqual(count, 576)
