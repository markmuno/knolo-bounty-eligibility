"""Decide one snapshot with a pinned image, without reading publisher sources."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from cards import ROOT, require, sha
from decide import fields, load, summary
from knolo import Home, write
from verify import session, from_pack, attach


def receive(folder, expected, snapshot, out, *, tree=False):
    require(not out.exists(), "choose a new output directory")
    data = load(snapshot)
    with TemporaryDirectory(prefix="run-", dir=ROOT) as temp:
        home = Home(Path(temp) / "reader")
        fresh = home.path / "run"
        fresh.mkdir()
        for name in ("skills.v5", "pin.json", "policy.json"):
            shutil.copyfile(folder / name, fresh / name)
        pin = load(fresh / "pin.json")
        fields(pin, "sha256 stateRoot")
        require(pin["sha256"] == expected == sha((fresh / "skills.v5").read_bytes()),
                "image differs from the independently supplied SHA-256")
        runs, live = session(home, fresh, pin)
        decision = attach(from_pack(data, runs, live, tree=tree), pin, live)
        if tree:
            require("plan" in decision, "resolve the snapshot checks before requesting a tree")
            policy = decision["plan"].pop("tree")
            (fresh / "tree.json").write_bytes((json.dumps(policy, separators=(",", ":")) + "\n").encode())
        write(fresh / "decision.json", decision)
        shutil.copytree(fresh, out)
    print(summary(decision))
    print("Saved decision and live receipt bundles in", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--pack", type=Path, required=True, help="folder with skills.v5, pin.json, policy.json")
    parser.add_argument("--sha256", required=True, help="trusted image digest from the release")
    parser.add_argument("--out", type=Path, required=True, help="new folder for the run")
    parser.add_argument("--tree", action="store_true", help="also export the complete lookup tree")
    args = parser.parse_args()
    try:
        receive(args.pack, args.sha256, args.snapshot, args.out, tree=args.tree)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
