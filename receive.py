"""Decide one snapshot with a pinned image, without reading publisher sources."""
import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from cards import ROOT, require, sha
from decide import load, summary
from knolo import Home, read, write
from verify import session, from_pack, attach


def receive(folder, expected, snapshot, out):
    require(not out.exists(), "choose a new output directory")
    data = load(snapshot)
    with TemporaryDirectory(prefix="run-", dir=ROOT) as temp:
        home = Home(Path(temp) / "reader")
        fresh = home.path / "run"
        fresh.mkdir()
        for name in ("skills.v5", "pin.json", "policy.json"):
            shutil.copyfile(folder / name, fresh / name)
        pin = read(fresh / "pin.json")
        require(pin["sha256"] == expected == sha((fresh / "skills.v5").read_bytes()),
                "image differs from the independently supplied SHA-256")
        runs, live = session(home, fresh, pin)
        decision = attach(from_pack(data, runs, live), pin, live)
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
    args = parser.parse_args()
    try:
        receive(args.pack, args.sha256, args.snapshot, args.out)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
