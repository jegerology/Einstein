"""Durable check claims; never dispatches tasks or silently retries unknown work."""
import re
from contextlib import contextmanager

_ID = re.compile(r'[a-z][a-z0-9_-]{0,63}')
_MAX = 2**63 - 1


def _id(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _slot(value):
    return type(value) is int and 0 <= value <= _MAX


@contextmanager
def _transaction(db):
    if db.in_transaction:
        raise ValueError('caller transaction active')
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(db):
    with _transaction(db):
        db.execute('''CREATE TABLE IF NOT EXISTS check_claims (
            job TEXT NOT NULL, slot INTEGER NOT NULL, claim TEXT NOT NULL UNIQUE,
            state TEXT NOT NULL CHECK(state IN ('claimed','unknown','succeeded','failed')),
            PRIMARY KEY(job,slot))''')
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_open_check ON check_claims(job) WHERE state IN ('claimed','unknown')")


def claim(db, job, slot, claim_id):
    if not _id(job) or not _slot(slot) or not _id(claim_id):
        raise ValueError('invalid claim')
    with _transaction(db):
        previous = db.execute('SELECT MAX(slot) FROM check_claims WHERE job=?', (job,)).fetchone()[0]
        if previous is not None and slot <= previous:
            return 'already-claimed-or-stale'
        if db.execute("SELECT 1 FROM check_claims WHERE job=? AND state IN ('claimed','unknown')", (job,)).fetchone():
            return 'blocked-unresolved'
        if db.execute('SELECT 1 FROM check_claims WHERE claim=?', (claim_id,)).fetchone():
            return 'claim-id-reused'
        db.execute("INSERT INTO check_claims VALUES (?,?,?,'claimed')", (job,slot,claim_id))
        return 'recorded'


def finish(db, job, slot, claim_id, outcome):
    if not _id(job) or not _slot(slot) or not _id(claim_id) or type(outcome) is not str or outcome not in ('succeeded','failed','unknown'):
        raise ValueError('invalid outcome')
    with _transaction(db):
        changed = db.execute("UPDATE check_claims SET state=? WHERE job=? AND slot=? AND claim=? AND state='claimed'", (outcome,job,slot,claim_id)).rowcount
        return 'recorded' if changed == 1 else 'no-match'


def recover_after_exclusive_restart(db):
    """Caller MUST establish exclusive ownership and no active worker first."""
    with _transaction(db):
        return db.execute("UPDATE check_claims SET state='unknown' WHERE state='claimed'").rowcount


def reconcile_unknown(db, job, slot, claim_id, outcome, evidence_sha256, *, confirmed=False):
    """Record a caller-reviewed outcome, not proof or authorization to dispatch.

    Caller must authenticate the reviewer and evidence and verify no active worker.
    Evidence digest is a reference; this function does not retrieve its contents.
    """
    if (not _id(job) or not _slot(slot) or not _id(claim_id)
            or type(outcome) is not str or outcome not in ('succeeded','failed')
            or type(evidence_sha256) is not str or not re.fullmatch(r'[a-f0-9]{64}', evidence_sha256)
            or type(confirmed) is not bool):
        raise ValueError('invalid reconciliation')
    if not confirmed:
        return 'review-required'
    with _transaction(db):
        db.execute('''CREATE TABLE IF NOT EXISTS check_reconciliations (
            claim TEXT PRIMARY KEY, job TEXT NOT NULL, slot INTEGER NOT NULL,
            outcome TEXT NOT NULL CHECK(outcome IN ('succeeded','failed')),
            evidence_sha256 TEXT NOT NULL)''')
        changed = db.execute("UPDATE check_claims SET state=? WHERE job=? AND slot=? AND claim=? AND state='unknown'", (outcome,job,slot,claim_id)).rowcount
        if changed != 1:
            return 'no-match'
        db.execute('INSERT INTO check_reconciliations VALUES (?,?,?,?,?)', (claim_id,job,slot,outcome,evidence_sha256))
        return 'recorded'
