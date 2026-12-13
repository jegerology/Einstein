"""Evidence completeness only; never approves or executes a component."""
import re

_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_SHA = re.compile(r"[a-f0-9]{64}")
_VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
REQUIRED = ("source", "license", "sbom", "provenance", "smoke", "negative", "offline", "rollback")


def _matches(rx, value):
    return type(value) is str and rx.fullmatch(value) is not None


def review_record(record):
    fields = {"id", "version", "platform", "artifact_sha256", "evidence"}
    if (type(record) is not dict or set(record) != fields
            or not _matches(_ID, record["id"])
            or not _matches(_VERSION, record["version"])
            or not _matches(_ID, record["platform"])
            or not _matches(_SHA, record["artifact_sha256"])
            or type(record["evidence"]) is not dict
            or not set(record["evidence"]) <= set(REQUIRED)
            or any(not _matches(_SHA, value) for value in record["evidence"].values())):
        return {"status": "invalid", "execution_allowed": False}
    missing = [key for key in REQUIRED if key not in record["evidence"]]
    return {"status": "hold" if missing else "independent-review-required",
            "missing": missing, "execution_allowed": False}
