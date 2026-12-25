"""Cross-check the visual explanation using only the synthetic queue and subsets."""
from html.parser import HTMLParser
from itertools import product
import unittest

from cards import ROOT
from compare import assess
from decide import load
from test_oracle import target_wins
from worksheet import OUT, generate


class Worksheet(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.links = [], []
        self.cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr" and "class" in dict(attrs):
            self.rows.append([dict(attrs)["class"]])
        if tag == "td":
            self.cell = True
        if tag == "a":
            self.links.append(dict(attrs)["href"])
        if tag in ("script", "iframe", "object", "embed", "img", "link"):
            raise AssertionError(tag)

    def handle_endtag(self, tag):
        if tag == "td":
            self.cell = False

    def handle_data(self, text):
        if self.cell:
            self.rows[-1].append(text)


def outcomes(s):
    values = {}
    for combination in product(("fail", "pass"), repeat=3):
        reviews = dict(zip(("q1", "q2", "q3"), combination))
        claims = [(r["entrant"], r["track"], reviews.get(r["id"], r["review"]) == "pass")
                  for r in s["queue"]]
        claims.append((s["target"]["entrant"], s["target"]["track"], True))
        values[combination] = target_wins(claims, s["profile"], s["slots"])
    return values


class ReviewSheet(unittest.TestCase):
    def setUp(self):
        self.queues = [load(ROOT / path) for path in ("cases/second-first.json", "examples/corrected.json")]

    def test_every_cell_against_priority_subsets(self):
        self.assertEqual(OUT.read_bytes(), generate().encode())
        parsed = Worksheet()
        parsed.feed(generate())
        self.assertTrue(all((ROOT / href).is_file() for href in parsed.links))
        a, b = map(outcomes, self.queues)
        expected = [["flip" if a[v] != b[v] else "same", *[x.title() for x in v],
                     "Yes" if a[v] else "No", "Yes" if b[v] else "No"] for v in a]
        self.assertEqual(parsed.rows, expected)

    def test_all_six_costs_by_two_lookup_policies(self):
        # Fix the opening question. Enumerate every pair of follow-up
        # questions, one after fail and one after pass. If any pair has
        # uniform leaves then two lookups suffice. Three always suffice.
        for s in self.queues:
            oracle, prices = outcomes(s), assess(s)[1]
            for first in range(3):
                rest = [i for i in range(3) if i != first]
                self.assertEqual({(x[first], y) for x, y in oracle.items()},
                                 set(product(("fail", "pass"), (False, True))))
                for no, yes in product(rest, repeat=2):
                    bins = {}
                    for x, result in oracle.items():
                        second = yes if x[first] == "pass" else no
                        bins.setdefault((x[first], x[second]), set()).add(result)
                    if all(len(values) == 1 for values in bins.values()):
                        bound = 2
                        break
                else:
                    bound = 3
                self.assertEqual(bound, prices[f"q{first + 1}"])
