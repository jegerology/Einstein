"""Reviewed scheduler action plan only. Never registers an OS task.

Fixed frozen entry, separate private diagnostic runtime store, no elevation,
no shell, no generic arguments or arbitrary task execution.
"""
from pathlib import Path
import hashlib
import re
import subprocess

SHA=re.compile(r'[a-f0-9]{64}')


def plan(executable,store,*,reviewed_sha256=None,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','registration_allowed':False}
    exe=Path(executable)
    root=Path(store)
    if (not exe.is_absolute() or exe!=exe.resolve() or not exe.is_file()
            or exe.suffix.lower()!='.exe' or exe.is_symlink()
            or getattr(exe,'is_junction',lambda:False)()
            or not root.is_absolute() or root!=root.resolve() or not root.is_dir()
            or root.is_symlink() or getattr(root,'is_junction',lambda:False)()):
        raise ValueError('reviewed local paths required')
    for p in (exe,root):
        value=str(p)
        if any(c in value for c in ('"','%','\r','\n','\x00')) or value.startswith('\\\\'):
            raise ValueError('unsupported scheduler path')
    if type(reviewed_sha256) is not str or not SHA.fullmatch(reviewed_sha256):
        return {'status':'review-required','registration_allowed':False}
    h=hashlib.sha256()
    size=0
    with exe.open('rb') as f:
        while chunk:=f.read(1024*1024):
            size+=len(chunk)
            if size>128*1024*1024:
                raise ValueError('executable budget')
            h.update(chunk)
    if h.hexdigest()!=reviewed_sha256:
        return {'status':'artifact-mismatch','registration_allowed':False}
    from runtime_policy import read
    p=read(root)
    from runtime_bootstrap import candidate
    if p['mode']=='manual' or p['state']!='idle' or p['archive_sha256']!=candidate()['sha256']:
        return {'status':'policy-hold','registration_allowed':False}
    args=['--internal-maintenance-worker','--directory',str(root),'--confirm-synthetic-worker']
    return {'status':'planned-not-registered','program':str(exe),
            'arguments':subprocess.list2cmdline(args),'working_directory':str(root),
            'interval_seconds':p['interval'],'run_level':'least-privilege',
            'multiple_instances':'ignore-new','start_when_available':False,
            'registration_allowed':False,'os_registration':False}
