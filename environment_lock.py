"""Read-only offline dependency lock admission; no installation or resolution.

A caller-reviewed lock is required. Hash matching does not establish trust,
package compatibility, wheel metadata validity or permission to execute.
"""
import hashlib
from pathlib import Path
import re
import stat
from bounded_json import parse_request

_ID=re.compile(r'[a-z][a-z0-9_-]{0,63}')
_NAME=re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
_VER=re.compile(r'[0-9][a-zA-Z0-9.]{0,63}')
_SHA=re.compile(r'[a-f0-9]{64}')
_WHEEL=re.compile(r'[A-Za-z0-9_.+-]{1,180}\.whl')
_MAX_FILE=64*1024*1024
_MAX_TOTAL=256*1024*1024


def matches(pattern,value):
    return type(value) is str and pattern.fullmatch(value) is not None


def validate(raw):
    lock=parse_request(raw)
    if (type(lock) is not dict or set(lock)!={'schema','component','version','packages'}
            or type(lock['schema']) is not int or lock['schema']!=1
            or not matches(_ID,lock['component']) or not matches(_VER,lock['version'])
            or type(lock['packages']) is not list or len(lock['packages'])>64):
        raise ValueError('invalid lock')
    seen=set()
    filenames=set()
    total=0
    for entry in lock['packages']:
        if (type(entry) is not dict or set(entry)!={'name','version','wheel','sha256','size'}
                or not matches(_NAME,entry['name']) or not matches(_VER,entry['version'])
                or not matches(_WHEEL,entry['wheel']) or not matches(_SHA,entry['sha256'])
                or type(entry['size']) is not int or not 0<entry['size']<=_MAX_FILE):
            raise ValueError('invalid package')
        name,filename=entry['name'],entry['wheel'].lower()
        if name in seen or filename in filenames:
            raise ValueError('duplicate package or filename')
        seen.add(name)
        filenames.add(filename)
        total+=entry['size']
        if total>_MAX_TOTAL:
            raise ValueError('lock budget')
    return lock


def inspect(raw,wheelhouse,*,reviewed_sha256=None):
    """Bind exact lock bytes to independently reviewed digest; read local files only."""
    lock=validate(raw)
    lock_digest=hashlib.sha256(raw).hexdigest()
    result={'component':lock['component'],'lock_sha256':lock_digest,
            'installation_allowed':False,'packages':[]}
    if not matches(_SHA,reviewed_sha256) or reviewed_sha256!=lock_digest:
        return result|{'status':'review-required'}
    root=Path(wheelhouse)
    if not root.is_absolute() or root!=root.resolve() or not root.is_dir():
        return result|{'status':'wheelhouse-unavailable'}
    for entry in lock['packages']:
        item={'name':entry['name'],'version':entry['version']}
        path=root/entry['wheel']
        try:
            info=path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
                    or path.resolve()!=path or info.st_size!=entry['size']):
                item['status']='artifact-mismatch'
            else:
                with path.open('rb') as stream:
                    data=stream.read(entry['size']+1)
                item['status']='bytes-verified' if (len(data)==entry['size']
                    and hashlib.sha256(data).hexdigest()==entry['sha256']) else 'artifact-mismatch'
        except FileNotFoundError:
            item['status']='missing'
        except OSError:
            item['status']='unavailable'
        result['packages'].append(item)
    result['status']='bytes-verified-not-installable' if all(
        i['status']=='bytes-verified' for i in result['packages']) else 'hold'
    return result
