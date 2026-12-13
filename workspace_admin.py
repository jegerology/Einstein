"""Explicit local management of Einstein-owned state; no automatic actions."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

DB_NAME = 'einstein-state.sqlite'
APP_ID = 0x45494E53
SCHEMA = 1
_ID = re.compile(r'[a-z][a-z0-9_-]{0,63}')


def _root(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('existing private directory required')
    return root.resolve()


def initialize(directory):
    import settings_store
    import task_ledger
    import activation_state
    root = _root(directory)
    if any(root.iterdir()):
        raise ValueError('initialization requires an empty private directory')
    with tempfile.TemporaryDirectory(prefix='.einstein-init-', dir=root) as temp:
        staged = Path(temp) / DB_NAME
        with closing(sqlite3.connect(staged)) as db:
            settings_store.initialize(db)
            task_ledger.initialize(db)
            activation_state.initialize(db)
            db.execute(f'PRAGMA application_id={APP_ID}')
            db.execute(f'PRAGMA user_version={SCHEMA}')
            db.commit()
            if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                raise ValueError('invalid initialized state')
        if os.name == 'posix':
            staged.chmod(0o600)
        with staged.open('rb+') as stream:
            os.fsync(stream.fileno())
        os.link(staged, root / DB_NAME)
    return {'status':'initialized','automatic_actions':False}


def _connect(directory, *, write=False):
    path = _root(directory) / DB_NAME
    if path.is_symlink() or not path.is_file():
        raise ValueError('state not found')
    for suffix in ('-wal','-shm','-journal'):
        if Path(str(path)+suffix).is_symlink():
            raise ValueError('unsafe sidecar')
    db = sqlite3.connect(path.as_uri() + ('?mode=rw' if write else '?mode=ro'), uri=True, timeout=1)
    try:
        db.execute('PRAGMA trusted_schema=OFF')
        if not write:
            db.execute('PRAGMA query_only=ON')
        if (db.execute('PRAGMA application_id').fetchone() != (APP_ID,)
                or db.execute('PRAGMA user_version').fetchone() != (SCHEMA,)):
            raise ValueError('unknown state schema')
        return db
    except BaseException:
        db.close()
        raise


def _history(db, limit):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('invalid history limit')
    rows = db.execute('SELECT job,slot,claim,state FROM check_claims ORDER BY slot DESC,job LIMIT ?', (limit,)).fetchall()
    result = []
    for job,slot,claim,state in rows:
        if (type(job) is not str or not _ID.fullmatch(job) or type(claim) is not str or not _ID.fullmatch(claim)
                or type(slot) is not int or slot < 0 or state not in ('claimed','unknown','succeeded','failed')):
            raise ValueError('invalid task record')
        result.append(dict(job=job,slot=slot,claim=claim,state=state))
    return result


def overview(directory, *, limit=20):
    import settings_store
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('invalid history limit')
    result = {'core':'available','automatic_actions':False,'settings':{'status':'unavailable'},'tasks':{'status':'unavailable'}}
    try:
        with closing(_connect(directory)) as db:
            try:
                revision, prefs = settings_store.read(db)
                result['settings'] = {'status':'available','revision':revision,'values':prefs}
            except (ValueError, sqlite3.Error):
                pass
            try:
                result['tasks'] = {'status':'available','recent':_history(db,limit)}
            except (ValueError, sqlite3.Error):
                pass
    except (ValueError, OSError, sqlite3.Error):
        pass
    return result


def set_preferences(directory, revision, *, theme=None, language=None, scale=None):
    import settings_store
    changes = {k:v for k,v in dict(theme=theme,language=language,scale=scale).items() if v is not None}
    if not changes:
        raise ValueError('explicit preference change required')
    with closing(_connect(directory,write=True)) as db:
        current, prefs = settings_store.read(db)
        if current != revision:
            return {'status':'stale','automatic_actions':False}
        outcome = settings_store.save(db, revision, prefs | changes)
    return {'status':outcome,'automatic_actions':False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',required=True)
    sub = parser.add_subparsers(dest='operation',required=True)
    sub.add_parser('init').add_argument('--confirm-private-directory',action='store_true',required=True)
    sub.add_parser('overview').add_argument('--limit',type=int,default=20)
    edit = sub.add_parser('set-preferences')
    edit.add_argument('--revision',type=int,required=True)
    edit.add_argument('--theme',choices=('system','light','dark'))
    edit.add_argument('--language',choices=('system','zh-CN','en'))
    edit.add_argument('--scale',type=int)
    args = parser.parse_args(argv)
    try:
        if args.operation == 'init':
            result = initialize(args.directory)
        elif args.operation == 'overview':
            result = overview(args.directory,limit=args.limit)
        else:
            result = set_preferences(args.directory,args.revision,theme=args.theme,language=args.language,scale=args.scale)
    except (ValueError,OSError,sqlite3.Error,ImportError):
        result = {'status':'rejected','automatic_actions':False}
    print(json.dumps(result,sort_keys=True))
    return 1 if result.get('status') in ('rejected','stale') else 0


if __name__ == '__main__':
    raise SystemExit(main())
