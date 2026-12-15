"""App-owned, pinned runtime archive cache; no execution or installation.

Trusted exclusive local directory and fixed runtime_bootstrap catalog only.
Cached bytes are rehashed on every use. Never silently delete damaged entries.
"""
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid

from runtime_bootstrap import candidate,obtain,MAX_ARCHIVE

MAX_ENTRIES=8


def _root(directory):
    p=Path(directory)
    if (not p.is_absolute() or p!=p.resolve() or not p.is_dir() or p.is_symlink()
            or getattr(p,'is_junction',lambda:False)()):
        raise ValueError('trusted canonical cache directory required')
    return p


def _verified(path,sha):
    try:
        info=path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or path.resolve()!=path
                or not 0<info.st_size<=MAX_ARCHIVE):
            return False
        h=hashlib.sha256()
        total=0
        with path.open('rb') as f:
            while chunk:=f.read(1024*1024):
                total+=len(chunk)
                if total>info.st_size:
                    return False
                h.update(chunk)
        return total==info.st_size and h.hexdigest()==sha
    except (OSError,ValueError,RuntimeError):
        return False


def inspect(directory):
    root=_root(directory)
    row=candidate()
    sha=row['sha256']
    pattern=re.compile(re.escape(sha)+r'-[a-f0-9]{32}\.tar\.gz')
    entries=[]
    # One dedicated cache directory per app/platform/pin. Unrecognized entries
    # block automatic mutation rather than being removed.
    for p in root.iterdir():
        if len(entries)>=MAX_ENTRIES or not pattern.fullmatch(p.name):
            return {'status':'cache-held','entries':entries,'sha256':sha,'path':None}
        entries.append(p)
    damaged=0
    ready=None
    for p in sorted(entries):
        if _verified(p,sha):
            ready=p if ready is None else ready
        else:
            damaged+=1
    return {'status':'ready' if ready else 'damaged' if damaged else 'missing',
            'entries':len(entries),'damaged':damaged,'sha256':sha,'path':ready}


def ensure(directory,*,online=False,confirmed=False):
    if type(online) is not bool or type(confirmed) is not bool:
        raise ValueError('explicit cache policy required')
    result=inspect(directory)
    if result['status'] in ('ready','cache-held'):
        return result|{'downloaded':False}
    if not confirmed:
        return result|{'status':'confirmation-required','downloaded':False}
    if not online:
        return result|{'status':'offline-unavailable','downloaded':False}
    if result['entries']>=MAX_ENTRIES:
        return result|{'status':'cache-held','downloaded':False}
    root=_root(directory)
    sha=result['sha256']
    with tempfile.TemporaryDirectory(prefix='.runtime-acquire-',dir=root) as tmp:
        archive,row=obtain(Path(tmp).resolve())
        if row['sha256']!=sha or not _verified(archive,sha):
            raise ValueError('runtime archive verification failed')
        target=root/(sha+'-'+uuid.uuid4().hex+'.tar.gz')
        with archive.open('rb+') as f:
            os.fsync(f.fileno())
        os.link(archive,target)  # exclusive publication, no overwrite
    if not _verified(target,sha):
        raise ValueError('published cache failed verification')
    return inspect(root)|{'downloaded':True}
