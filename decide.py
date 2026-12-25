"""Offline eligibility for the next valid claim in a fixed, first-valid queue."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
import json
from pathlib import Path
import re
import sys

from cards import QUESTIONS, allocation_key, card_text, check_card, require, sha, unique

MAX_PENDING = 10
MAX_ROWS = 256


def load(path):
    data = Path(path).read_bytes()
    require(len(data) <= 131072, "input exceeds 128 KiB")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique)


def fields(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys.split()),
            "expected exactly these fields: " + keys)


def label(value):
    require(type(value) is str and re.fullmatch("[a-z][a-z0-9-]{0,30}", value),
            "use short anonymous lowercase labels")


def count(value, limit):
    require(type(value) is int and 0 <= value <= limit, f"expected integer in 0..{limit}")


def instant(value):
    if value is None:
        return None
    require(type(value) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-5][0-9]:[0-5][0-9](Z|[+-](?:0[0-9]|1[0-3]):[0-5][0-9]|[+-]14:00)",
        value) and not value.endswith("-00:00"), "full timestamp with known UTC offset required")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ValueError("invalid instant") from None


def validate(s):
    fields(s, "revision as_of captured expires opens closes intake rights profile slots ahead complete queue target")
    label(s["revision"])
    times = {k: instant(s[k]) for k in ("as_of", "captured", "expires", "opens", "closes")}
    require(times["as_of"] is not None, "supply an evaluation instant")
    for start, end in (("captured", "expires"), ("opens", "closes")):
        if times[start] and times[end]:
            require(times[start] < times[end], start + " must precede " + end)
    require(s["intake"] in ("open", "closed", "unknown"), "invalid intake")
    fields(s["rights"], "entrant method terms")
    require(all(x in ("yes", "no", "unknown") for x in s["rights"].values()), "invalid rights")
    require(s["profile"] in ("round", "track", "unknown", "ranked"), "invalid profile")
    require(type(s["slots"]) is dict and 1 <= len(s["slots"]) <= 32, "need 1..32 tracks")
    for track, slots in s["slots"].items():
        label(track)
        count(slots, 1000000)
    fields(s["target"], "entrant track")
    require(type(s["complete"]) is bool, "completeness must be boolean")
    if s["ahead"] is not None:
        count(s["ahead"], MAX_ROWS)
    require(type(s["queue"]) is list and len(s["queue"]) <= MAX_ROWS, "bad queue size")
    for row in s["queue"]:
        fields(row, "position id revision entrant track review")
        count(row["position"], MAX_ROWS)
        require(row["position"] > 0, "positions start at one")
        label(row["id"])
        label(row["revision"])
        require(row["review"] in ("pass", "fail", "pending"), "invalid review")
    for claim in s["queue"] + [s["target"]]:
        label(claim["entrant"])
        label(claim["track"])
        require(claim["track"] in s["slots"], "undeclared track")
    return times


def stop_reason(s, t):
    now = t["as_of"]
    if not t["captured"] or not t["expires"] or not t["captured"] <= now < t["expires"]:
        return "CHECK", "refresh-snapshot", "clock-check"
    if not t["opens"] or not t["closes"] or s["intake"] == "unknown":
        return "CHECK", "confirm-window", "clock-check"
    if (t["opens"] <= now < t["closes"]) != (s["intake"] == "open"):
        return "CHECK", "intake-conflict", "clock-check"
    if now < t["opens"]:
        return "WAIT", "before-opening", "clock-check"
    if now >= t["closes"]:
        return "CLOSED", "deadline-reached", "clock-check"
    for value, decision in (("no", "INELIGIBLE"), ("unknown", "CHECK")):
        for check in ("entrant", "method", "terms"):
            if s["rights"][check] == value:
                return decision, check + "-" + value, "entry-rights"
    if s["profile"] == "ranked":
        return "UNSUPPORTED", "ranked-contest", "snapshot"
    if s["profile"] == "unknown":
        return "CHECK", "confirm-cap-scope", "snapshot"
    rows = s["queue"]
    if not s["complete"] or s["ahead"] != len(rows):
        return "CHECK", "incomplete-prefix", "snapshot"
    if any(r["revision"] != s["revision"] for r in rows):
        return "CHECK", "mixed-revisions", "snapshot"
    if len({r["id"] for r in rows}) != len(rows):
        return "CHECK", "duplicate-claim", "snapshot"
    if {r["position"] for r in rows} != set(range(1, len(rows) + 1)):
        return "CHECK", "position-gap-or-tie", "snapshot"
    if sum(r["review"] == "pending" for r in rows) > MAX_PENDING:
        return "UNSUPPORTED", "too-many-pending", "work-left"
    return None


def replay(s, rows, key, reviews, trace=False):
    remaining, winners, steps = s["slots"].copy(), {}, []
    for row in rows:
        claim, track = row["id"], row["track"]
        owner = tuple(row[k] for k in key)
        review = reviews.get(claim, row["review"])
        if review == "fail":
            result = "failed"
        elif owner in winners:
            result = "repeat"
        elif remaining[track] == 0:
            result = "full"
        else:
            result = "allocated"
            remaining[track] -= 1
            winners[owner] = claim
        if trace:
            steps.append({"id": claim, "review": review, "result": result,
                          "left": remaining[track]})
    target = s["target"]
    previous = winners.get(tuple(target[k] for k in key))
    left = remaining[target["track"]]
    reason = "repeat" if previous else "full" if left == 0 else "fits"
    if not trace:
        return reason
    return {"reviews": reviews, "steps": steps, "remaining": remaining,
            "prior_win": previous, "outcome": reason}


def strategy(truth, pending, *, expand=False):
    """Exact minimum worst-case number of lookups on the binary decision table."""
    size = len(truth)
    worlds = (1 << size) - 1
    fits = sum(1 << i for i, ok in enumerate(truth) if ok)
    passing = [sum(1 << i for i in range(size) if i & (1 << j))
               for j in range(len(pending))]

    @lru_cache(None)
    def plan(active):
        if not active & fits or active & fits == active:
            return (0, -1)
        choices = []
        for j, mask in enumerate(passing):
            yes, no = active & mask, active & ~mask
            if yes and no:
                choices.append((1 + max(plan(no)[0], plan(yes)[0]), j))
        return min(choices)

    def branches(active, j, more):
        result = {}
        for verdict, subset in (("fail", active & ~passing[j]), ("pass", active & passing[j])):
            rest, next_j = plan(subset)
            if not rest:
                result[verdict] = {"decision": "FITS" if subset & fits else "BLOCKED"}
                continue
            step = {"check": pending[next_j], "remaining": rest}
            if more:
                step.update(branches(subset, next_j, False))
            result[verdict] = step
        return result

    def complete(active):
        cost, index = plan(active)
        if not cost:
            return "FITS" if active & fits else "BLOCKED"
        return [pending[index], complete(active & ~passing[index]), complete(active & passing[index])]

    depth, j = plan(worlds)
    result = {"worst_case_lookups": depth}
    if depth:
        result["check"] = pending[j]
        result.update(branches(worlds, j, expand is True))
    if expand == "tree":
        result["tree"] = complete(worlds)
    plan.cache_clear()
    return result, j


def solve(s, rows, key, *, expand=False):
    pending = [r["id"] for r in rows if r["review"] == "pending"]

    def assignment(i):
        return {q: "pass" if i & (1 << j) else "fail" for j, q in enumerate(pending)}

    outcomes = [replay(s, rows, key, assignment(i)) for i in range(1 << len(pending))]
    truth = [x == "fits" for x in outcomes]
    decision = "FITS" if all(truth) else "BLOCKED" if not any(truth) else "DEPENDS"
    plan, j = strategy(truth, pending, expand=expand)
    if j >= 0:
        # A minimal first question must change the answer for at least one pair.
        flip = 1 << j
        off = next(i for i in range(len(truth)) if not i & flip and truth[i] != truth[i | flip])
        examples = [off, off | flip]
    else:
        examples = [outcomes.index(reason) for reason in sorted(set(outcomes))]
    return {"decision": decision, "scenarios": len(truth), "outcomes": dict(Counter(outcomes)),
            "plan": plan, "witnesses": [replay(s, rows, key, assignment(i), True) for i in examples]}


def decide(snapshot, read=card_text, *, expand=False):
    """Use local sources by default. Custom readers must authenticate the complete chunks."""
    times = validate(snapshot)
    s = dict(snapshot, queue=sorted(snapshot["queue"], key=lambda r: r["position"]))
    normalized = json.dumps(s, sort_keys=True, separators=(",", ":")).encode()
    used = {}

    def consult(name):
        text = read(name)
        check_card(name, text)
        used[name] = {"query": QUESTIONS[name], "chunk_sha256": sha(text.encode())}
        return text

    common = {"version": 1, "input_sha256": sha(normalized), "cards": used}
    stop = stop_reason(s, times)
    for card in ("clock-check", "entry-rights", "snapshot"):
        consult(card)
        if stop and stop[2] == card:
            break
    if stop:
        if stop[2] not in used:
            consult(stop[2])
        return dict(common, decision=stop[0], reason=stop[1])
    profile = s["profile"]
    key = allocation_key(profile, consult(profile + "-cap"))
    consult("work-left")
    consult("ask-next")
    return dict(common, profile=profile, **solve(s, s["queue"], key, expand=expand))


def what_if(snapshot, assumptions, *, expand=False):
    """Apply explicit hypothetical outcomes to pending claims without editing the input."""
    require(bool(assumptions), "supply at least one assumption")
    base = decide(snapshot)
    require("scenarios" in base, "resolve the snapshot checks first")
    pending = {r["id"] for r in snapshot["queue"] if r["review"] == "pending"}
    changed = {}
    for pair in assumptions:
        q, _, review = pair.partition("=")
        require(q in pending and q not in changed and review in ("pass", "fail"),
                "name each pending claim once with pass or fail")
        changed[q] = review
    rows = [dict(r, review=changed.get(r["id"], r["review"])) for r in snapshot["queue"]]
    return dict(decide(dict(snapshot, queue=rows), expand=expand), hypothetical=changed,
                original_input_sha256=base["input_sha256"])


def summary(result, snapshot=None):
    if "reason" in result:
        return result["decision"] + "  " + result["reason"]
    lines = [f"{result['decision']}  {result['profile']} cap | "
             f"{result['outcomes'].get('fits', 0)} of {result['scenarios']} assignments fit"]
    if result.get("hypothetical"):
        lines.insert(0, "Assuming " + ", ".join(f"{k}={v}" for k, v in result["hypothetical"].items()))
    q = result["plan"]
    if "check" in q:
        labels = {r["id"]: r["entrant"] + ", " + r["track"] for r in snapshot["queue"]} if snapshot else {}

        def name(claim):
            return f"{claim} ({labels[claim]})" if claim in labels else claim

        def show(node, indent):
            for value in ("fail", "pass"):
                step = node[value]
                action = step.get("decision") or "check " + name(step["check"])
                lines.append(f"{indent}{node['check']}={value} -> {action}")
                if "fail" in step:
                    show(step, indent + "  ")

        depth = q["worst_case_lookups"]
        unit = "lookup" if depth == 1 else "lookups"
        lines.append(f"Check {name(q['check'])} first. At most {depth} review {unit}.")
        show(q, "  ")
        if snapshot and depth > 2:
            lines.append("To continue, rerun with --assume ID=pass or --assume ID=fail for each known review.")
        lines.append("Example allocations")
    for witness in result["witnesses"]:
        chain = ", ".join(f"{r['id']} {r['result']}" for r in witness["steps"])
        lines.append(f"  {chain or 'empty queue'} -> target {witness['outcome']}")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--json", action="store_true", help="include the evidence and replay trace")
    parser.add_argument("--assume", action="append", metavar="ID=pass|fail",
                        help="try a pending outcome without changing the file (repeatable)")
    args = parser.parse_args()
    try:
        snapshot = load(args.snapshot)
        answer = (what_if(snapshot, args.assume, expand=not args.json) if args.assume
                  else decide(snapshot, expand=not args.json))
        print(json.dumps(answer, indent=2, sort_keys=True) if args.json else summary(answer, snapshot))
    except (ValueError, OSError, RecursionError) as exc:
        print("Invalid input:", exc, file=sys.stderr)
        sys.exit(2)
