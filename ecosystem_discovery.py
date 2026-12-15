"""Read-only draft ecosystem advertisement discovery; never authenticates.

Caller explicitly selects a private local directory. File naming is a
candidate Einstein-side convention, not a finalized cross-app protocol.
No network, port scans, process launches, shared DB or grants.
"""
from pathlib import Path
import os
import re
import stat

from bounded_json import parse_request
from ecosystem_contract import review_offer

APPS=('wj','enzymech','einstein-for-zotero')
MAX_BYTES=8192
_TOKEN=re.compile(r'[a-z0-9][a-z0-9_-]{0,63}')
_SHA=re.compile(r'[a-f0-9]{64}')
_FIELDS={'schema','offer','service_id','instance_id','identity_fingerprint','port'}


def _matches(pattern,value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _base(app,status):
    return {'app_id':app,'status':status,'connected':False,'identity_verified':False,
            'execute_allowed':False,'candidate_capabilities':[]}


def _review(app,raw):
    obj=parse_request(raw)
    if (type(obj) is not dict or set(obj)!=_FIELDS
            or type(obj['schema']) is not int or obj['schema']!=1
            or type(obj['offer']) is not dict or obj['offer'].get('app_id')!=app
            or not _matches(_TOKEN,obj['service_id']) or not _matches(_TOKEN,obj['instance_id'])
            or not _matches(_SHA,obj['identity_fingerprint'])
            or type(obj['port']) is not int or not 1024<=obj['port']<=65535):
        raise ValueError('invalid advertisement')
    result=review_offer(obj['offer'],frozenset((1,)))
    if result['status']=='invalid':
        raise ValueError('invalid offer')
    if result['status']=='incompatible':
        return _base(app,'incompatible')
    return _base(app,'declared-review-required')|dict(
        protocol=result['protocol'],candidate_capabilities=result['candidate_capabilities'],
        service_id=obj['service_id'],instance_id=obj['instance_id'],
        claimed_fingerprint=obj['identity_fingerprint'],port=obj['port'])


def discover(directory,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','apps':[],'network_used':False}
    root=Path(directory)
    if (not root.is_absolute() or root!=root.resolve() or not root.is_dir()
            or root.is_symlink() or getattr(root,'is_junction',lambda:False)()
            or root.parent==root or str(root).startswith('\\\\')):
        raise ValueError('explicit private local registry required')
    rows=[]
    for app in APPS:
        p=root/(app+'.json')
        try:
            info=p.lstat()
        except FileNotFoundError:
            rows.append(_base(app,'not-reported'))
            continue
        except OSError:
            rows.append(_base(app,'unavailable'))
            continue
        try:
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
                    or p.resolve()!=p or getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024)
                    or not 0<info.st_size<=MAX_BYTES):
                raise ValueError('invalid registry member')
            with p.open('rb') as f:
                raw=f.read(MAX_BYTES+1)
            if len(raw)!=info.st_size or p.stat().st_mtime_ns!=info.st_mtime_ns:
                raise ValueError('registry changed')
            rows.append(_review(app,raw))
        except (ValueError,RuntimeError):
            rows.append(_base(app,'invalid-advertisement'))
        except OSError:
            rows.append(_base(app,'unavailable'))
    # Conflicting endpoint/service claims are not usable candidates. A missing
    # descriptor is not evidence that an app is stopped or not installed.
    declared=[r for r in rows if r['status']=='declared-review-required']
    for row in declared:
        if any(other is not row and (row['port']==other['port'] or
               row['service_id']==other['service_id'] or row['instance_id']==other['instance_id'])
               for other in declared):
            row['status']='conflicting-declaration'
            row['candidate_capabilities']=[]
    return {'status':'review-only','apps':rows,'network_used':False,
            'auto_connect_allowed':False,'execute_allowed':False}
