"""Offline reference implementation. No installation or transfer side effects."""
import argparse
import hashlib
import json
import re
import sys
from copy import deepcopy
from pathlib import Path

CAPABILITIES = json.loads((Path(__file__).parent / "contracts/capabilities-v1.json").read_text())
KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")
DIGEST = re.compile(r"[a-f0-9]{64}")
REPO = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+")
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")


def valid(rx, value):
    return isinstance(value, str) and rx.fullmatch(value) is not None


def exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys.split()):
        raise ValueError("unexpected fields")


def preview(payload):
    exact(payload, "protocol source text")
    if type(payload["protocol"]) is not int or payload["protocol"] != 1:
        raise ValueError("unsupported protocol")
    src = payload["source"]
    exact(src, "library item attachment page")
    if any(not valid(KEY, src[k]) for k in ("library", "item", "attachment")):
        raise ValueError("expected source identifiers, not paths")
    if type(src["page"]) is not int or not 1 <= src["page"] <= 100000:
        raise ValueError("invalid physical page")
    text = payload["text"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty selection")
    raw = text.encode("utf-8", errors="strict")
    if len(raw) > 16384:
        raise ValueError("selection exceeds limit")
    return {"status": "preview-only", "source": deepcopy(src),
            "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def version(value):
    if not valid(VERSION, value):
        raise ValueError("updates require an exact stable version")
    return tuple(map(int, value.split(".")))


def update_plan(installed, candidates, pins):
    """Evaluate owner-supplied local metadata; never inspect or open an artifact."""
    exact(installed, "id version host_api platform")
    if not valid(KEY, installed["id"]) or not valid(KEY, installed["platform"]):
        raise ValueError("invalid identity")
    if type(installed["host_api"]) is not int or installed["host_api"] < 1:
        raise ValueError("invalid host API")
    current = version(installed["version"])
    eligible = []
    seen = set()
    for c in candidates:
        exact(c, "id version host_api platform repository sha256")
        ver = version(c["version"])
        if c["id"] != installed["id"] or c["platform"] != installed["platform"]:
            continue
        if type(c["host_api"]) is not int or c["host_api"] != installed["host_api"]:
            continue
        if not valid(REPO, c["repository"]) or not valid(DIGEST, c["sha256"]):
            raise ValueError("malformed release identity")
        if ver <= current:
            continue
        key = (c["id"], c["platform"], c["version"])
        if key in seen:
            raise ValueError("ambiguous release")
        seen.add(key)
        trusted = pins.get("/".join(key))
        if trusted != {"repository": c["repository"], "sha256": c["sha256"]}:
            continue
        eligible.append((ver, c))
    chosen = deepcopy(max(eligible, key=lambda v: v[0])[1]) if eligible else None
    return {"status": "review-required" if chosen else "no-compatible-pinned-update",
            "installed": installed["version"], "candidate": chosen}


def read_bounded():
    data = sys.stdin.buffer.read(131073)
    if len(data) > 131072:
        raise ValueError("input exceeds limit")
    def unique(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError("duplicate JSON field")
            result[name] = value
        return result
    return json.loads(data, object_pairs_hook=unique)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("operation", choices=("capabilities", "preview", "update-plan"))
    cmd = p.parse_args().operation
    try:
        if cmd == "capabilities":
            result = CAPABILITIES
        elif cmd == "preview":
            result = preview(read_bounded())
        else:
            data = read_bounded()
            exact(data, "installed candidates pins")
            if type(data["candidates"]) is not list or type(data["pins"]) is not dict:
                raise ValueError("invalid update inputs")
            result = update_plan(**data)
        print(json.dumps(result))
    except (ValueError, RecursionError):
        print('{"status":"rejected"}', file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
