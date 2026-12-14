"""Explicit, bounded local filename search; no content reads or persistent index.

Caller selects a trusted private local folder. This is not a filesystem sandbox:
mounts and concurrent path replacement are not independently secured. No
automatic whole-disk scan, symlink traversal, upload, open or AI access.
"""
import os
from pathlib import Path
import stat
import time
import unicodedata

MAX_ENTRIES=20000
MAX_RESULTS=200
MAX_DEPTH=24
MAX_SECONDS=5


def _fold(value):
    return unicodedata.normalize('NFC',value).casefold()


def search(directory,query,*,confirmed=False,limit=100):
    if confirmed is not True:
        return {'status':'confirmation-required','matches':[]}
    if (type(query) is not str or not query.strip() or len(query)>200
            or any(ord(c)<32 for c in query) or type(limit) is not int
            or not 1<=limit<=MAX_RESULTS):
        raise ValueError('invalid search query or limit')
    root=Path(directory)
    if (not root.is_absolute() or root!=root.resolve() or not root.is_dir()
            or root.is_symlink() or getattr(root,'is_junction',lambda:False)()):
        raise ValueError('trusted canonical local directory required')
    if root.parent==root or str(root).startswith('\\\\'):
        raise ValueError('select a specific private folder, not a volume or UNC root')
    needle=_fold(query.strip())
    start=time.monotonic()
    stack=[(root,0)]
    count=skipped=0
    matches=[]
    truncated=False
    # Limit traversal to the selected volume as far as st_dev can establish.
    dev=root.stat().st_dev
    while stack:
        parent,depth=stack.pop()
        try:
            if parent.resolve()!=parent or parent.is_symlink() or getattr(parent,'is_junction',lambda:False)():
                skipped+=1
                continue
            with os.scandir(parent) as entries:
                for entry in entries:
                    if count>=MAX_ENTRIES or time.monotonic()-start>=MAX_SECONDS or len(matches)>=limit:
                        truncated=True
                        break
                    count+=1
                    # Dot files/dirs are intentionally excluded from this first
                    # implementation. Do not follow symlinks, junctions, reparse
                    # points, device files, or a different device.
                    if entry.name.startswith('.'):
                        skipped+=1
                        continue
                    try:
                        # Windows DirEntry.stat may report st_dev=0; use lstat
                        # consistently rather than dropping valid files.
                        path=Path(entry.path)
                        info=path.lstat()
                        attrs=getattr(info,'st_file_attributes',0)
                        if (info.st_dev!=dev or stat.S_ISLNK(info.st_mode)
                                or attrs & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024)
                                or attrs & getattr(stat,'FILE_ATTRIBUTE_HIDDEN',2)
                                or attrs & getattr(stat,'FILE_ATTRIBUTE_SYSTEM',4)):
                            skipped+=1
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            if depth<MAX_DEPTH:
                                stack.append((path,depth+1))
                            else:
                                skipped+=1
                                truncated=True
                        elif stat.S_ISREG(info.st_mode):
                            if _fold(entry.name).find(needle)>=0:
                                matches.append({'relative_path':path.relative_to(root).as_posix(),
                                                'size_bytes':info.st_size})
                        else:
                            skipped+=1
                    except (OSError,ValueError,RuntimeError):
                        skipped+=1
                else:
                    continue
                break
        except (OSError,ValueError,RuntimeError):
            skipped+=1
    return {'status':'partial' if truncated or skipped else 'complete',
            'matches':sorted(matches,key=lambda r:_fold(r['relative_path'])),
            'entries_examined':count,'entries_skipped':skipped,'truncated':truncated,
            'content_read':False,'index_persisted':False,'network_used':False}
