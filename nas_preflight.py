"""Pure backup destination gate; observations are not authentication."""
import re

_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")


def _identity(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _record(value, fields):
    return type(value) is dict and set(value) == set(fields.split())


def assess_destination(profile, observation):
    """No filesystem/network access; never grants permission to write."""
    status = "invalid"
    if (_record(profile, "enabled target_id protocol repository_id")
            and type(profile["enabled"]) is bool
            and _identity(profile["target_id"])
            and _identity(profile["repository_id"])
            and type(profile["protocol"]) is str
            and profile["protocol"] in ("smb", "nfs", "sftp")):
        if not profile["enabled"]:
            status = "disabled"
        elif (_record(observation, "state target_id repository_id writable")
              and type(observation["state"]) is str
              and observation["state"] in ("offline", "unmounted", "observed")
              and type(observation["writable"]) is bool
              and (observation["target_id"] is None or _identity(observation["target_id"]))
              and (observation["repository_id"] is None or _identity(observation["repository_id"]))):
            if observation["state"] != "observed":
                status = "deferred"
            elif any(observation[k] != profile[k] for k in ("target_id", "repository_id")):
                status = "identity-mismatch"
            elif not observation["writable"]:
                status = "read-only"
            else:
                status = "review-required"
    return {"status": status, "write_allowed": False, "fallback_allowed": False}
