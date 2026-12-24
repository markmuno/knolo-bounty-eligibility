"""Fast consistency checks only. Use verify.py for real Knolo replay."""
from html.parser import HTMLParser
import unittest

from cards import ROOT, QUESTIONS, card_text, sha
from knolo import QUERIES, read
from render import generate, DEMO
from verify import bind, EVIDENCE


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()
        self.states = set()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.paths.add(dict(attrs)["href"])
        if tag == "article":
            self.states.add(dict(attrs)["id"])
        if tag == "script":
            raise AssertionError("demo must remain script-free")


class Evidence(unittest.TestCase):
    def test_demo_is_current(self):
        page = DEMO.read_text(encoding="utf-8")
        self.assertEqual(page, generate())
        links = Links()
        links.feed(page)
        self.assertEqual(len(links.states), 18)
        for href in links.paths:
            self.assertTrue((ROOT / href).is_file(), href)

    def test_trace_links(self):
        index = read(EVIDENCE / "index.json")
        pin = read(EVIDENCE / "pin.json")
        self.assertEqual(set(index), set(QUERIES))
        self.assertEqual(sha((EVIDENCE / "skills.v5").read_bytes()), pin["sha256"])
        for name, query in QUERIES.items():
            path = EVIDENCE / "receipts" / (name + ".bundle.json")
            r = read(path)["receipt"]
            self.assertEqual(sha(path.read_bytes()), index[name]["bundle_sha256"])
            self.assertEqual(r["receiptId"], index[name]["receipt_id"])
            self.assertEqual(r["query"], query)
            self.assertEqual(r["stateRoot"], pin["stateRoot"])
            if name in QUESTIONS:
                self.assertEqual(index[name]["chunk_sha256"], sha(card_text(name).encode()))
                self.assertEqual(r["returned"], [{"objectId": index[name]["object_id"],
                                                  "start": 0, "end": index[name]["bytes"]}])
            else:
                self.assertEqual(r["returned"], [])
        for result in read(EVIDENCE / "decisions.json").values():
            for name, card in result["cards"].items():
                self.assertEqual(card["chunk_sha256"], index[name]["chunk_sha256"])

    def test_host_binds_query_plan_object_and_range(self):
        bundle = read(EVIDENCE / "receipts/round-cap.bundle.json")
        r = bundle["receipt"]
        query = r["queryResult"]
        search = dict(planRoot=query["planRoot"], resultRoot=query["resultRoot"], match="all")
        pin = read(EVIDENCE / "pin.json")
        entry = read(EVIDENCE / "index.json")["round-cap"]
        obj = dict(objectId=entry["object_id"], start=0, end=len(card_text("round-cap").encode()))
        self.assertEqual(obj["end"], 967)
        bind("round-cap", bundle, (search, obj), pin)
        for name, plan, body in (("track-cap", search, obj),
                                 ("round-cap", dict(search, match="partial"), obj),
                                 ("round-cap", dict(search, planRoot="other"), obj),
                                 ("round-cap", search, dict(obj, start=1)),
                                 ("round-cap", search, dict(obj, objectId="other"))):
            with self.assertRaises(ValueError):
                bind(name, bundle, (plan, body), pin)
