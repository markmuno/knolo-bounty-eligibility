"""Generate the two-queue worksheet from the fixed synthetic examples."""
import argparse
from html import escape

from cards import ROOT
from compare import assess
from decide import load

OUT = ROOT / "worksheet.html"
HERE = ROOT / "examples/worksheet.template.html"


def generate():
    a = load(ROOT / "cases/second-first.json")
    b = load(ROOT / "examples/corrected.json")
    cards = []
    before, after = (assess(s) for s in (a, b))
    for name, (answer, costs, ids, worlds) in (("Original", before), ("Corrected", after)):
        assert ids == ("q1", "q2", "q3")
        plan = answer["plan"]
        prices = "".join(f'<span class="{"best" if q == plan["check"] else "other"}">'
                         f'{q} &nbsp; <b>{n}</b></span>' for q, n in costs.items())
        cards.append(f'<section><small>{name}</small><h2>Ask {plan["check"]} first</h2>'
                     f'<p>Fail → {plan["fail"]["check"]} &nbsp; · &nbsp; Pass → {plan["pass"]["check"]}</p>'
                     f'<div class="costs">{prices}</div></section>')
    rows = []
    for assignment, old in before[3].items():
        new = after[3][assignment]
        change = (old == "fits") != (new == "fits")
        cells = "".join(f'<td>{escape(v.title())}</td>' for v in assignment)
        for value in (old, new):
            cells += f'<td class="{value}">{"Yes" if value == "fits" else "No"}</td>'
        rows.append(f'<tr class="{"flip" if change else "same"}">{cells}</tr>')
    return HERE.read_text(encoding="utf-8").replace("@PLANS@", "\n".join(cards)).replace(
        "@WORLDS@", "\n".join(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    if parser.parse_args().write:
        OUT.write_bytes(generate().encode())
    elif generate().encode() != OUT.read_bytes():
        parser.error("worksheet changed")
    print("PASS  Worksheet matches the eight pairs of outcomes and six first-question costs.")
