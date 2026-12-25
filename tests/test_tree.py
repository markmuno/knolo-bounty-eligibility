"""Check every reached leaf and exact question order on the shipped queues."""
from copy import deepcopy
from itertools import product
import json
import unittest

from audit import divergence
from cards import ROOT
from compare import assess, questions
from decide import decide, load, strategy


class Tree(unittest.TestCase):
    def test_every_leaf(self):
        for folder in ("cases", "examples"):
            for path in (ROOT / folder).glob("*.json"):
                s = load(path)
                answer = decide(s, expand="tree")
                if "reason" in answer:
                    self.assertNotIn("plan", answer)
                    continue
                tree = answer["plan"].pop("tree")
                self.assertEqual(answer, decide(s))
                _, _, names, worlds = assess(s)
                self.assertIsNone(divergence(tree, questions(names, worlds, whole=True)))
                depth = 0
                for values, why in worlds.items():
                    remaining, node = dict(zip(names, values)), tree
                    while isinstance(node, list):
                        q, fail, success = node
                        node = success if remaining.pop(q) == "pass" else fail
                    self.assertEqual(node, "FITS" if why == "fits" else "BLOCKED")
                    depth = max(depth, len(names) - len(remaining))
                self.assertEqual(depth, answer["plan"]["worst_case_lookups"])

    def test_maximum_binary_tree(self):
        # Parity forces every question on every branch. It tests the planner
        # and serializer directly without claiming parity is a queue policy.
        names = tuple("q" + str(i) + "a" * 29 for i in range(10))
        truth = [bin(i).count("1") % 2 == 1 for i in range(1024)]
        worlds = {v: "fits" if sum(v) % 2 else "full" for v in product((0, 1), repeat=10)}
        tree = strategy(truth, names, expand="tree")[0]["tree"]
        self.assertIsNone(divergence(tree, questions(names, worlds, whole=True)))
        encoded = json.dumps(tree, separators=(",", ":")).encode()
        self.assertLess(len(encoded) + 1, 131072)
        self.assertEqual(encoded.count(b'"FITS"'), 512)

    def test_each_branch_and_leaf_is_required(self):
        tree = decide(load(ROOT / "examples/four.json"), expand="tree")["plan"]["tree"]
        for wrong in (None, True, 1, [], [None], tree[:2], tree + ["FITS"], "BLOCKED"):
            self.assertEqual(divergence(wrong, tree), {"path": [], "expected_question": "q1"})
        stale = deepcopy(tree)
        stale[1][1][2] = "FITS"
        self.assertEqual(divergence(stale, tree), dict(
            path=["q1=fail", "q2=fail", "q3=pass"], expected_decision="BLOCKED"))

    def test_noncanonical_choice_refused_even_in_a_tie(self):
        tree = decide(load(ROOT / "examples/four.json"), expand="tree")["plan"]["tree"]
        self.assertEqual(divergence(["q2", *tree[1:]], tree)["expected_question"], "q1")
