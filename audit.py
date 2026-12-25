"""Replay a decision against a consumer's own queue and the pinned release."""
import argparse
import json
from pathlib import Path
from queue import Empty
import subprocess
import sys
from tempfile import TemporaryDirectory

from cards import ROOT, require, sha, unique
from compare import assess, prepared, questions
from decide import load
from knolo import Home, mount, retrieve
from verify import replay

IMAGE = "923da6cb6a969db44606ba050cae7e3ff0acf9d2c5d83db35802f1a7be991b92"
POLICY = "5193117425ca38a311831e83f98671c260bea6b1746d52b5fc6aa2d8b658ffd9"


def exact(x, y):
    # JSON booleans, numbers and strings are distinct even where Python says 1 == True.
    return json.dumps(x, sort_keys=True, allow_nan=False) == json.dumps(y, sort_keys=True, allow_nan=False)


def inspect_claim(claim, expected, costs):
    """Compare a JSON claim with a reconstruction, including both plan branches."""
    if type(claim) is not dict or set(claim) != set(expected):
        return dict(error="fields")
    for field in ("version", "pin", "cards", "input_sha256", "profile", "decision",
                  "scenarios", "outcomes", "plan", "witnesses"):
        if not exact(claim[field], expected[field]):
            error = dict(error="mismatch", field=field)
            if field in ("plan", "input_sha256"):
                error.update(first=expected["plan"].get("check"), costs=costs)
            if field == "input_sha256":
                error.update(expected=expected[field])
            return error
    return dict(status="accepted", decision=claim["decision"], input_sha256=claim["input_sha256"],
                assignments=claim["scenarios"], first=claim["plan"].get("check"), costs=costs)


def checked_file(path, max_bytes=131072):
    require(not path.is_symlink() and path.is_file(), "missing or linked input")
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    require(len(data) <= max_bytes, "oversized input")
    return data


def document(path):
    return json.loads(checked_file(path).decode("utf-8"), object_pairs_hook=unique)


def reconstruct(snapshot, pack, receipts):
    """Use only local trust anchors. Ignore all producer-supplied configuration."""
    s = prepared(snapshot)
    names = ("clock-check", "entry-rights", "snapshot", s["profile"] + "-cap", "work-left", "ask-next")
    require(not receipts.is_symlink(), "linked receipts directory")
    pin = document(pack / "pin.json")
    require(type(pin) is dict and set(pin) == {"sha256", "stateRoot"} and pin["sha256"] == IMAGE,
            "wrong release pin")
    with TemporaryDirectory(prefix="run-audit-", dir=ROOT) as temp:
        home = Home(Path(temp) / "consumer")
        image, policy = home.path / "skills.v5", home.path / "policy.json"
        for path, digest in ((image, IMAGE), (policy, POLICY)):
            data = checked_file(pack / path.name)
            require(sha(data) == digest, "wrong release file")
            path.write_bytes(data)
        config, _ = mount(home, image, policy, pin)
        runs = retrieve(home, config, pin)
        index = {}
        for name in names:
            filename = name + ".bundle.json"
            raw = checked_file(receipts / filename)
            bundle = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
            require(exact(bundle["policy"], document(policy)), "different receipt policy")
            (home.path / filename).write_bytes(raw)
            index[name] = replay(home, home.path, image, name, runs[name], pin, fresh=False,
                                 check_saved=False)

        def rule(name):
            return runs[name][1]["content"]

        expected, prices, ids, worlds = assess(s, rule)
        return dict(expected, cards=index, pin=pin), prices, rule, ids, worlds


def divergence(actual, expected, path=()):
    """Return the first incorrect branch without echoing untrusted input."""
    if isinstance(expected, str):
        if actual == expected:
            return None
        return dict(path=list(path), expected_decision=expected)
    name, no, yes = expected
    if type(actual) is not list or len(actual) != 3 or actual[0] != name:
        return dict(path=list(path), expected_question=name)
    return (divergence(actual[1], no, path + (name + "=fail",)) or
            divergence(actual[2], yes, path + (name + "=pass",)))


def audit(snapshot, handoff, pack, *, tree=False):
    require(not handoff.is_symlink(), "linked run directory")
    data = load(snapshot)
    claim = document(handoff / "decision.json")
    expected, costs, _, ids, worlds = reconstruct(data, pack, handoff / "receipts")
    result = inspect_claim(claim, expected, costs)
    if tree and result.get("status") == "accepted":
        trusted = questions(ids, worlds, whole=True)
        failure = divergence(document(handoff / "tree.json"), trusted)
        if failure:
            result = dict(error="mismatch", field="tree", **failure)
        else:
            result["tree"] = trusted
    result["bundles_replayed"] = len(expected["cards"])
    return result


def demonstration(pack):
    from compare import compare, explain
    from knolo import read
    a, b = load(ROOT / "cases/second-first.json"), load(ROOT / "examples/corrected.json")
    old = read(pack / "decisions.json")["second-first"]
    expected, prices, rule, _, _ = reconstruct(a, pack, pack / "receipts")
    require(inspect_claim(old, expected, prices).get("status") == "accepted", "control failed")
    # Both queues use the same six objects. Reuse the verified cap only for this fixed pair.
    require(a["profile"] == b["profile"] == "round", "different cap")
    revised, costs, _, _ = assess(b, rule)
    revised.update(cards=expected["cards"], pin=expected["pin"])
    stale = inspect_claim(old, revised, costs)
    relabelled = inspect_claim(dict(old, input_sha256=revised["input_sha256"]), revised, costs)
    require(stale.get("field") == "input_sha256" and relabelled.get("field") == "plan", "control failed")
    print("Six archived bundles verified, cited and matched to fresh MCP results.")
    print("Original queue     ACCEPT   Correct handoff")
    print("Corrected queue    REJECT   Snapshot changed")
    print("Updated hash only  REJECT   Old plan starts with q2 and can cost three lookups")
    print(explain(compare(a, b, rule)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("--run", type=Path, help="receive.py output to check")
    parser.add_argument("--pack", type=Path, default=ROOT / "evidence", help="your local release files")
    parser.add_argument("--demo", action="store_true", help="exercise both refusals on saved evidence")
    parser.add_argument("--tree", action="store_true", help="require, check and return every branch")
    args = parser.parse_args()
    if args.demo:
        if args.snapshot or args.run or args.tree:
            parser.error("--demo cannot take a snapshot, run or tree")
    elif not (args.snapshot and args.run):
        parser.error("supply a trusted snapshot and --run, or use --demo")
    try:
        if args.demo:
            demonstration(args.pack)
            return 0
        response = audit(args.snapshot, args.run, args.pack, tree=args.tree)
    except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError, RecursionError,
            OverflowError, RuntimeError, subprocess.SubprocessError, Empty):
        response = dict(error="input_or_replay_failed")
    print(json.dumps(response, sort_keys=True, allow_nan=False))
    return 0 if response.get("status") == "accepted" else 1


if __name__ == "__main__":
    sys.exit(main())
