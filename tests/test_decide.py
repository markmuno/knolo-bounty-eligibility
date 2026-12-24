from copy import deepcopy
import json
import subprocess
import sys
import unittest

from cards import ROOT, allocation_key, card_text
from decide import decide, load, unique, what_if


def example(name="round"):
    return load(ROOT / "cases" / (name + ".json"))


def answer(name="round", **changes):
    return decide(dict(example(name), **changes))


class Decisions(unittest.TestCase):
    def test_all_examples_and_permutations(self):
        expected = {
            "already-won": "BLOCKED", "both-extremes-lie": "DEPENDS",
            "clock-conflict": "CHECK", "empty": "FITS", "incomplete": "CHECK",
            "mixed-blockers": "BLOCKED", "one-question": "DEPENDS", "pass-no-slot": "FITS",
            "ranked": "UNSUPPORTED", "red-full": "BLOCKED", "round": "FITS",
            "same-track-repeat": "FITS", "terms": "CHECK", "track": "BLOCKED",
            "unknown-hour": "CHECK", "second-first": "DEPENDS",
        }
        self.assertEqual(set(expected), {p.stem for p in (ROOT / "cases").glob("*.json")})
        for name, expected_decision in expected.items():
            with self.subTest(name=name):
                data = example(name)
                normal = decide(data)
                self.assertEqual(normal["decision"], expected_decision)
                data["queue"].reverse()
                self.assertEqual(normal, decide(data))

    def test_single_fact_switch(self):
        self.assertEqual(dict(example(), profile="track"), example("track"))
        self.assertEqual(answer()["witnesses"][0]["remaining"]["blue"], 1)
        self.assertEqual(answer("track")["witnesses"][0]["remaining"]["blue"], 0)

    def test_counterexample_to_both_extremes(self):
        result = answer("both-extremes-lie")
        self.assertEqual(result["outcomes"], {"fits": 3, "full": 1})
        self.assertEqual(result["plan"], {"check": "q1", "worst_case_lookups": 2,
                                         "pass": {"decision": "FITS"},
                                         "fail": {"check": "q2", "remaining": 1}})
        a, b = result["witnesses"]
        self.assertEqual(a["reviews"], {"q1": "fail", "q2": "pass"})
        self.assertEqual((a["outcome"], b["outcome"]), ("full", "fits"))

    def test_only_decisive_review(self):
        self.assertEqual(answer("one-question")["plan"],
                         {"check": "q2", "worst_case_lookups": 1,
                          "pass": {"decision": "FITS"}, "fail": {"decision": "BLOCKED"}})

    def test_can_be_blocked_for_different_reasons(self):
        r = answer("mixed-blockers")
        self.assertEqual(r["outcomes"], {"repeat": 1, "full": 1})
        self.assertEqual(r["plan"], {"worst_case_lookups": 0})
        self.assertEqual({x["prior_win"] for x in r["witnesses"]}, {None, "q1"})

    def test_invariant_despite_pending(self):
        self.assertEqual(answer("pass-no-slot")["outcomes"], {"fits": 2})
        self.assertEqual(answer("empty", slots={"blue": 0})["decision"], "BLOCKED")

    def test_what_if_is_explicit_and_does_not_edit(self):
        data = example("both-extremes-lie")
        before = deepcopy(data)
        trial = what_if(data, ["q1=fail", "q2=pass"])
        self.assertEqual(trial["decision"], "BLOCKED")
        self.assertEqual(trial["hypothetical"], {"q1": "fail", "q2": "pass"})
        self.assertEqual(decide(data)["input_sha256"], trial["original_input_sha256"])
        self.assertNotEqual(trial["input_sha256"], trial["original_input_sha256"])
        self.assertEqual(data, before)
        for bad in ([], ["q1=no"], ["q1=pass", "q1=pass"], ["q3=pass"], ["q1"]):
            with self.assertRaises(ValueError):
                what_if(data, bad)
        with self.assertRaises(ValueError):
            what_if(example("round"), ["q1=fail"])

    def test_time_boundaries(self):
        now = example()["as_of"]
        self.assertEqual(answer(opens=now)["decision"], "FITS")
        self.assertEqual(answer(captured=now)["decision"], "FITS")
        self.assertEqual(answer(expires=now)["reason"], "refresh-snapshot")
        self.assertEqual(answer(captured="2030-06-02T09:00:01Z")["reason"], "refresh-snapshot")
        self.assertEqual(answer("clock-conflict", intake="closed")["decision"], "CLOSED")
        self.assertEqual(answer(opens="2030-06-02T09:00:01Z", intake="closed")["decision"], "WAIT")
        self.assertEqual(answer(intake="closed")["reason"], "intake-conflict")
        self.assertEqual(answer(intake="unknown")["decision"], "CHECK")

    def test_explicit_no_precedes_unknown(self):
        for key in ("entrant", "method", "terms"):
            values = dict.fromkeys(example()["rights"], "unknown")
            values[key] = "no"
            result = answer(rights=values)
            self.assertEqual((result["decision"], result["reason"]), ("INELIGIBLE", key + "-no"))
            self.assertNotIn("witnesses", result)
        self.assertEqual(answer(profile="unknown")["reason"], "confirm-cap-scope")

    def test_untrustworthy_prefix(self):
        for changed, reason in ((dict(position=1), "position-gap-or-tie"),
                                (dict(position=3), "position-gap-or-tie"),
                                (dict(revision="v8"), "mixed-revisions"),
                                (dict(id="q1"), "duplicate-claim")):
            rows = example()["queue"]
            rows[1].update(changed)
            self.assertEqual(answer(queue=rows)["reason"], reason)
        self.assertEqual(answer("empty", complete=False)["decision"], "CHECK")
        self.assertEqual(answer("empty", ahead=None)["decision"], "CHECK")

    def test_strict_schema(self):
        for change in ({"slots": {"red": True, "blue": 1}}, {"slots": {"red": 1, "blue": -1}},
                       {"ahead": 2.0}, {"ahead": False}, {"complete": 1}, {"intake": "true"},
                       {"profile": []}, {"revision": "../v7"}, {"id": "extra"},
                       {"closes": "2030-06-03"}, {"closes": "2030-06-03T00:00:00-00:00"},
                       {"closes": "2030-06-03T00:00:00+00:60"}, {"as_of": None},
                       {"closes": "2030-02-30T00:00:00Z"}, {"closes": example()["opens"]},
                       {"target": {"entrant": "ari", "track": "pink"}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                answer(**change)
        with self.assertRaises(ValueError):
            json.loads('{"a":{"b":1,"b":0}}', object_pairs_hook=unique)

    def test_pending_limit_is_explicit(self):
        rows = [dict(example()["queue"][1], position=i, id=f"q{i}", entrant=f"e{i}",
                     review="pending") for i in range(1, 12)]
        self.assertEqual(answer(queue=rows, ahead=11)["decision"], "UNSUPPORTED")
        r = answer(queue=rows[:-1], ahead=10)
        self.assertEqual((r["scenarios"], r["plan"]["worst_case_lookups"]), (1024, 10))

    def test_real_card_is_wrong_for_this_input(self):
        with self.assertRaisesRegex(ValueError, "wrong policy"):
            allocation_key("round", card_text("track-cap"))
        for replacement in [card_text("track-cap"), card_text("round-cap")[:-1]]:
            with self.assertRaises(ValueError):
                decide(example(), lambda k: replacement if k == "round-cap" else card_text(k))

    def test_cli_outputs_json_and_rejects_bad_input(self):
        cmd = [sys.executable, "-B", str(ROOT / "decide.py"), "--json"]
        good = subprocess.run(cmd + [ROOT / "cases/round.json"], capture_output=True, check=True)
        self.assertEqual(json.loads(good.stdout), answer())
        bad = subprocess.run(cmd + [ROOT / "package.json"], capture_output=True)
        self.assertEqual((bad.returncode, bad.stdout), (2, b""))
