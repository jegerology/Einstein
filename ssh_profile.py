"""Offline SSH profile validation only; never reads config, secrets or invokes SSH."""
import base64
import binascii
import re

_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_FINGERPRINT = re.compile(r"SHA256:[A-Za-z0-9+/]{43}")


def _matches(rx, value):
    return type(value) is str and rx.fullmatch(value) is not None


def _fingerprint(value):
    if not _matches(_FINGERPRINT, value):
        return False
    encoded = value[7:]
    try:
        raw = base64.b64decode(encoded + "=", validate=True)
    except (ValueError, binascii.Error):
        return False
    return len(raw) == 32 and base64.b64encode(raw).decode("ascii").rstrip("=") == encoded


def plan_profile(profile):
    result = {"status": "invalid", "connection_allowed": False, "execute_allowed": False}
    if (type(profile) is not dict or set(profile) != {"schema", "profile_id", "ssh_alias", "host_key_sha256", "backend", "enabled"}
            or type(profile["schema"]) is not int or profile["schema"] != 1
            or not _matches(_ID, profile["profile_id"])
            or not _matches(_ALIAS, profile["ssh_alias"])
            or not _fingerprint(profile["host_key_sha256"])
            or type(profile["backend"]) is not str or profile["backend"] not in ("manual", "worker", "slurm")
            or type(profile["enabled"]) is not bool):
        return result
    return {**result, "status": "approval-required" if profile["enabled"] else "disabled"}
