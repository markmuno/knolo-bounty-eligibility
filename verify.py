"""Build twice, run a local MCP receiver, and replay both fresh and saved receipts."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from cards import ROOT, card_text, require, sha
from decide import decide, load, summary
from knolo import QUERIES, Home, build, mount, read, retrieve, write

EVIDENCE = ROOT / "evidence"


def bind(name, bundle, run, pin):
    """A replayable bundle still has to be the answer to *this* request."""
    search, obj = run
    receipt = bundle["receipt"]
    require(receipt["query"] == QUERIES[name], "wrong question")
    require(bundle["pack"] == {"byteSha256": pin["sha256"], "stateRoot": pin["stateRoot"]}
            and bundle["redacted"] is None, "unexpected envelope or redaction")
    auth = receipt["authorization"]
    require(auth["decision"] == "allow" and auth["deniedHits"] == []
            and auth["principal"] == bundle["principal"] == "box:reader"
            and auth["action"] == "query" and auth["stateRoot"] == pin["stateRoot"],
            "unexpected authorization")
    require(receipt["caller"] == {"agentId": "reader", "sessionId": "queue-demo"},
            "unexpected caller")
    require(receipt["imageId"] == "skills" and receipt["byteSha256"] == pin["sha256"]
            and receipt["stateRoot"] == pin["stateRoot"], "wrong pin")
    query = receipt["queryResult"]
    require(query["planRoot"] == search["planRoot"] and query["resultRoot"] == search["resultRoot"]
            and receipt["match"] == search["match"], "different search plan or result")
    expected = [{k: obj[k] for k in ("objectId", "start", "end")}] if obj else []
    hits = [{"objectId": obj["objectId"], "kind": "chunk"}] if obj else []
    require(receipt["hitCount"] == len(expected) and receipt["returned"] == expected and
            query["hits"] == hits and receipt["authorization"]["allowedHits"] == hits,
            "different object or excerpt")


def replay(home, directory, pack, name, run, pin, *, fresh, check_saved=True):
    prefix = directory / name
    path = prefix.with_suffix(".bundle.json")
    bundle = read(path)
    receipt_id = bundle["receipt"]["receiptId"]
    if fresh:
        require(receipt_id == run[0]["receiptId"], "wrong live receipt")
    expected = {"byteSha256": pin["sha256"], "stateRoot": pin["stateRoot"]}
    require(bundle["pack"] == expected, "bundle pin mismatch")
    for verb in ("verify", "cite"):
        raw = home.command("cli", "receipt", verb, path, "--pack", pack)
        result = json.loads(raw)
        if verb == "verify":
            require(result["ok"] and result["decision"] == "allow" and
                    result["receiptId"] == receipt_id and result["integrity"] == "record-and-replay"
                    and all(result[k] == v for k, v in expected.items()), "bad verification")
        else:
            require(result == {"version": "knolo-verified-answer-v1", "pack": expected,
                               "bundleSha256": "sha256-" + sha(path.read_bytes())}, "bad citation")
        output = prefix.with_suffix("." + verb + ".json")
        if fresh:
            output.write_bytes(raw)
        elif check_saved:
            require(output.read_bytes() == raw, "CLI output drift: " + name)
    bind(name, bundle, run, pin)
    obj = run[1]
    return {"query": QUERIES[name], "receipt_id": receipt_id, "bundle_sha256": sha(path.read_bytes()),
            "object_id": obj and obj["objectId"], "chunk_sha256": obj and sha(obj["content"].encode()),
            "bytes": obj and obj["end"] or 0}


def negative_controls(home, pack, directory, runs, pin):
    # The track receipt already passed the CLI under this very same image.
    other = read(directory / "track-cap.bundle.json")
    try:
        bind("round-cap", other, runs["round-cap"], pin)
    except ValueError as exc:
        require(str(exc) == "wrong question", "unexpected rejection")
    else:
        raise ValueError("accepted a swapped, independently valid bundle")
    good = directory / "round-cap.bundle.json"
    damaged = home.path / "damaged.v5"
    data = bytearray(pack.read_bytes())
    data[-1] ^= 1
    damaged.write_bytes(data)
    altered = home.path / "changed.json"
    copy = read(good)
    copy["receipt"]["returned"][0]["end"] -= 1
    write(altered, copy)
    for bundle, image in ((good, damaged), (altered, pack)):
        for verb in ("verify", "cite"):
            proc = home.command("cli", "receipt", verb, bundle, "--pack", image, reject=True)
            if verb == "cite":
                require(not proc.stdout, "failed citation printed output")
    print("PASS  Host rejected a valid receipt for the other rule. CLI rejected altered image and range.")


def trace(home, out, pack, runs, pin, *, fresh):
    index = {}
    for name, run in runs.items():
        index[name] = replay(home, out / "receipts", pack, name, run, pin, fresh=fresh)
    require(len({v["receipt_id"] for v in index.values()}) == len(runs), "duplicate receipts")
    require(len({v["object_id"] for v in index.values()}) == len(runs), "duplicate card")
    if fresh:
        write(out / "index.json", index)
    else:
        require(read(out / "index.json") == index, "saved index differs from replay")
    print(f"PASS  {len(index)} {'fresh' if fresh else 'saved'} bundles verified, cited and matched to MCP")
    return index


def session(home, fresh, pin):
    """Read only the pinned image, policy and received objects. No source tree needed."""
    pack = fresh / "skills.v5"
    config, verification = mount(home, pack, fresh / "policy.json", pin)
    (fresh / "image.verify.json").write_bytes(verification)
    runs = retrieve(home, config, pin)
    print("PASS  Pinned MCP status, verify, 8 full cards and 1 empty search")
    (fresh / "receipts").mkdir()
    for name, (search, _) in runs.items():
        home.command("cli", "receipt", "export", search["receiptId"], "--config", config,
                     "--out", fresh / "receipts" / (name + ".bundle.json"))
    index = trace(home, fresh, pack, runs, pin, fresh=True)
    return runs, index


def from_pack(data, runs, index, *, tree=False):
    def checked(name):
        text = runs[name][1]["content"]
        require(index[name]["chunk_sha256"] == sha(text.encode()), "wrong retrieved bytes")
        return text

    return decide(data, checked, expand="tree" if tree else False)


def attach(answer, pin, index):
    """Link a deterministic result to one specific set of already verified receipts."""
    cards = {}
    for name, used in answer["cards"].items():
        entry = index[name]
        require(all(entry[k] == v for k, v in used.items()), "mismatched decision evidence")
        cards[name] = dict(entry)
    return dict(answer, pin=pin, cards=cards)


def exercise(directory, record, snapshot):
    one = build(Home(directory / "builder-one"))
    two = build(Home(directory / "builder-two"))
    home = Home(directory / "receiver")
    fresh = home.path / "fresh"
    fresh.mkdir()
    for item in ("skills.v5", "pin.json", "policy.json"):
        data = (one / item).read_bytes()
        require(data == (two / item).read_bytes(), item + " differs across builds")
        if not record:
            require(data == (EVIDENCE / item).read_bytes(), item + " differs from release")
        (fresh / item).write_bytes(data)
    pin = read(fresh / "pin.json")
    print("PASS  Two clean skills-only exports agree. SHA-256", pin["sha256"])
    runs, live = session(home, fresh, pin)
    for name, (_, obj) in runs.items():
        if obj:
            require(obj["content"] == card_text(name), "full build differs from source")
    index = live
    if not record:
        require((EVIDENCE / "image.verify.json").read_bytes() == (fresh / "image.verify.json").read_bytes(), "image verify drift")
        saved = home.path / "saved"
        (saved / "receipts").mkdir(parents=True)
        shutil.copyfile(EVIDENCE / "index.json", saved / "index.json")
        for name in QUERIES:
            for kind in ("bundle", "verify", "cite"):
                file = "receipts/" + name + "." + kind + ".json"
                shutil.copyfile(EVIDENCE / file, saved / file)
        index = trace(home, saved, fresh / "skills.v5", runs, pin, fresh=False)
    negative_controls(home, fresh / "skills.v5", fresh / "receipts", runs, pin)
    answers = {}
    for case in sorted((ROOT / "cases").glob("*.json")):
        data = load(case)
        answer = from_pack(data, runs, live)
        require(answer == decide(data), "MCP and source decisions differ")
        answers[case.stem] = attach(answer, pin, index)
    require(answers["round"]["decision"] == "FITS" and answers["track"]["decision"] == "BLOCKED",
            "cap change failed to reverse decision")
    write(fresh / "decisions.json", answers)
    if record:
        shutil.copytree(fresh, record)
    else:
        require(read(EVIDENCE / "decisions.json") == answers, "decision evidence drift")
    print(f"PASS  {len(answers)} decisions reproduced from the retrieved cards")
    if snapshot:
        result = from_pack(load(snapshot), runs, live)
        print(summary(result))
        print("Input SHA-256", result["input_sha256"])
        for name in result["cards"]:
            print(name, "live", live[name]["receipt_id"], "saved", index[name]["receipt_id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", type=Path, help="create a NEW local evidence directory")
    mode.add_argument("--snapshot", type=Path, help="also decide a synthetic input using retrieved cards")
    args = parser.parse_args()
    if args.record and args.record.exists():
        parser.error("refusing to overwrite existing evidence")
    with TemporaryDirectory(prefix="run-", dir=ROOT) as temp:
        exercise(Path(temp), args.record, args.snapshot)
