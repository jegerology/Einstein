"""Optional durable AI scheduling metadata; never stores prompts or dispatches.

Caller owns a dedicated SQLite database, authenticates applications and grants,
and must establish exclusive worker ownership before restart recovery.
"""
from contextlib import contextmanager
import re

_ID = re.compile(r'[a-z][a-z0-9_-]{0,63}')
_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}')
_SHA = re.compile(r'[a-f0-9]{64}')
MAX_PENDING = 32
MAX_PER_APP = 4
MAX_RECORDS = 10000


def _matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _scope(scope):
    return (type(scope) is tuple and len(scope) == 4
            and _matches(_ID, scope[0]) and _matches(_ID, scope[1])
            and _matches(_MODEL, scope[2]) and _matches(_SHA, scope[3]))


def _authorized(scope, grants):
    if not _scope(scope) or type(grants) is not frozenset or len(grants) > 256 or not all(_scope(g) for g in grants):
        raise ValueError('invalid scope or policy')
    return scope in grants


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
        db.execute("""CREATE TABLE IF NOT EXISTS ai_jobs (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
            app TEXT NOT NULL, workspace TEXT NOT NULL, model TEXT NOT NULL, digest TEXT NOT NULL,
            request_digest TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('queued','running','unknown','succeeded','failed','cancelled')),
            claim TEXT UNIQUE, evidence TEXT)""")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ai_single_active ON ai_jobs((1)) WHERE state IN ('running','unknown')")


def enqueue(db, job, scope, request_digest, *, grants, confirmed=False):
    if not _matches(_ID,job) or not _matches(_SHA,request_digest):
        raise ValueError('invalid job')
    if confirmed is not True or not _authorized(scope,grants):
        return 'authorization-required'
    with _transaction(db):
        old = db.execute('SELECT app,workspace,model,digest,request_digest FROM ai_jobs WHERE id=?',(job,)).fetchone()
        if old is not None:
            return 'duplicate' if old == (*scope,request_digest) else 'id-conflict'
        if db.execute('SELECT COUNT(*) FROM ai_jobs').fetchone()[0] >= MAX_RECORDS:
            return 'history-capacity'
        predicate = "state IN ('queued','running','unknown')"
        if db.execute('SELECT COUNT(*) FROM ai_jobs WHERE '+predicate).fetchone()[0]>=MAX_PENDING:
            return 'queue-full'
        if db.execute('SELECT COUNT(*) FROM ai_jobs WHERE '+predicate+' AND app=?',(scope[0],)).fetchone()[0]>=MAX_PER_APP:
            return 'app-quota'
        db.execute("INSERT INTO ai_jobs(id,app,workspace,model,digest,request_digest,state) VALUES (?,?,?,?,?,?,'queued')",
                   (job,*scope,request_digest))
        return 'queued'


def claim_next(db, claim, *, grants, confirmed=False, expected=None):
    if not _matches(_ID,claim):
        raise ValueError('invalid claim')
    if expected is not None and (type(expected) is not tuple or len(expected) != 3
            or not _matches(_ID,expected[0]) or not _scope(expected[1]) or not _matches(_SHA,expected[2])):
        raise ValueError('invalid expected job')
    if confirmed is not True:
        return {'status':'confirmation-required'}
    if type(grants) is not frozenset or len(grants)>256 or not all(_scope(g) for g in grants):
        raise ValueError('invalid policy')
    with _transaction(db):
        if db.execute("SELECT 1 FROM ai_jobs WHERE state IN ('running','unknown')").fetchone():
            return {'status':'busy-or-unresolved'}
        if db.execute('SELECT 1 FROM ai_jobs WHERE claim=?',(claim,)).fetchone():
            return {'status':'claim-reused'}
        row=db.execute("SELECT id,app,workspace,model,digest,request_digest FROM ai_jobs WHERE state='queued' ORDER BY seq LIMIT 1").fetchone()
        if row is None:
            return {'status':'empty'}
        job,app,workspace,model,digest,request_digest=row
        scope=(app,workspace,model,digest)
        if not _scope(scope) or not _matches(_ID,job) or not _matches(_SHA,request_digest):
            return {'status':'invalid-record'}
        if scope not in grants:
            return {'status':'authorization-required','job':job}
        if expected is not None and expected != (job,scope,request_digest):
            return {'status':'request-mismatch'}
        db.execute("UPDATE ai_jobs SET state='running',claim=? WHERE id=? AND state='queued'",(claim,job))
        return {'status':'claimed-not-dispatched','job':job,'scope':scope,'request_digest':request_digest}


def finish(db, job, claim, outcome):
    if not _matches(_ID,job) or not _matches(_ID,claim) or outcome not in ('succeeded','failed','unknown'):
        raise ValueError('invalid outcome')
    with _transaction(db):
        n=db.execute("UPDATE ai_jobs SET state=? WHERE id=? AND claim=? AND state='running'",(outcome,job,claim)).rowcount
        return 'recorded' if n==1 else 'no-match'


def cancel_queued(db, job, *, scope, grants, confirmed=False):
    if not _matches(_ID,job):
        raise ValueError('invalid job')
    if confirmed is not True or not _authorized(scope,grants):
        return 'authorization-required'
    with _transaction(db):
        n=db.execute("UPDATE ai_jobs SET state='cancelled' WHERE id=? AND app=? AND workspace=? AND model=? AND digest=? AND state='queued'",
                     (job,*scope)).rowcount
        return 'recorded' if n==1 else 'no-match'


def recover_after_exclusive_restart(db, *, confirmed=False):
    if confirmed is not True:
        raise ValueError('exclusive ownership confirmation required')
    with _transaction(db):
        return db.execute("UPDATE ai_jobs SET state='unknown' WHERE state='running'").rowcount


def reconcile(db, job, claim, outcome, evidence, *, confirmed=False):
    if not _matches(_ID,job) or not _matches(_ID,claim) or outcome not in ('succeeded','failed') or not _matches(_SHA,evidence):
        raise ValueError('invalid evidence reference')
    if confirmed is not True:
        return 'review-required'
    with _transaction(db):
        n=db.execute("UPDATE ai_jobs SET state=?,evidence=? WHERE id=? AND claim=? AND state='unknown'",
                     (outcome,evidence,job,claim)).rowcount
        return 'recorded' if n==1 else 'no-match'
