"""Cross-check against feasible subsets, not a second copy of the queue algorithm."""
from itertools import product
import unittest

from decide import solve, strategy


def target_wins(entries, profile, slots):
    # Enumerate all subsets in descending priority order. A 1 for an earlier
    # claim outranks any pattern of later wins. Stop at the first feasible vector.
    for bits in product((True, False), repeat=len(entries)):
        chosen = [entry for entry, included in zip(entries, bits) if included]
        if not all(ok for _, _, ok in chosen):
            continue
        if any(sum(t == track for _, t, _ in chosen) > cap for track, cap in slots.items()):
            continue
        identities = [e if profile == "round" else (e, t) for e, t, _ in chosen]
        if len(identities) == len(set(identities)):
            return bits[-1]
    raise AssertionError("the empty subset is feasible")


def independent_depth(table):
    """Shortest decision tree by directly splitting rows of a small truth table."""
    if len(set(table.values())) == 1:
        return 0, -1
    costs = []
    for j in range(3):
        children = [{k: v for k, v in table.items() if k[j] == val} for val in (0, 1)]
        if all(children):
            costs.append((1 + max(independent_depth(x)[0] for x in children), j))
    return min(costs)


class Exhaustive(unittest.TestCase):
    def test_priority_subsets(self):
        claim_types = list(product(("ari", "bo"), ("red", "blue"), ("pass", "fail", "pending")))
        cases = assignments = 0
        for n in range(4):
            for history in product(claim_types, repeat=n):
                rows = [dict(id=f"q{i}", entrant=e, track=t, review=r)
                        for i, (e, t, r) in enumerate(history)]
                options = [(True, False) if r == "pending" else (r == "pass",) for _, _, r in history]
                for profile, capacities in product(("round", "track"), ((1, 1), (0, 1), (1, 2))):
                    slots = dict(zip(("red", "blue"), capacities))
                    s = dict(slots=slots, target=dict(entrant="bo", track="blue"))
                    key = ("entrant",) if profile == "round" else ("entrant", "track")
                    result = solve(s, rows, key)
                    expected = []
                    table = {}
                    for reviews in product(*options):
                        entries = [(e, t, ok) for (e, t, _), ok in zip(history, reviews)]
                        expected.append(target_wins(entries + [("bo", "blue", True)], profile, slots))
                        unknowns = tuple(ok for (_, _, r), ok in zip(history, reviews) if r == "pending")
                        table[unknowns + (False,) * (3 - len(unknowns))] = expected[-1]
                    depth, first = independent_depth(table)
                    self.assertEqual(result["plan"]["worst_case_lookups"], depth)
                    if depth:
                        pending = [r["id"] for r in rows if r["review"] == "pending"]
                        self.assertEqual(result["plan"]["check"], pending[first])
                    self.assertEqual(result["scenarios"], len(expected))
                    self.assertEqual(result["outcomes"].get("fits", 0), sum(expected))
                    decision = "FITS" if all(expected) else "DEPENDS" if any(expected) else "BLOCKED"
                    self.assertEqual(result["decision"], decision)
                    if decision == "DEPENDS":
                        a, b = result["witnesses"]
                        changes = [k for k, v in a["reviews"].items() if b["reviews"][k] != v]
                        self.assertEqual(changes, [result["plan"]["check"]])
                        self.assertNotEqual(a["outcome"] == "fits", b["outcome"] == "fits")
                    cases += 1
                    assignments += len(expected)
        self.assertEqual((cases, assignments), (11310, 26214))

    def test_every_boolean_function_of_three_reviews(self):
        for values in product((False, True), repeat=8):
            table = {tuple((i >> j) & 1 for j in range(3)): v for i, v in enumerate(values)}
            plan, index = strategy(values, ["a", "b", "c"])
            self.assertEqual((plan["worst_case_lookups"], index), independent_depth(table))
