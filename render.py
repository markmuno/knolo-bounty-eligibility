"""Generate the 18 script-free demo states directly from the decision engine."""
import argparse
from itertools import product

from cards import ROOT
from decide import decide, load

DEMO = ROOT / "demo.html"
REVIEWS = ("pending", "pass", "fail")
COLORS = {"q1": "red", "q2": "blue"}


def panel(snapshot, key):
    answer = decide(snapshot)
    decision = answer["decision"]
    plan = answer["plan"]
    scope = snapshot["profile"]
    if "check" in plan:
        help_text = f"Check {COLORS[plan['check']]} first. "
        for verdict in ("pass", "fail"):
            branch = plan[verdict]
            step = ("check " + COLORS[branch["check"]] if "check" in branch else
                    "Bo gets blue" if branch["decision"] == "FITS" else "Ari gets blue")
            help_text += f"If it {('passes' if verdict == 'pass' else 'fails')}, {step}. "
    elif decision == "FITS":
        help_text = "Bo gets blue in every remaining case."
    else:
        help_text = "Ari takes blue before Bo can claim it."
    rows = []
    options = [("pass", "fail") if r["review"] == "pending" else (r["review"],)
               for r in snapshot["queue"]]
    for red, blue in product(*options):
        resolved = [dict(row, review=v) for row, v in zip(snapshot["queue"], (red, blue))]
        result = decide(dict(snapshot, queue=resolved))
        fits = result["decision"] == "FITS"
        steps = result["witnesses"][0]["steps"]
        won = [color for color, row in zip(("Red", "Blue"), steps) if row["result"] == "allocated"]
        rows.append(f'<tr data-fit="{"yes" if fits else "no"}"><td>{red.title()}</td>'
                    f'<td>{blue.title()}</td><td>{" + ".join(won) or "Neither"}</td>'
                    f'<td>{"Yes" if fits else "No"}</td></tr>')
    fits = answer["outcomes"].get("fits", 0)
    return f'''<article id="{key}">
<div class="banner {decision.lower()}"><div class="split"><h2>{decision.title()}</h2>
<span class="tag">{fits} of {len(rows)} fit</span></div><p>{help_text.strip()}</p></div>
<table><thead><tr><th scope="col">Red</th><th scope="col">Blue</th><th scope="col">Ari wins</th>
<th scope="col">Bo fits?</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<div class="refs hint"><p><a href="skills/{scope}-cap/SKILL.md">{scope.title()} rule</a>
 &nbsp;·&nbsp; <a href="evidence/receipts/{scope}-cap.bundle.json">Search receipt</a>
 &nbsp;·&nbsp; <a href="evidence/receipts/{scope}-cap.verify.json">Verify</a>
 &nbsp;·&nbsp; <a href="evidence/receipts/{scope}-cap.cite.json">Cite</a></p></div>
</article>'''


def generate():
    selectors, results = [], []
    for scope, red, blue in product(("round", "track"), REVIEWS, REVIEWS):
        snapshot = load(ROOT / "cases/both-extremes-lie.json")
        snapshot["profile"] = scope
        snapshot["queue"][0]["review"] = red
        snapshot["queue"][1]["review"] = blue
        key = f"{scope}-{red}-{blue}"
        selectors.append(f"form:has(#{scope}:checked):has(#red-{red}:checked)"
                         f":has(#blue-{blue}:checked) #{key}{{display:block}}")
        results.append(panel(snapshot, key))
    text = DEMO.read_text(encoding="utf-8")
    for marker, end, lines in (("/* GENERATED SELECTORS */", "</style>", selectors),
                                ("<!-- GENERATED RESULTS -->", "</section>", results)):
        start = text.index(marker) + len(marker)
        text = text[:start] + "\n" + "\n".join(lines) + "\n" + text[text.index(end, start):]
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh generated sections of demo.html")
    if parser.parse_args().write:
        DEMO.write_text(generate(), encoding="utf-8")
    elif generate() != DEMO.read_text(encoding="utf-8"):
        raise SystemExit("demo is stale")
    else:
        print("PASS  18 offline demo states match the solver")
