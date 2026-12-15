"""Explicit closed-workspace V6 SQLite copy, preserving all recognized history.

No activation, no migration of external runtime/index/model files. Caller must
stop all non-cooperating writers and own trusted private local directories.
The desktop's advisory lock protects against another cooperative desktop.
"""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile

import workspace_admin as admin
import settings_store
import task_ledger
import personal_tasks
import conversation_history
import ai_queue
from instance_guard import workspace_instance
from sqlite_recovery import create_snapshot

_REQUIRED={'user_settings','check_claims','one_open_check','activation_state'}
_GROUPS=({'personal_task_revisions'},{'conversations','conversation_turns'},
         {'ai_jobs','ai_single_active'},{'check_reconciliations'})


def _schema(db):
    return {name:(kind,sql) for kind,name,sql in db.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}


def _reference():
    # Generate schema using the actual owner modules rather than trusting
    # source table names. This reference never contains user data.
    with tempfile.TemporaryDirectory(prefix='einstein-copy-schema-') as tmp:
        root=Path(tmp).resolve()
        admin.initialize(root)
        if personal_tasks.initialize(root,confirmed=True)['status']!='available':
            raise ValueError('reference task schema unavailable')
        if conversation_history.initialize(root,confirmed=True)['status']!='available':
            raise ValueError('reference conversation schema unavailable')
        with closing(admin._connect(root,write=True)) as db:
            ai_queue.initialize(db)
            task_ledger.claim(db,'fixture',0,'fixture')
            task_ledger.finish(db,'fixture',0,'fixture','unknown')
            task_ledger.reconcile_unknown(db,'fixture',0,'fixture','failed','a'*64,confirmed=True)
            return _schema(db)


def _validate(db,reference):
    if (db.execute('PRAGMA application_id').fetchone()!=(admin.APP_ID,)
            or db.execute('PRAGMA user_version').fetchone()!=(admin.SCHEMA,)):
        raise ValueError('unknown workspace identity')
    objects=_schema(db)
    names=set(objects)
    if (not _REQUIRED<=names or not names<=set(reference)
            or any(objects[name]!=reference[name] for name in names)
            or any(names&group and not group<=names for group in _GROUPS)):
        raise ValueError('unsupported current workspace schema')
    if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
        raise ValueError('invalid database integrity')
    settings_store.read(db)
    admin._history(db,100)
    # Never create a second workspace with runnable outstanding requests.
    # Unknown outcomes are preserved as unknown, not silently retried.
    if db.execute("SELECT 1 FROM check_claims WHERE state='claimed' LIMIT 1").fetchone():
        raise ValueError('active check must be settled before copying')
    if 'ai_jobs' in names and db.execute("SELECT 1 FROM ai_jobs WHERE state IN ('queued','running') LIMIT 1").fetchone():
        raise ValueError('active or queued AI job must be settled before copying')
    return names


def _root(directory):
    p=Path(directory)
    if (not p.is_absolute() or p!=p.resolve() or not p.is_dir()
            or p.is_symlink() or getattr(p,'is_junction',lambda:False)()
            or p.parent==p or str(p).startswith('\\\\')):
        raise ValueError('canonical local private directory required')
    return p


def copy_current(source,destination,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','automatic_actions':False}
    src,dst=_root(source),_root(destination)
    if src.is_relative_to(dst) or dst.is_relative_to(src) or any(dst.iterdir()):
        raise ValueError('separate empty destination required')
    reference=_reference()
    with workspace_instance(src):
        with tempfile.TemporaryDirectory(prefix='.einstein-copy-',dir=dst) as tmp:
            staged=Path(tmp)/admin.DB_NAME
            with closing(admin._connect(src)) as db:
                _validate(db,reference)
                source_sha=create_snapshot(db,staged)
            with closing(sqlite3.connect(staged)) as db:
                db.execute('PRAGMA trusted_schema=OFF')
                names=_validate(db,reference)
                rev,prefs=settings_store.read(db)
                if prefs['autostart'] or prefs['background']:
                    if settings_store.save(db,rev,prefs|{'autostart':False,'background':False})!='recorded':
                        raise ValueError('cannot disable copied startup preferences')
                counts={name:db.execute('SELECT COUNT(*) FROM '+name).fetchone()[0]
                        for name in ('personal_task_revisions','conversations','conversation_turns','ai_jobs')
                        if name in names}
                _validate(db,reference)
            if os.name=='posix':
                staged.chmod(0o600)
            with staged.open('rb+') as stream:
                digest=hashlib.file_digest(stream,'sha256').hexdigest()
                os.fsync(stream.fileno())
            os.link(staged,dst/admin.DB_NAME)
    return {'status':'copied-not-activated','scope':'current-sqlite-state-only',
            'source_snapshot_sha256':source_sha,'copied_sha256':digest,
            'counts':counts,'startup_disabled':True,'automatic_actions':False,
            'external_files_copied':False,'encrypted':False}
