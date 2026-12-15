"""Owner-local, one-time consent for pinned diagnostic maintenance.

Explicitly initialized separate store, fixed current archive digest, bounded
interval and durable claim. No production permission, scheduler or automatic
retry of an uncertain result. A changed pin requires fresh consent.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import uuid

from instance_guard import workspace_instance
import installed_runtime as runtime
from runtime_bootstrap import candidate

MODES=('manual','offline','online')
_MIN_INTERVAL=3600
_MAX_INTERVAL=30*86400
_MAX=2**63-1


def _int(v):
    return type(v) is int and 0<=v<_MAX


def _connect(root):
    return runtime._connect(root)


def _row(db):
    row=db.execute('SELECT revision,mode,interval,archive_sha,last_slot,attempt,state FROM maintenance_policy WHERE id=1').fetchone()
    if row is None:
        raise ValueError('policy missing')
    rev,mode,interval,sha,last,attempt,state=row
    if (not _int(rev) or mode not in MODES or type(interval) is not int
            or not _MIN_INTERVAL<=interval<=_MAX_INTERVAL
            or type(sha) is not str or not runtime.SHA.fullmatch(sha)
            or (last is not None and not _int(last))
            or state not in ('idle','claimed','unknown')
            or (state=='idle' and attempt is not None)
            or (state!='idle' and (last is None or type(attempt) is not str or
                                     not runtime.GEN.fullmatch(attempt)))):
        raise ValueError('invalid policy state')
    return row


def _report(row):
    rev,mode,interval,sha,last,attempt,state=row
    return {'revision':rev,'mode':mode,'interval':interval,'archive_sha256':sha,
            'last_attempt':last,'attempt':attempt,'state':state}


def initialize(directory,*,confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit diagnostic policy setup required')
    root=runtime._root(directory)
    with workspace_instance(root),closing(_connect(root)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS maintenance_policy (id INTEGER PRIMARY KEY CHECK(id=1), '
                   'revision INTEGER NOT NULL, mode TEXT NOT NULL, interval INTEGER NOT NULL, '
                   'archive_sha TEXT NOT NULL,last_slot INTEGER,attempt TEXT,state TEXT NOT NULL)')
        db.execute("INSERT OR IGNORE INTO maintenance_policy VALUES (1,0,'manual',86400,?,NULL,NULL,'idle')",
                   (candidate()['sha256'],))
        return _report(_row(db))


def read(directory):
    root=runtime._root(directory)
    with workspace_instance(root),closing(_connect(root)) as db:
        return _report(_row(db))


def configure(directory,revision,*,mode,interval,confirmed=False):
    if (confirmed is not True or not _int(revision) or revision>=_MAX-2 or mode not in MODES
            or type(interval) is not int or not _MIN_INTERVAL<=interval<=_MAX_INTERVAL):
        raise ValueError('invalid explicit policy change')
    root=runtime._root(directory)
    with workspace_instance(root),closing(_connect(root)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        old=_row(db)
        if old[0]!=revision:
            return {'status':'stale'}
        if old[6]!='idle':
            return {'status':'reconcile-required'}
        sha=candidate()['sha256']
        if old[1:4]==(mode,interval,sha):
            return {'status':'unchanged','policy':_report(old)}
        # Preserve last attempt; editing settings cannot force a repeated run.
        # A real configuration change invalidates any prior independent background grant.
        if _background_table(db):
            db.execute('DELETE FROM maintenance_background WHERE id=1')
        db.execute('UPDATE maintenance_policy SET revision=revision+1,mode=?,interval=?,archive_sha=? WHERE id=1',
                   (mode,interval,sha))
        return {'status':'recorded','policy':_report(_row(db))}


def _claim(directory,*,now,safe_mode=False,manual_online=None,background=False):
    if (not _int(now) or type(safe_mode) is not bool or type(background) is not bool
            or (manual_online is not None and type(manual_online) is not bool)
            or (background and manual_online is not None)):
        raise ValueError('invalid clock or safe mode')
    root=runtime._root(directory)
    with workspace_instance(root),closing(_connect(root)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row=_row(db)
        rev,mode,interval,sha,last,attempt,state=row
        if state!='idle':
            return {'status':'reconcile-required'}
        if rev>=_MAX-2:
            return {'status':'revision-budget-hold'}
        if safe_mode or (mode=='manual' and manual_online is None):
            return {'status':'disabled'}
        if sha!=candidate()['sha256']:
            return {'status':'consent-required'}
        if background and not _background_enabled(db,row):
            return {'status':'background-consent-required'}
        if last is not None and now<last:
            return {'status':'clock-regressed'}
        if manual_online is None and last is not None and now-last<interval:
            return {'status':'not-due'}
        token='g-'+uuid.uuid4().hex
        db.execute("UPDATE maintenance_policy SET revision=revision+1,last_slot=?,attempt=?,state='claimed' WHERE id=1",
                   (now,token))
        return {'status':'claimed','attempt':token,'online':mode=='online' if manual_online is None else manual_online,'archive_sha256':sha}



def _background_table(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='maintenance_background'").fetchone() is not None


def _background_enabled(db,row):
    if not _background_table(db):
        return False
    grant=db.execute('SELECT mode,interval,archive_sha FROM maintenance_background WHERE id=1').fetchone()
    # Offline only for this diagnostic background route; foreground online
    # permission never implies unattended downloading.
    return row[1]=='offline' and grant==row[1:4]


def background_status(directory):
    root=runtime._root(directory)
    with workspace_instance(root),closing(_connect(root)) as db:
        row=_row(db)
        return {'status':'available','policy':_report(row),
                'background_authorized':_background_enabled(db,row),
                'os_registration':False}


def configure_background(directory,revision,*,enabled,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','os_registration':False}
    if not _int(revision) or revision>=_MAX-2 or type(enabled) is not bool:
        raise ValueError('invalid background permission request')
    root=runtime._root(directory)
    with workspace_instance(root),closing(_connect(root)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row=_row(db)
        if row[0]!=revision:
            return {'status':'stale','os_registration':False}
        if enabled and (row[6]!='idle' or row[1]!='offline' or row[3]!=candidate()['sha256']):
            return {'status':'policy-hold','os_registration':False}
        current=_background_enabled(db,row)
        if enabled and current:
            return {'status':'unchanged','policy':_report(row),'background_authorized':True,'os_registration':False}
        if not enabled and not _background_table(db):
            return {'status':'unchanged','policy':_report(row),'background_authorized':False,'os_registration':False}
        if enabled:
            db.execute('CREATE TABLE IF NOT EXISTS maintenance_background (id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT NOT NULL, interval INTEGER NOT NULL, archive_sha TEXT NOT NULL)')
            db.execute('INSERT OR REPLACE INTO maintenance_background VALUES (1,?,?,?)',row[1:4])
        else:
            # Revocation can proceed even with a claimed/unknown operation;
            # it prevents new claims, not cancellation of the active operation.
            if db.execute('DELETE FROM maintenance_background WHERE id=1').rowcount==0:
                return {'status':'unchanged','policy':_report(row),'background_authorized':False,'os_registration':False}
        db.execute('UPDATE maintenance_policy SET revision=revision+1 WHERE id=1')
        return {'status':'recorded','policy':_report(_row(db)),
                'background_authorized':enabled,'os_registration':False}


def background_tick(directory,*,now,safe_mode=False,revoked=frozenset()):
    runtime._check_revoked(revoked)
    return _execute(directory,_claim(directory,now=now,safe_mode=safe_mode,background=True),revoked)


def claim(directory,*,now,safe_mode=False):
    return _claim(directory,now=now,safe_mode=safe_mode)


def finish(directory,attempt,*,known):
    if type(known) is not bool or type(attempt) is not str or not runtime.GEN.fullmatch(attempt):
        raise ValueError('invalid completion')
    root=runtime._root(directory)
    with workspace_instance(root),closing(_connect(root)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row=_row(db)
        if row[6]!='claimed' or row[5]!=attempt:
            return {'status':'stale'}
        db.execute('UPDATE maintenance_policy SET revision=revision+1,attempt=?,state=? WHERE id=1',
                   (None if known else attempt,'idle' if known else 'unknown'))
        return {'status':'recorded' if known else 'reconcile-required'}


def tick(directory,*,now,safe_mode=False,revoked=frozenset()):
    """One explicitly invoked foreground diagnostic cycle. No timer is installed."""
    runtime._check_revoked(revoked)
    return _execute(directory,claim(directory,now=now,safe_mode=safe_mode),revoked)


def manual_tick(directory,*,now,online=False,confirmed=False,revoked=frozenset()):
    """Explicit manual action uses the same durable claim as periodic work."""
    if confirmed is not True or type(online) is not bool:
        raise ValueError('explicit manual confirmation required')
    runtime._check_revoked(revoked)
    return _execute(directory,_claim(directory,now=now,manual_online=online),revoked)


def _execute(directory,reservation,revoked):
    if reservation['status']!='claimed':
        return reservation
    token=reservation['attempt']
    try:
        result=runtime.ensure(directory,confirmed=True,online=reservation['online'],revoked=revoked)
    except Exception:
        finish(directory,token,known=False)
        return {'status':'reconcile-required'}
    # A returned known outcome has consumed this interval. Unknown outcomes
    # block all later claims, even after the process restarts.
    known=result.get('status') in ('healthy','activated','revoked','offline-unavailable',
        'cache-held','generation-budget-hold','stage-failed','confirmation-required')
    ack=finish(directory,token,known=known)
    if ack['status']!='recorded':
        return {'status':'reconcile-required'}
    return {'status':'completed','maintenance':result}
