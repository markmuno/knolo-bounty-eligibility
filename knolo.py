"""Small local client for the published Knolo binaries. No user config is inherited."""
from contextlib import contextmanager
import json
import os
from queue import Queue
import shutil
from subprocess import PIPE, Popen, run, TimeoutExpired
from threading import Thread

from cards import ROOT, QUESTIONS, CONTROL, check_card, require, sha

MODULES = ROOT / "node_modules"
TOOLS = {k: MODULES / "@knolo" / k / "bin" / script for k, script in
         (("cli", "knolo.mjs"), ("box", "knolo-box.mjs"), ("mcp", "knolo-mcp.mjs"))}
QUERIES = {**QUESTIONS, "no-match": CONTROL}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class Home:
    def __init__(self, directory):
        self.path = directory.resolve()
        self.path.mkdir()
        self.env = dict(HOME=str(self.path), TMPDIR=str(self.path), PATH=os.environ["PATH"])
        self.base = ["node", "--permission", f"--allow-fs-read={MODULES}",
                     f"--allow-fs-read={self.path}", f"--allow-fs-write={self.path}"]

    def command(self, tool, *args, reject=False):
        result = run(self.base + [TOOLS[tool], *args], cwd=self.path, env=self.env,
                     stdout=PIPE, stderr=PIPE, timeout=30)
        if reject:
            require(result.returncode > 0 and result.stderr, "expected CLI rejection")
            return result
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        return result.stdout

    @contextmanager
    def server(self, config):
        process = Popen(self.base + [TOOLS["mcp"], "--config", config], cwd=self.path,
                        env=self.env, stdin=PIPE, stdout=PIPE)
        output = Queue()

        def reader():
            for line in process.stdout:
                output.put(line)
            output.put(None)

        thread = Thread(target=reader, daemon=True)
        thread.start()
        sequence = 0

        def rpc(method, params, notification=False):
            nonlocal sequence
            request = dict(jsonrpc="2.0", method=method, params=params)
            if not notification:
                sequence += 1
                request["id"] = sequence
            process.stdin.write((json.dumps(request) + "\n").encode())
            process.stdin.flush()
            if not notification:
                line = output.get(timeout=20)
                require(line, "MCP terminated early")
                reply = json.loads(line)
                require(reply.get("id") == sequence and "result" in reply, str(reply))
                return reply["result"]

        def tool(name, **args):
            result = rpc("tools/call", {"name": name, "arguments": args})
            require(not result.get("isError"), str(result))
            return result["structuredContent"]

        try:
            rpc("initialize", dict(protocolVersion="2025-06-18", capabilities={},
                                   clientInfo=dict(name="queue-demo", version="1.0.0")))
            rpc("notifications/initialized", {}, True)
            yield tool
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=10)
            except TimeoutExpired:
                process.kill()
                process.wait()
                raise
            thread.join(timeout=2)
            process.stdout.close()
        require(process.returncode == 0, "MCP failed")


def build(home):
    # Stage exactly the eight public source files. Box sees only this disposable home.
    root = home.path
    (root / "managed").mkdir()
    skills = root / "skills"
    for name in QUESTIONS:
        (skills / name).mkdir(parents=True)
        shutil.copyfile(ROOT / "skills" / name / "SKILL.md", skills / name / "SKILL.md")
    config = root / "box.json"
    home.command("box", "init", "--config", config, "--skills", skills,
                 "--managed-skills", root / "managed", "--agent", "builder")
    home.command("box", "build", "--config", config)
    box = root / ".knolo" / "box"
    pins = read(box / "pins.json")
    require(list(pins["scopes"]) == ["skills"] and not pins["skipped"], "unexpected scope or skip")
    pin = pins["scopes"]["skills"]
    out = root / "export"
    license_id = read(ROOT / "package.json")["license"]
    require(license_id == "Apache-2.0", "release license metadata mismatch")
    home.command("box", "export", "--config", config, "--scope", "skills",
                 "--out", out, "--license", license_id)
    report = read(out / "export-report.json")
    require(report["license"] == license_id, "Box export license mismatch")
    require(report["ok"] and not report["overrides"] and not report["findings"] and
            not report["confirmations"] and len(report["images"]) == 1, "unclean export")
    image, = report["images"]
    require(image["scope"] == "skills" and image["chunks"] == len(QUESTIONS), "unexpected chunks")
    pack = out / "skills.v5"
    require(pack.read_bytes() == (box / "skills.v5").read_bytes(), "export bytes differ")
    require(sha(pack.read_bytes()) == pin["sha256"] == image["sha256"] and
            pin["stateRoot"] == image["stateRoot"], "export pin mismatch")
    # Keep the pins portable. Exclude run time and the exporter's absolute path.
    write(out / "pin.json", {k: pin[k] for k in ("sha256", "stateRoot")})
    shutil.copyfile(box / "policy.json", out / "policy.json")
    return out


def mount(home, pack, policy, pin):
    verification = home.command("cli", "verify", pack)
    info = json.loads(verification)
    require(info["verified"] and info["stateRoot"] == pin["stateRoot"] and
            sha(pack.read_bytes()) == pin["sha256"], "reader pin mismatch")
    (home.path / "audit").mkdir()
    config = home.path / "mcp.json"
    home.command("cli", "mount", "add", "sha256:" + pin["sha256"], "--path", pack,
                 "--policy", policy, "--config", config, "--id", "skills",
                 "--agent", "reader", "--audit-dir", home.path / "audit")
    return config, verification


def retrieve(home, config, pin):
    """Require a unique complete hit, including the citation header, or exactly zero."""
    runs = {}
    root = pin["stateRoot"]
    with home.server(config) as call:
        status, = call("knolo_status")["mounts"]
        check, = call("knolo_verify", imageId="skills")["results"]
        require(status["imageId"] == check["imageId"] == "skills" and
                status["stateRoot"] == check["stateRoot"] == root and status["status"] == "ready"
                and check["valid"] and check["byteSha256"] == pin["sha256"], "bad MCP mount")
        for name, query in QUERIES.items():
            found = call("knolo_search", query=query, limit=2, imageIds=["skills"])
            record, = found["receipts"]
            require(record["stateRoot"] == root and record["imageId"] == "skills", "bad search pin")
            if name == "no-match":
                require(not found["hits"] and record["match"] == "none", "control matched")
                runs[name] = (record, None)
                continue
            require(len(found["hits"]) == 1, f"{query}: expected one hit, got {len(found['hits'])}")
            hit, = found["hits"]
            require(hit["match"] == "all" and all(hit[k] == v for k, v in record.items()),
                    "partial hit or wrong receipt")
            obj = call("knolo_get", imageId="skills", objectId=hit["objectId"], stateRoot=root)
            require(all(hit[k] == obj[k] for k in ("imageId", "objectId", "kind", "stateRoot",
                                                   "start", "end")), "get/search mismatch")
            require(obj["content"] == hit["excerpt"] and obj["start"] == 0
                    and obj["end"] == len(obj["content"].encode()), f"truncated or wrong card: {name}")
            check_card(name, obj["content"])
            runs[name] = (record, obj)
    return runs
