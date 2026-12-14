"""Explicit copy-only migration of an old Einstein candidate workspace.

Only the Einstein-owned SQLite state is copied, not an entire workspace.
Caller must own stable, exclusive, trusted local directories and stop writers.
No automatic migration, activation, live replacement or host data handling.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import workspace_admin as admin
from sqlite_recovery import create_snapshot
import settings_store


def _schema(db):
    return db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name").fetchall()


def _validate(db):
    if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
        raise ValueError('integrity-check-failed')
    settings_store.read(db)
    admin._history(db, 100)
    objects = set(_schema(db))
    required = {('table','user_settings'), ('table','check_claims'), ('index','one_open_check')}
    optional = {('table','check_reconciliations')}
    if not required <= objects or not objects <= required | optional:
        raise ValueError('unsupported-legacy-schema')


def migrate_copy(source, destination, *, confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit-confirmation-required')
    src, dst = admin._root(source), admin._root(destination)
    if src == dst or src in dst.parents or dst in src.parents:
        raise ValueError('overlapping-directories')
    if any(dst.iterdir()):
        raise ValueError('destination-not-empty')
    with tempfile.TemporaryDirectory(prefix='.einstein-migrate-', dir=dst) as tmp:
        staged = Path(tmp) / admin.DB_NAME
        with closing(admin._connect(src)) as db:
            _validate(db)
            source_digest = create_snapshot(db, staged)
        with closing(sqlite3.connect(staged)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            if (db.execute('PRAGMA application_id').fetchone() != (admin.APP_ID,)
                    or db.execute('PRAGMA user_version').fetchone() != (admin.SCHEMA,)):
                raise ValueError('unknown-state-schema')
            _validate(db)
            db.execute('BEGIN IMMEDIATE')
            try:
                db.execute('CREATE TABLE activation_state (id TEXT PRIMARY KEY, digest TEXT NOT NULL, generation INTEGER NOT NULL CHECK(generation>=0))')
                if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                    raise ValueError('migrated-integrity-check-failed')
                db.commit()
            except BaseException:
                db.rollback()
                raise
        if os.name == 'posix':
            staged.chmod(0o600)
        with staged.open('rb+') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            os.fsync(stream.fileno())
        # Publish only a new file; never replace the source or any existing file.
        os.link(staged, dst / admin.DB_NAME)
    return {'status':'copied-not-activated', 'scope':'sqlite-state-only',
            'source_snapshot_sha256':source_digest, 'migrated_sha256':digest,
            'automatic_actions':False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True)
    p.add_argument('--destination', required=True)
    p.add_argument('--confirm-copy-only', required=True, action='store_true')
    a = p.parse_args(argv)
    try:
        result = migrate_copy(a.source, a.destination, confirmed=a.confirm_copy_only)
    except (ValueError, OSError, sqlite3.Error):
        print(json.dumps({'status':'rejected','automatic_actions':False}))
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
