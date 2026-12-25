"""Synthetic boundary cases for queue decisions and rule interpretation."""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import unittest

from cards import ROOT, allocation_key, card_text
from decide import decide, load, what_if
from test_oracle import target_wins


def pair():
    return load(ROOT / "cases/both-extremes-lie.json")


class Boundaries(unittest.TestCase):
    def test_one_instant_across_three_offsets(self):
        s = dict(pair(), opens="2030-06-02T23:00:00+14:00", captured="2030-06-01T19:00:00-14:00")
        self.assertEqual(decide(s)["decision"], "DEPENDS")
        s.update(captured=pair()["captured"], expires="2030-06-02T10:00:00+01:00", rights=dict(s["rights"], terms="no"))
        self.assertEqual(decide(s)["reason"], "refresh-snapshot")

    def test_deadline_and_rights_conflict(self):
        s = dict(pair(), closes="2030-06-02T23:00:00+14:00", intake="closed")
        s["rights"]["method"] = "no"
        self.assertEqual(decide(s)["decision"], "CLOSED")
        s["intake"] = "open"
        self.assertEqual(decide(s)["reason"], "intake-conflict")

    def test_utc_overflow(self):
        for date in ("9999-12-31T23:59:59-14:00", "0001-01-01T00:00:00+14:00"):
            with self.assertRaises(ValueError):
                decide(dict(pair(), as_of=date))

    def test_refusals_do_not_consult_winner_cards(self):
        for change, status in ((dict(captured=None), "CHECK"),
                               (dict(rights=dict(pair()["rights"], entrant="no")), "INELIGIBLE"),
                               (dict(profile="ranked"), "UNSUPPORTED"), (dict(complete=False), "CHECK")):
            seen = []
            result = decide(dict(pair(), **change), lambda k: seen.append(k) or card_text(k))
            self.assertEqual(result["decision"], status)
            self.assertFalse({"round-cap", "track-cap"}.intersection(seen))
            self.assertFalse({"plan", "outcomes", "witnesses"}.intersection(result))

    def test_claimed_prefix_is_not_repaired_by_hypothesis(self):
        for change in (dict(complete=False), dict(ahead=None), dict(profile="unknown"),
                       dict(intake="unknown"), dict(profile="ranked")):
            with self.assertRaises(ValueError):
                what_if(dict(pair(), **change), ["q1=pass", "q2=fail"])

    def test_earlier_win_even_with_spare_capacity(self):
        s = pair()
        s["target"]["entrant"] = "ari"
        s["slots"]["blue"] = 1000000
        for profile, verdict in (("round", "BLOCKED"), ("track", "FITS")):
            a = what_if(dict(s, profile=profile), ["q1=pass", "q2=fail"])
            self.assertEqual(a["decision"], verdict)
            self.assertEqual(a["witnesses"][0]["remaining"]["blue"], 1000000)

    def test_zero_slots_and_repeat_do_not_consume_a_second_win(self):
        s = pair()
        s["slots"]["blue"] = 0
        s["target"]["entrant"] = "ari"
        result = decide(s)
        self.assertEqual(result["outcomes"], {"full": 2, "repeat": 2})
        self.assertEqual(result["plan"], {"worst_case_lookups": 0})

    def test_position_order_and_non_numeric_claim_ids(self):
        s = pair()
        s["queue"][0]["id"] = "z-last"
        s["queue"][1]["id"] = "a-first"
        a = decide(s)
        s["queue"].reverse()
        self.assertEqual(decide(s), a)
        self.assertEqual(a["plan"]["check"], "z-last")

    def test_256_rows_with_last_claim_decisive(self):
        s = pair()
        rows = [dict(s["queue"][1], position=n, id=f"x{n}", review="fail") for n in range(1, 257)]
        rows[-1]["review"] = "pending"
        s.update(queue=rows[::-1], ahead=256)
        self.assertEqual(decide(s)["plan"]["check"], "x256")
        with self.assertRaises(ValueError):
            decide(dict(s, queue=rows + [rows[-1]]))

    def test_cross_track_cascade_independent_oracle(self):
        # One late claimant can take two different tracks. Reverse input order
        # and exhaust all 16 pending assignments across each cap and capacity.
        claims = [("ari", "red"), ("bo", "blue"), ("ari", "blue"), ("cy", "red"),
                  ("cy", "green"), ("bo", "green")]
        for profile, red, blue in product(("round", "track"), (0, 1), (1, 2)):
            s = pair()
            s.update(profile=profile, slots=dict(red=red, blue=blue, green=1), ahead=6,
                     target=dict(entrant="ari", track="green"))
            rows = [dict(s["queue"][0], id=f"x{i}", position=i, entrant=e, track=t,
                         review="pending" if i in (1, 2, 4, 5) else "pass")
                    for i, (e, t) in enumerate(claims, 1)]
            s["queue"] = rows[::-1]
            before = deepcopy(s)
            fits = 0
            for a, b, c, d in product((False, True), repeat=4):
                outcomes = (a, b, True, c, d, True)
                entries = [(e, t, ok) for (e, t), ok in zip(claims, outcomes)]
                win = target_wins(entries + [("ari", "green", True)], profile, s["slots"])
                facts = [r["id"] + ("=pass" if ok else "=fail")
                         for r, ok in zip(rows, outcomes) if r["review"] == "pending"]
                self.assertEqual(what_if(s, facts)["decision"], "FITS" if win else "BLOCKED")
                fits += win
            self.assertEqual(decide(s)["outcomes"].get("fits", 0), fits)
            self.assertEqual(s, before)

    def test_exact_size_limit(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            p = Path(d) / "case.json"
            p.write_bytes(json.dumps(pair()).encode().ljust(131072))
            self.assertEqual(load(p), pair())
            with p.open("ab") as fp:
                fp.write(b" ")
            proc = subprocess.run([sys.executable, "-B", ROOT / "decide.py", p], capture_output=True)
            self.assertEqual((proc.returncode, proc.stdout), (2, b""))

    def test_missing_pin_fields_give_clear_error(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for name in ("skills.v5", "policy.json"):
                (folder / name).write_bytes((ROOT / "evidence" / name).read_bytes())
            pin = load(ROOT / "evidence/pin.json")
            for absent in pin:
                data = {k: v for k, v in pin.items() if k != absent}
                (folder / "pin.json").write_text(json.dumps(data))
                proc = subprocess.run([sys.executable, "-B", ROOT / "receive.py",
                                       ROOT / "cases/second-first.json", "--pack", folder,
                                       "--sha256", pin["sha256"], "--out", folder / "result"],
                                      capture_output=True)
                self.assertEqual(proc.returncode, 2, absent)
                self.assertIn(b"sha256 stateRoot", proc.stderr)
                self.assertNotIn(b"Traceback", proc.stderr)
                self.assertFalse((folder / "result").exists())

    def test_duplicate_profile_in_cap_card(self):
        text = card_text("round-cap").replace('{"profile":', '{"profile":"track","profile":')
        with self.assertRaises(ValueError):
            allocation_key("round", text)

    def test_duplicate_key_in_cap_card(self):
        text = card_text("round-cap").replace('"key":', '"key":["entrant","track"],"key":')
        with self.assertRaises(ValueError):
            allocation_key("round", text)


if __name__ == "__main__":
    unittest.main()
