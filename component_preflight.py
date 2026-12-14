"""Pure E0 metadata preflight; never loads, trusts or executes a component."""
import re
from collections import Counter

IDENTITY = re.compile(r"[a-z][a-z0-9_-]{0,63}")
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
KINDS = frozenset({"application", "plugin", "tool", "provider", "environment", "workflow", "external-app"})
FIELDS = frozenset({"id", "version", "core_api", "kind"})


def _matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def inspect_catalog(entries):
    """Return one result per entry, never granting trust or execution rights."""
    if type(entries) is not list or len(entries) > 1024:
        raise ValueError("invalid catalog envelope")
    ids = Counter(e["id"] for e in entries if type(e) is dict and _matches(IDENTITY, e.get("id")))
    results = []
    for index, entry in enumerate(entries):
        reason = "invalid-metadata"
        if type(entry) is dict and _matches(IDENTITY, entry.get("id")):
            if ids[entry["id"]] > 1:
                reason = "duplicate-id"
            elif (set(entry) == FIELDS and _matches(VERSION, entry["version"])
                  and type(entry["core_api"]) is int and entry["core_api"] >= 1
                  and type(entry["kind"]) is str and entry["kind"] in KINDS):
                reason = "review-required" if entry["core_api"] == 1 else "incompatible-api"
        results.append({"index": index, "status": reason, "execution_allowed": False})
    return results
