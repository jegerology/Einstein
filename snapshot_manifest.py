"""E1 portable snapshot metadata and in-memory byte verification, not restore."""
import hashlib
import re

_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_SEG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}")
_SHA = re.compile(r"[a-f0-9]{64}")
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{i}" for p in ("COM", "LPT") for i in range(10)}


def _matches(rx, value):
    return type(value) is str and rx.fullmatch(value) is not None


def _exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys.split()):
        raise ValueError("invalid fields")


def _path(value):
    if type(value) is not str or len(value) > 240:
        raise ValueError("invalid relative path")
    parts = value.split("/")
    if any(not _matches(_SEG, p) or p.endswith(".") or p.split(".")[0].upper() in _RESERVED for p in parts):
        raise ValueError("invalid relative path")
    return value.lower()


def validate_manifest(manifest):
    _exact(manifest, "schema snapshot_id host_id files references")
    if type(manifest["schema"]) is not int or manifest["schema"] != 1:
        raise ValueError("unsupported schema")
    if not all(_matches(_ID, manifest[k]) for k in ("snapshot_id", "host_id")):
        raise ValueError("invalid identity")
    files, refs = manifest["files"], manifest["references"]
    if type(files) is not list or type(refs) is not list or len(files) + len(refs) > 4096:
        raise ValueError("invalid inventory")
    paths, total = set(), 0
    for item in files:
        _exact(item, "path size sha256")
        path = _path(item["path"])
        if path in paths:
            raise ValueError("duplicate path")
        paths.add(path)
        size = item["size"]
        if type(size) is not int or not 0 <= size <= 2**63 - 1 or not _matches(_SHA, item["sha256"]):
            raise ValueError("invalid byte metadata")
        total += size
        if total > 2**63 - 1:
            raise ValueError("inventory size overflow")
    for path in paths:
        parts = path.split("/")
        if any("/".join(parts[:i]) in paths for i in range(1, len(parts))):
            raise ValueError("file-directory collision")
    seen = set()
    for item in refs:
        _exact(item, "id")
        if not _matches(_ID, item["id"]) or item["id"] in seen:
            raise ValueError("invalid reference")
        seen.add(item["id"])
    return {"status": "metadata-only", "files": len(files), "references_not_backed_up": len(refs), "bytes": total}


def verify_bytes(manifest, contents):
    """Verify exact supplied byte set; does not prove authenticity or restore safety."""
    result = validate_manifest(manifest)
    if type(contents) is not dict or set(contents) != {i["path"] for i in manifest["files"]}:
        raise ValueError("byte inventory mismatch")
    for item in manifest["files"]:
        data = contents[item["path"]]
        if type(data) is not bytes or len(data) != item["size"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("byte verification failed")
    return {**result, "status": "supplied-bytes-verified"}
