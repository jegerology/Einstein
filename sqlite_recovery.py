"""Host-owned SQLite snapshot and non-overwriting recovery reference.

Caller must own an exclusive trusted destination directory and an approved source.
Not a generic filesystem sandbox, crash-durable backup service or encryption engine.
"""
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time

_MAX_BYTES = 64 * 1024 * 1024
_SHA = re.compile(r"[0-9a-f]{64}")


def _verify_db(path):
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    db = sqlite3.connect(uri, uri=True)
    try:
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("database integrity check failed")
    finally:
        db.close()


def _copy_verified(source, target=None):
    digest, size = hashlib.sha256(), 0
    with open(source, "rb") as stream:
        while chunk := stream.read(65536):
            size += len(chunk)
            if size > _MAX_BYTES:
                raise ValueError("reference size limit")
            digest.update(chunk)
            if target is not None:
                target.write(chunk)
    return digest.hexdigest()


def _publish(staged, destination):
    # Same-filesystem hard link is atomic and refuses an existing destination.
    # No fallback to overwrite if linking is unsupported.
    with staged.open("rb+") as stream:
        os.fsync(stream.fileno())
    os.link(staged, destination)


def create_snapshot(source, destination):
    if source.in_transaction:
        raise ValueError("source transaction must be settled by host")
    destination = Path(destination)
    deadline = time.monotonic() + 5

    def progress(status, remaining, total):
        if time.monotonic() > deadline or total * page_size > _MAX_BYTES:
            raise ValueError("snapshot budget exceeded")

    page_size = source.execute("PRAGMA page_size").fetchone()[0]
    with tempfile.TemporaryDirectory(prefix=".einstein-stage-", dir=destination.parent) as root:
        staged = Path(root) / "snapshot.sqlite"
        db = sqlite3.connect(staged)
        try:
            source.backup(db, pages=64, progress=progress, sleep=0.01)
        finally:
            db.close()
        digest = _copy_verified(staged)
        _verify_db(staged)
        _publish(staged, destination)
    return digest


def restore_snapshot(source, destination, expected_sha256):
    if type(expected_sha256) is not str or not _SHA.fullmatch(expected_sha256):
        raise ValueError("invalid trusted digest")
    destination = Path(destination)
    with tempfile.TemporaryDirectory(prefix=".einstein-stage-", dir=destination.parent) as root:
        staged = Path(root) / "restore.sqlite"
        with staged.open("xb") as target:
            actual = _copy_verified(source, target)
        if actual != expected_sha256:
            raise ValueError("snapshot digest mismatch")
        _verify_db(staged)
        _publish(staged, destination)
    return actual
