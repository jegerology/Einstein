"""Persistent pinned runtime generations (generated-data acceptance only).

Private trusted local store; not a defense against malicious same-user writes.
The local manifest digest is bound to the owner's SQLite record. This is
integrity/recovery evidence, not independent provenance of every native file.
Never execute an installed generation until its complete tree is verified.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import uuid

import runtime_bootstrap as bootstrap
import runtime_cache
from instance_guard import workspace_instance,InstanceUnavailable

DB='runtime-state.sqlite'
GEN=re.compile(r'g-[a-f0-9]{32}')
SHA=re.compile(r'[a-f0-9]{64}')
MAX_GENERATIONS=4
MAX_MANIFEST=8*1024*1024


def _root(directory):
    p=Path(directory)
    if (not p.is_absolute() or p!=p.resolve() or not p.is_dir()
            or p.is_symlink() or getattr(p,'is_junction',lambda:False)()):
        raise ValueError('trusted private directory required')
    return p


def initialize(directory,*,confirmed=False):
    root=_root(directory)
    if confirmed is not True or any(root.iterdir()):
        raise ValueError('explicit empty runtime store required')
    (root/'cache').mkdir()
    (root/'generations').mkdir()
    with closing(sqlite3.connect(root/DB)) as db:
        db.execute('CREATE TABLE active (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, '
                   'generation TEXT NOT NULL, archive_sha TEXT NOT NULL, manifest_sha TEXT NOT NULL)')
        db.commit()


def _connect(root):
    p=root/DB
    if p.resolve()!=p or not p.is_file():
        raise ValueError('runtime state unavailable')
    for suffix in ('-wal','-shm','-journal'):
        q=Path(str(p)+suffix)
        if q.is_symlink() or getattr(q,'is_junction',lambda:False)():
            raise ValueError('unsafe state sidecar')
    return sqlite3.connect(p.as_uri()+'?mode=rw',uri=True,timeout=1)


def _hash_file(p,limit):
    info=p.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
            or p.resolve()!=p or info.st_size>limit):
        raise ValueError('invalid runtime file')
    h=hashlib.sha256()
    total=0
    with p.open('rb') as f:
        while chunk:=f.read(1024*1024):
            total+=len(chunk)
            if total>info.st_size:
                raise ValueError('runtime file changed')
            h.update(chunk)
    if total!=info.st_size:
        raise ValueError('runtime file changed')
    return total,h.hexdigest()


def _manifest(runtime):
    """Include directories, exact files, byte hashes and POSIX executable bits."""
    root=_root(runtime)
    records=[]
    total=0
    # Explicit directory walk; never follow symlinks/junctions.
    pending=[root]
    while pending:
        parent=pending.pop()
        for p in parent.iterdir():
            if len(records)>=bootstrap.MAX_MEMBERS or p.is_symlink() or getattr(p,'is_junction',lambda:False)():
                raise ValueError('runtime tree budget or link')
            if p.resolve()!=p:
                raise ValueError('noncanonical runtime member')
            name=p.relative_to(root).as_posix()
            bootstrap._name(name)
            info=p.lstat()
            if stat.S_ISDIR(info.st_mode):
                records.append([name,'dir'])
                pending.append(p)
            else:
                size,digest=_hash_file(p,bootstrap.MAX_EXPANDED-total)
                total+=size
                records.append([name,'file',size,digest,
                                (info.st_mode&0o111) if os.name!='nt' else 0])
    data=json.dumps(sorted(records),ensure_ascii=True,separators=(',',':')).encode('ascii')
    if len(data)>MAX_MANIFEST:
        raise ValueError('manifest budget')
    return hashlib.sha256(data).hexdigest()


def _row(db):
    r=db.execute('SELECT revision,generation,archive_sha,manifest_sha FROM active WHERE id=1').fetchone()
    if r is not None and (type(r[0]) is not int or not 0<=r[0]<2**63-1
            or type(r[1]) is not str or not GEN.fullmatch(r[1])
            or any(type(x) is not str or not SHA.fullmatch(x) for x in r[2:])):
        raise ValueError('invalid runtime pointer')
    return r


def _probe(path):
    exe=path/'python'/('python.exe' if os.name=='nt' else 'bin/python3.12')
    result=json.loads(bootstrap._run(exe,['-B','-S','-c',
        'import sys,json,ssl,sqlite3,venv; print(json.dumps(dict(version=sys.version.split()[0],prefix=sys.prefix)))'],path))
    return result['version']==bootstrap.VERSION and Path(result['prefix']).resolve()==path/'python'


def _status(root,row,revoked):
    if row is None:
        return {'status':'missing','generation':None,'revision':-1}
    revision,gen,archive_sha,manifest_sha=row
    result={'generation':gen,'revision':revision}
    if archive_sha in revoked or archive_sha!=bootstrap.candidate()['sha256']:
        return result|{'status':'held'}
    path=root/'generations'/gen
    try:
        if _manifest(path)!=manifest_sha:
            return result|{'status':'damaged'}
        if not _probe(path) or _manifest(path)!=manifest_sha:
            return result|{'status':'damaged'}
    except (ValueError,OSError,RuntimeError,KeyError,TypeError):
        return result|{'status':'damaged'}
    return result|{'status':'healthy'}


def _check_revoked(revoked):
    if type(revoked) is not frozenset or len(revoked)>128 or any(
            type(x) is not str or not SHA.fullmatch(x) for x in revoked):
        raise ValueError('invalid reviewed revocation set')


def inspect(directory,*,revoked=frozenset()):
    _check_revoked(revoked)
    root=_root(directory)
    with workspace_instance(root),closing(_connect(root)) as db:
        return _status(root,_row(db),revoked)


def ensure(directory,*,online=False,confirmed=False,revoked=frozenset()):
    if type(online) is not bool or type(confirmed) is not bool:
        raise ValueError('explicit maintenance policy required')
    _check_revoked(revoked)
    root=_root(directory)
    with workspace_instance(root),closing(_connect(root)) as db:
        old=_row(db)
        state=_status(root,old,revoked)
        if state['status']=='healthy':
            return state|{'downloaded':False,'changed':False}
        if bootstrap.candidate()['sha256'] in revoked:
            return state|{'status':'revoked','downloaded':False,'changed':False}
        if not confirmed:
            return state|{'status':'confirmation-required','downloaded':False,'changed':False}
        generations=_root(root/'generations')
        entries=list(generations.iterdir())
        if len(entries)>=MAX_GENERATIONS or any(not GEN.fullmatch(p.name) or p.resolve()!=p
                or not p.is_dir() for p in entries):
            return state|{'status':'generation-budget-hold','downloaded':False,'changed':False}
        cached=runtime_cache.ensure(root/'cache',online=online,confirmed=True)
        if cached['status']!='ready':
            return state|{'status':cached['status'],'downloaded':False,'changed':False}
        gen='g-'+uuid.uuid4().hex
        path=generations/gen
        path.mkdir()
        sha=bootstrap.candidate()['sha256']
        try:
            if not runtime_cache._verified(cached['path'],sha):
                raise ValueError('archive changed before extraction')
            bootstrap.extract(cached['path'],path)
            manifest=_manifest(path)
            if not _probe(path) or _manifest(path)!=manifest:
                raise ValueError('runtime health or integrity failed')
        except (OSError,ValueError,RuntimeError,KeyError,TypeError):
            return state|{'status':'stage-failed','downloaded':cached['downloaded'],'changed':False}
        # Generation paths are final and unique; a failed/interrupted stage is
        # not activated and never deleted automatically.
        with db:
            db.execute('BEGIN IMMEDIATE')
            if _row(db)!=old:
                return state|{'status':'stale','downloaded':cached['downloaded'],'changed':False}
            rev=state['revision']+1
            db.execute('INSERT INTO active VALUES (1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET '
                       'revision=excluded.revision,generation=excluded.generation,'
                       'archive_sha=excluded.archive_sha,manifest_sha=excluded.manifest_sha',
                       (rev,gen,sha,manifest))
        return {'status':'activated','generation':gen,'revision':rev,
                'downloaded':cached['downloaded'],'changed':True}
