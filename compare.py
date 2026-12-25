"""Compare synthetic queues by the identity of each pending review, offline."""
import argparse
from collections import Counter
from functools import lru_cache
from itertools import product
import json
from pathlib import Path
import sys

from cards import ROOT, allocation_key, card_text, require, sha
from decide import load, stop_reason, validate

FAIL, PASS = "fail", "pass"


def prepared(snapshot):
    times = validate(snapshot)
    queue = sorted(snapshot["queue"], key=lambda row: row["position"])
    s = dict(snapshot, queue=queue)
    stop = stop_reason(s, times)
    if stop:
        raise ValueError(stop[1])
    return s


def table(snapshot, key):
    """Track the ordered recipients at each destination. No calls to the planner."""
    rows, target = snapshot["queue"], snapshot["target"]
    ids = tuple(r["id"] for r in rows if r["review"] == "pending")

    def evaluate(values, trace=False):
        facts = dict(zip(ids, values))
        awards = {color: [] for color in snapshot["slots"]}
        winners = {}
        steps = []

        def identity(r):
            return tuple(r[k] for k in key)

        for r in rows:
            color, name = r["track"], r["id"]
            verdict = facts.get(name, r["review"])
            if verdict == FAIL:
                why = "failed"
            elif identity(r) in winners:
                why = "repeat"
            elif len(awards[color]) >= snapshot["slots"][color]:
                why = "full"
            else:
                why = "allocated"
                awards[color].append(name)
                winners[identity(r)] = name
            if trace:
                steps.append(dict(id=name, review=verdict, result=why,
                                  left=snapshot["slots"][color] - len(awards[color])))
        prior = winners.get(identity(target))
        slot = target["track"]
        result = "repeat" if prior else "fits" if len(awards[slot]) < snapshot["slots"][slot] else "full"
        if not trace:
            return result
        remaining = {k: v - len(awards[k]) for k, v in snapshot["slots"].items()}
        return dict(reviews=facts, steps=steps, remaining=remaining, prior_win=prior, outcome=result)

    worlds = {v: evaluate(v) for v in product((FAIL, PASS), repeat=len(ids))}
    return ids, worlds, evaluate


def questions(ids, worlds, *, whole=False):
    """Price each first question by splitting a lexicographically ordered table.

    Subtables are plain byte strings. Identical answer patterns share a result
    even if the review names differ. Unlike the producer this uses no bit masks.
    """
    initial = bytes(x == "fits" for x in worlds.values())

    def split(data, index):
        width = len(data) >> (index + 1)
        return tuple(b"".join(data[j:j + width] for j in range(start, len(data), 2 * width))
                     for start in (0, width))

    @lru_cache(None)
    def costs(data):
        if all(data) or not any(data):
            return ()
        return tuple(1 + max(depth(left), depth(right))
                     for left, right in (split(data, i) for i in range(len(data).bit_length() - 1)))

    def depth(data):
        return min(costs(data), default=0)

    def complete(names, data):
        options = costs(data)
        if not options:
            return "FITS" if data[0] else "BLOCKED"
        i = options.index(min(options))
        remaining = names[:i] + names[i + 1:]
        left, right = split(data, i)
        return [names[i], complete(remaining, left), complete(remaining, right)]

    if whole:
        tree = complete(ids, initial)
        costs.cache_clear()
        return tree

    prices = costs(initial)
    result = {"worst_case_lookups": depth(initial)}
    if prices:
        first = prices.index(min(prices))
        result["check"] = ids[first]
        rest = ids[:first] + ids[first + 1:]
        for label, child in zip((FAIL, PASS), split(initial, first)):
            options = costs(child)
            if options:
                result[label] = dict(check=rest[options.index(min(options))], remaining=min(options))
            else:
                result[label] = dict(decision="FITS" if child[0] else "BLOCKED")
    costs.cache_clear()
    return result, dict(zip(ids, prices))


def assess(snapshot, rule=card_text):
    s = prepared(snapshot)
    key = allocation_key(s["profile"], rule(s["profile"] + "-cap"))
    ids, worlds, evaluate = table(s, key)
    plan, costs = questions(ids, worlds)
    counts = dict(Counter(worlds.values()))
    decision = "BLOCKED" if "fits" not in counts else "FITS" if len(counts) == 1 else "DEPENDS"
    # Match the v1 witness order: the earliest pending row changes fastest.
    ordered = sorted(worlds, key=lambda v: v[::-1])
    if costs:
        i = ids.index(plan["check"])
        for v in ordered:
            other = v[:i] + (PASS,) + v[i + 1:]
            if (worlds[v] == "fits") != (worlds[other] == "fits"):
                selected = [v, other]
                break
    else:
        selected = [next(v for v in ordered if worlds[v] == why) for why in sorted(counts)]
    payload = json.dumps(s, sort_keys=True, separators=(",", ":")).encode()
    expected = dict(version=1, profile=s["profile"], input_sha256=sha(payload), decision=decision,
                    scenarios=len(worlds), outcomes=counts, plan=plan,
                    witnesses=[evaluate(v, True) for v in selected])
    return expected, costs, ids, worlds


def compare(left, right, rule=card_text):
    """Compare possible answers, never carry a real review across revisions."""
    prepared(left)
    prepared(right)
    for field in ("target", "profile"):
        require(left[field] == right[field], "different " + field)
    a, ca, ids, first = assess(left, rule)
    b, cb, other, second = assess(right, rule)

    def pending(s):
        return {r["id"]: (r["entrant"], r["track"]) for r in s["queue"] if r["review"] == "pending"}

    require(pending(left) == pending(right), "unmatched pending reviews")
    changes = []
    for values, old in first.items():
        facts = dict(zip(ids, values))
        new = second[tuple(facts[q] for q in other)]
        if (old == "fits") != (new == "fits"):
            changes.append(dict(reviews=facts, before=old, after=new))

    def view(x, costs):
        return dict(input_sha256=x["input_sha256"], decision=x["decision"],
                    fits=x["outcomes"].get("fits", 0), first=x["plan"].get("check"), costs=costs)

    return dict(before=view(a, ca), after=view(b, cb), assignments=len(first), flips=changes)


def explain(diff):
    lines = []
    for side in ("before", "after"):
        item = diff[side]
        costs = ", ".join(f"{q} first costs {n}" for q, n in item["costs"].items())
        lines.append(f"{side.upper():6}  {item['decision']}  {item['fits']}/{diff['assignments']} fit"
                     + ("  |  " + costs if costs else "  |  No lookup needed"))
    lines.append(f"{len(diff['flips'])} answers change. Costs are worst-case lookups.")
    for change in diff["flips"][:8]:
        facts = " ".join(k + "=" + v for k, v in change["reviews"].items())
        lines.append(f"  {facts or 'fixed queue'}   {change['before']} -> {change['after']}")
    if len(diff["flips"]) > 8:
        lines.append("Showing the first eight changes. Use --json for all.")
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("queues", nargs="*", type=Path, metavar="SNAPSHOT")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    paths = args.queues or [ROOT / "cases/second-first.json", ROOT / "examples/corrected.json"]
    if len(paths) != 2:
        p.error("supply both files or neither")
    try:
        diff = compare(*[load(path) for path in paths])
        print(json.dumps(diff, indent=2) if args.json else explain(diff))
    except (ValueError, OSError, RecursionError, KeyError, TypeError) as err:
        p.error(str(err))
