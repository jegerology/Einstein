"""Generated-fixture lifecycle only: install, inspect, repair, upgrade, rollback.

All environments are built at their final generation path (venvs are not
portable). The caller owns a trusted exclusive scratch root and interpreter.
No arbitrary package/provider, real user workspace, or production installer.
"""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid

from dependency_policy import plan
from offline_wheel_drill import fixture_wheel,_prepare,_version,MODULE,VERSIONS

_COMPONENTS=('component-a','component-b')
_GEN=re.compile(r'g-[a-f0-9]{32}')
_DB='fixture-generations.sqlite'
_DIGEST={v:hashlib.sha256(fixture_wheel(v)[1]).hexdigest() for v in VERSIONS}


def _root(directory):
    p=Path(directory)
    if not p.is_absolute() or p!=p.resolve() or not p.is_dir() or p.is_symlink():
        raise ValueError('trusted scratch directory required')
    if getattr(sys,'frozen',False):
        raise ValueError('separate Python runtime required')
    return p


def initialize(directory,*,confirmed=False):
    root=_root(directory)
    if confirmed is not True or any(root.iterdir()):
        raise ValueError('empty generated scratch directory required')
    with closing(sqlite3.connect(root/_DB)) as db:
        db.execute('CREATE TABLE active (component TEXT PRIMARY KEY, revision INTEGER NOT NULL, '
                   'generation TEXT NOT NULL, version TEXT NOT NULL, previous TEXT, previous_version TEXT)')
        db.commit()


def _connect(root):
    p=root/_DB
    if not p.is_file() or p.is_symlink():
        raise ValueError('fixture state unavailable')
    return sqlite3.connect(p.as_uri()+'?mode=rw',uri=True,timeout=1)


def _read(db,component):
    return db.execute('SELECT revision,generation,version,previous,previous_version FROM active '
                      'WHERE component=?',(component,)).fetchone()


def _path(root,generation):
    if type(generation) is not str or not _GEN.fullmatch(generation):
        raise ValueError('invalid generation')
    path=root/generation
    if path!=path.resolve() or not path.is_dir():
        raise ValueError('generation unavailable')
    return path


def _python(path):
    return path/'environment'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')


def _healthy(root,generation,version):
    if version not in VERSIONS:
        return False
    try:
        path=_path(root,generation)
        exe=_python(path)
        if not exe.is_file() or exe.is_symlink():
            return False
        # Inspect the fixed generated module bytes before importing it.
        site=(path/'environment'/'Lib'/'site-packages' if os.name=='nt' else
              path/'environment'/'lib'/f'python{sys.version_info.major}.{sys.version_info.minor}'/'site-packages')
        marker=site/(MODULE+'.py')
        if marker.resolve()!=marker or not marker.is_file():
            return False
        with marker.open('rb') as f:
            if f.read(128)!=f'VERSION = {version!r}\n'.encode('ascii'):
                return False
        return _version(exe,path)==version
    except (OSError,ValueError,UnicodeError):
        return False


def status(directory,component,*,revoked=frozenset()):
    root=_root(directory)
    if component not in _COMPONENTS or type(revoked) is not frozenset or any(type(x) is not str or not re.fullmatch(r'[a-f0-9]{64}',x) for x in revoked):
        raise ValueError('generated components and valid revocations only')
    with closing(_connect(root)) as db:
        row=_read(db,component)
    if row is None:
        return {'status':'missing','revision':-1,'version':None,'generation':None}
    revision,generation,version,previous,previous_version=row
    return {'status':'healthy' if _DIGEST.get(version) not in revoked and _healthy(root,generation,version) else 'broken',
            'revision':revision,'version':version,'generation':generation,
            'previous':previous,'previous_version':previous_version}


def maintain(directory,component,*,allowed=VERSIONS,revoked=frozenset(),mode='auto',
             update=False,requested=False,confirmed=False,fail_health=False):
    if (confirmed is not True or component not in _COMPONENTS or type(allowed) is not tuple
            or len(set(allowed))!=len(allowed) or any(v not in VERSIONS for v in allowed)
            or type(fail_health) is not bool):
        raise ValueError('generated maintenance only')
    root=_root(directory)
    old=status(root,component,revoked=revoked)
    catalog=tuple(dict(component=component,api='v1',platform='generated',
                       runtime='python',version=v,digest=_DIGEST[v]) for v in allowed)
    decision=plan(component,api='v1',platform='generated',runtime='python',
                  catalog=catalog,revoked=revoked,
                  active=_DIGEST.get(old['version']),health=old['status'],
                  mode=mode,update=update,requested=requested,cache=frozenset(_DIGEST.values()))
    if decision['status']!='stage-required':
        return {'status':decision['status'],'active':old,'decision':decision}
    version=next(v for v,h in _DIGEST.items() if h==decision['target'])
    generation='g-'+uuid.uuid4().hex
    path=root/generation
    path.mkdir()
    wheels=path/'wheels'
    wheels.mkdir()
    try:
        _prepare(path,wheels,'environment',version)
        if fail_health or not _healthy(root,generation,version):
            return {'status':'health-failed','active':old}
    except (OSError,ValueError):
        return {'status':'stage-failed','active':old}
    with closing(_connect(root)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            actual=_read(db,component)
            if (actual[0] if actual else -1)!=old['revision']:
                return {'status':'stale','active':old}
            previous=old['generation'] if decision['active_usable'] else None
            previous_version=old['version'] if previous else None
            db.execute('INSERT INTO active VALUES (?,?,?,?,?,?) ON CONFLICT(component) DO UPDATE SET '
                       'revision=excluded.revision,generation=excluded.generation,version=excluded.version,'
                       'previous=excluded.previous,previous_version=excluded.previous_version',
                       (component,old['revision']+1,generation,version,previous,previous_version))
    return {'status':'activated','active':status(root,component,revoked=revoked)}


def rollback(directory,component,*,revoked=frozenset(),confirmed=False):
    if confirmed is not True or component not in _COMPONENTS or type(revoked) is not frozenset:
        raise ValueError('explicit generated rollback required')
    root=_root(directory)
    old=status(root,component,revoked=revoked)
    previous=old.get('previous')
    version=old.get('previous_version')
    if not previous or version not in VERSIONS or _DIGEST[version] in revoked:
        return {'status':'held','active':old}
    if not _healthy(root,previous,version):
        return {'status':'health-failed','active':old}
    with closing(_connect(root)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row=_read(db,component)
            if row is None or row[0]!=old['revision']:
                return {'status':'stale','active':old}
            # Do not make the possibly defective current generation a rollback target.
            db.execute('UPDATE active SET revision=revision+1,generation=?,version=?,previous=NULL,'
                       'previous_version=NULL WHERE component=?',(previous,version,component))
    return {'status':'rolled-back','active':status(root,component,revoked=revoked)}
