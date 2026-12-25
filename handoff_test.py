"""Offline end-to-end checks of the receiver and a separate consumer directory."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from audit import IMAGE
from cards import ROOT, require
from decide import decide, load
from knolo import read, write


def check(folder):
    first, second = ROOT / "cases/second-first.json", ROOT / "examples/corrected.json"
    pack = ROOT / "evidence"
    run = folder / "producer"
    consumer = folder / "consumer"
    minimal = consumer / "inbox"
    (minimal / "receipts").mkdir(parents=True)
    (consumer / "pack").mkdir()
    for name in ("cards.py", "decide.py", "knolo.py", "verify.py", "audit.py", "compare.py"):
        shutil.copyfile(ROOT / name, consumer / name)
    for filename in ("skills.v5", "policy.json", "pin.json"):
        shutil.copyfile(pack / filename, consumer / "pack" / filename)
    # Reuse only installed public dependencies. No publisher tree or receipt index.
    shutil.copytree(ROOT / "node_modules", consumer / "node_modules", ignore=shutil.ignore_patterns(".bin"))
    for src, dst in ((first, "a.json"), (second, "b.json")):
        shutil.copyfile(src, consumer / dst)

    def produce(source, *, tree=False):
        subprocess.run([sys.executable, "-B", ROOT / "receive.py", source,
                        "--pack", pack, "--sha256", IMAGE, "--out", run] + (["--tree"] if tree else []),
                       cwd=ROOT, check=True, stdout=subprocess.PIPE, timeout=90)
        result = read(run / "decision.json")
        for name in result["cards"]:
            relative = "receipts/" + name + ".bundle.json"
            shutil.copyfile(run / relative, minimal / relative)
        return result

    def trial(label, document, *, source="a.json", field=None, failure=None, raw=None, first_id=None, tree=False):
        path = minimal / "decision.json"
        if raw is None:
            write(path, document)
        else:
            path.write_bytes(raw)
        proc = subprocess.run([sys.executable, "-B", "audit.py", source,
                               "--pack", "pack", "--run", "inbox"] + (["--tree"] if tree else []), cwd=consumer,
                              capture_output=True, text=True, timeout=90)
        require("Traceback" not in proc.stderr, label)
        response = json.loads(proc.stdout)
        if failure or field:
            require(proc.returncode == 1 and "status" not in response and
                    response["error"] == (failure or "mismatch"), label)
            if field:
                require(response["field"] == field and response["bundles_replayed"] == 6, label)
        else:
            require(proc.returncode == 0 and response["status"] == "accepted" and
                    response["bundles_replayed"] == 6, label)
        if first_id:
            require(response["first"] == first_id and response["costs"][first_id] == 2, label)
        print("PASS ", label, flush=True)
        return response

    old = produce(first)
    trial("matching live decision", old, first_id="q2")
    stale = trial("same revision, corrected track", old, source="b.json",
                  field="input_sha256", first_id="q1")
    trial("new digest pasted onto stale plan", dict(old, input_sha256=stale["expected"]),
          source="b.json", field="plan", first_id="q1")
    trial("optimistic cost for q1", dict(old, plan=dict(old["plan"], check="q1")),
          field="plan", first_id="q2")
    decoy = load(first)
    decoy["queue"][2]["track"] = "red"
    decoy["queue"][5]["entrant"] = "dev"
    write(consumer / "same-plan.json", decoy)
    replacement = decide(decoy)
    require(old["plan"] == replacement["plan"] and old["outcomes"] == replacement["outcomes"],
            "expected same opening plan")
    trial("same plan and counts, four answers flip", dict(old, input_sha256=replacement["input_sha256"]),
          source="same-plan.json", field="witnesses")
    trial("wrong count", dict(old, outcomes=dict(full=5, fits=3)), field="outcomes")
    forged = deepcopy(old)
    forged["witnesses"][0]["steps"][0]["left"] = 100
    trial("wrong step", forged, field="witnesses")
    missing = deepcopy(old)
    del missing["cards"]["snapshot"]
    trial("omitted card", missing, field="cards")
    trial("duplicate JSON field", old, raw=b'{"version":1,' + json.dumps(old).encode()[1:],
          failure="input_or_replay_failed")
    write(consumer / "ranked.json", dict(load(first), profile="ranked"))
    trial("ranked contest refused", old, source="ranked.json", failure="input_or_replay_failed")
    trial("bad JSON type for version", dict(old, version=True), field="version")
    cap = minimal / "receipts/round-cap.bundle.json"
    shutil.copyfile(run / "receipts/track-cap.bundle.json", cap)
    trial("valid receipt for other cap", old, failure="input_or_replay_failed")
    altered = read(run / "receipts/round-cap.bundle.json")
    altered["policy"]["default"] = "allow"
    write(cap, altered)
    trial("different policy", old, failure="input_or_replay_failed")
    cap.write_bytes(b"{}")
    trial("damaged evidence", old, failure="input_or_replay_failed")
    cap.unlink()
    trial("missing bundle", old, failure="input_or_replay_failed")
    run = folder / "corrected"
    updated = produce(second)
    trial("corrected live decision", updated, source="b.json", first_id="q1")
    trial("old receipt ids paired with new files", dict(updated, cards=old["cards"]),
          source="b.json", field="cards")


    four = load(ROOT / "examples/four.json")
    write(consumer / "four.json", four)
    run = folder / "four"
    answer = produce(consumer / "four.json", tree=True)
    received = read(run / "tree.json")
    write(minimal / "tree.json", received)
    ok = trial("complete four-question tree", answer, source="four.json", tree=True)
    require(ok["tree"] == received, "tree output mismatch")
    # The two sample traces both set q3 to fail. Only touch an unsampled leaf.
    require(all(row["reviews"]["q3"] == "fail" for row in answer["witnesses"]), "wrong control")
    received[1][1][2] = "FITS"
    write(minimal / "tree.json", received)
    error = trial("wrong third answer outside both traces", answer, source="four.json", tree=True, field="tree")
    require(error["path"] == ["q1=fail", "q2=fail", "q3=pass"]
            and error["expected_decision"] == "BLOCKED", "wrong disagreement path")
    (minimal / "tree.json").unlink()
    trial("no silent downgrade when tree required", answer, source="four.json", tree=True,
          failure="input_or_replay_failed")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="run-pair-", dir=ROOT) as directory:
        check(Path(directory))
