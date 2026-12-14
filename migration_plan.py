"""Portable metadata preflight only; no data transfer or installation."""
import re

_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_SHA = re.compile(r"[0-9a-f]{64}")
_VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")


def _match(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys.split()):
        raise ValueError("invalid migration metadata")


def migration_plan(manifest):
    _exact(manifest, "schema components snapshots preferences")
    if type(manifest["schema"]) is not int or manifest["schema"] != 1:
        raise ValueError("unsupported schema")
    components, snapshots = manifest["components"], manifest["snapshots"]
    if type(components) is not list or type(snapshots) is not list or len(components) + len(snapshots) > 1024:
        raise ValueError("invalid inventory")
    prefs = manifest["preferences"]
    _exact(prefs, "theme language")
    if type(prefs["theme"]) is not str or prefs["theme"] not in ("system", "light", "dark"):
        raise ValueError("invalid theme")
    if type(prefs["language"]) is not str or prefs["language"] not in ("system", "zh-CN", "en"):
        raise ValueError("invalid language")
    seen = set()
    for component in components:
        _exact(component, "id version lock_sha256")
        if (not _match(_ID, component["id"]) or component["id"] in seen
                or not _match(_VERSION, component["version"]) or not _match(_SHA, component["lock_sha256"])):
            raise ValueError("invalid component")
        seen.add(component["id"])
    seen = set()
    counts = {"backup_claims": 0, "references_only": 0}
    for snapshot in snapshots:
        _exact(snapshot, "id host_id inventory_sha256 storage")
        if (not _match(_ID, snapshot["id"]) or not _match(_ID, snapshot["host_id"])
                or not _match(_SHA, snapshot["inventory_sha256"]) or type(snapshot["storage"]) is not str
                or snapshot["storage"] not in ("backup", "reference")):
            raise ValueError("invalid snapshot")
        key = (snapshot["host_id"], snapshot["id"])
        if key in seen:
            raise ValueError("duplicate snapshot")
        seen.add(key)
        counts["backup_claims" if snapshot["storage"] == "backup" else "references_only"] += 1
    return {"status": "review-required", "components": len(components), **counts,
            "requires_device_reauthorization": True, "autostart": False, "restore_allowed": False}
