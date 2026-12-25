"""Check the two-level text instructions against the ordinary JSON decision."""
import itertools
import json
import subprocess
import sys
import unittest

from cards import ROOT
from decide import decide, load, summary, what_if


class Guide(unittest.TestCase):
    def test_every_branch_tracks_a_rerun(self):
        for path in (ROOT / "cases").glob("*.json"):
            s = load(path)
            expanded = decide(s, expand=True)
            original = decide(s)
            if original["decision"] != "DEPENDS":
                self.assertEqual(original, expanded)
                continue
            first = expanded["plan"]
            self.assertEqual(first["check"], original["plan"]["check"])
            for x in ("pass", "fail"):
                branch = first[x]
                observed = first["check"] + "=" + x
                after = what_if(s, [observed])
                if "decision" in branch:
                    self.assertEqual(branch["decision"], after["decision"])
                else:
                    self.assertEqual(branch["check"], after["plan"]["check"])
                    for y in ("pass", "fail"):
                        self.assertEqual(branch[y], after["plan"][y])

    def test_cli_and_hypothetical(self):
        path = ROOT / "cases/second-first.json"
        cmd = [sys.executable, "-B", ROOT / "decide.py", path]
        text = subprocess.check_output(cmd, text=True)
        self.assertIn("Check q2 (dev, green) first.", text)
        self.assertIn("q2=fail -> check q1 (ari, red)", text)
        self.assertIn("q2=pass -> check q3 (cy, blue)", text)
        self.assertEqual(json.loads(subprocess.check_output(cmd + ["--json"])), decide(load(path)))
        trial = subprocess.check_output(cmd + ["--assume", "q2=pass"], text=True)
        self.assertIn("Assuming q2=pass", trial)
        self.assertIn("q3=fail -> FITS", trial)
        self.assertIn("q3=pass -> BLOCKED", trial)

    def test_long_plan_does_not_guess_a_result(self):
        s = load(ROOT / "cases/both-extremes-lie.json")
        rows = [dict(s["queue"][1], position=i, id=f"x{i}", entrant=f"e{i}")
                for i in range(1, 11)]
        s.update(ahead=10, queue=rows[::-1])
        guide = decide(s, expand=True)
        self.assertEqual(guide["plan"]["fail"]["fail"], {"check": "x3", "remaining": 8})
        text = summary(guide, s)
        self.assertIn("x2=fail -> check x3 (e3, blue)", text)
        self.assertIn("--assume", text)
        self.assertNotIn("x3=pass ->", text)
        self.assertEqual(what_if(s, ["x1=fail", "x2=fail"])["plan"]["check"], "x3")

    def test_all_seven_claim_assignments(self):
        s = load(ROOT / "cases/second-first.json")
        plan = decide(s, expand=True)["plan"]
        for a, b, c in itertools.product(("fail", "pass"), repeat=3):
            facts = dict(q1=a, q2=b, q3=c)
            branch = plan[facts[plan["check"]]]
            terminal = branch[facts[branch["check"]]]
            should_fit = (a == "pass") if b == "fail" else (c == "fail")
            self.assertEqual(terminal, {"decision": "FITS" if should_fit else "BLOCKED"})
