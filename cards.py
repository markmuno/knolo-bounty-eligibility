"""The host selects an exact question and source. Retrieved cards are data only."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
QUESTIONS = {
    "clock-check": "entry window",
    "entry-rights": "entrant disclosure",
    "snapshot": "sealed prefix",
    "round-cap": "round exclusivity",
    "track-cap": "track independence",
    "work-left": "pending reviews",
    "ask-next": "decisive question",
    "receipt-check": "receipt substitution",
}
CONTROL = "lunar cartography"
KEYS = {"round": ["entrant"], "track": ["entrant", "track"]}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source(name):
    require(name in QUESTIONS, "unrecognized card")
    return (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def card_text(name):
    body = source(name)
    lines = body.count("\n") + 1
    return f"source: skills/{name}/SKILL.md\nlocator: lines 1-{lines}\n\n{body.strip()}"


def check_card(name, text):
    """Require the exact source label and Box locator, even without a source tree."""
    require(name in QUESTIONS and type(text) is str, "unknown card")
    prefix = f"source: skills/{name}/SKILL.md\nlocator: lines 1-"
    require(text.startswith(prefix), "wrong policy card")
    location, separator, body = text[len(prefix):].partition("\n\n")
    require(separator and body.strip() and location == str(body.count("\n") + 2),
            "invalid card locator")


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "duplicate JSON field")
        obj[key] = value
    return obj


def allocation_key(profile, text):
    """Refuse a valid but unrelated card or a rule outside the two supported keys."""
    require(profile in KEYS, "unknown profile")
    check_card(profile + "-cap", text)
    record = re.findall(r"^`(\{.*\})`$", text, re.MULTILINE)
    require(len(record) == 1, "need exactly one rule")
    rule = json.loads(record[0], object_pairs_hook=unique)
    require(rule == {"profile": profile, "key": KEYS[profile]}, "unsupported rule")
    return tuple(rule["key"])
