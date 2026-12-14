"""SQLite CAS journal for synthetic component metadata, not executable activation."""
import re
import sqlite3

_SHA = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")


def _check(pattern, value):
    if type(value) is not str or not pattern.fullmatch(value):
        raise ValueError("invalid identity")


def initialize(db):
    if db.in_transaction:
        raise ValueError("transaction already open")
    db.execute("CREATE TABLE IF NOT EXISTS activation_state (id TEXT PRIMARY KEY, digest TEXT NOT NULL, generation INTEGER NOT NULL CHECK(generation>=0))")
    db.commit()


def switch(db, component_id, expected_generation, candidate, *, trusted, revoked, verified):
    """Caller owns DB and trusted policy inputs. No file, process or package changes.

    verified/trusted/revoked are externally established sets, not manifest claims.
    Production must bind them to component, platform and immutable evidence.
    """
    _check(_ID, component_id)
    _check(_SHA, candidate)
    if type(expected_generation) is not int or not -1 <= expected_generation < 2**63-1:
        raise ValueError("invalid generation")
    for group in (trusted, revoked, verified):
        if type(group) is not frozenset:
            raise ValueError("invalid policy")
        for digest in group:
            _check(_SHA, digest)
    if candidate not in trusted or candidate not in verified or candidate in revoked:
        return "hold"
    if db.in_transaction:
        raise ValueError("transaction already open")
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("SELECT digest, generation FROM activation_state WHERE id=?", (component_id,)).fetchone()
        actual = -1 if row is None else row[1]
        if actual != expected_generation:
            db.rollback()
            return "stale"
        if row is not None and row[0] == candidate:
            db.rollback()
            return "unchanged"
        if row is None:
            db.execute("INSERT INTO activation_state VALUES (?, ?, 0)", (component_id, candidate))
        else:
            db.execute("UPDATE activation_state SET digest=?, generation=? WHERE id=?", (candidate, actual+1, component_id))
        db.commit()
        return "recorded"
    except BaseException:
        db.rollback()
        raise
