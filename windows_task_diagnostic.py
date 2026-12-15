"""Actual Windows Task Scheduler diagnostic, isolated generated task only.

No production registration or generic command runner. Task uses the current
interactive user and least privilege. No passwords or elevation. Requires a
reviewed exact frozen bundle in trusted same-user local scratch storage.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time
import xml.etree.ElementTree as ET

import runtime_policy
import runtime_bootstrap

NS='http://schemas.microsoft.com/windows/2004/02/mit/task'
N='{'+NS+'}'
SHA=re.compile(r'[a-f0-9]{64}')
NAME=re.compile(r'EinsteinDiagnostic-[a-f0-9]{32}')
SID=re.compile(r'S-1-[0-9]+(?:-[0-9]+){1,15}')
MAX_BUNDLE=512*1024*1024


def _path(p):
    p=Path(p)
    if (not p.is_absolute() or p.resolve()!=p or p.is_symlink()
            or getattr(p,'is_junction',lambda:False)() or p.parent==p
            or str(p).startswith('\\\\') or any(c in str(p) for c in ('"','%','\r','\n','\x00'))):
        raise ValueError('canonical local scheduler path required')
    return p


def bundle_digest(directory):
    root=_path(directory)
    if not root.is_dir():
        raise ValueError('bundle directory required')
    rows=[]
    total=0
    pending=[root]
    while pending:
        parent=pending.pop()
        for item in parent.iterdir():
            _path(item)
            info=item.lstat()
            name=item.relative_to(root).as_posix()
            if len(rows)>=10000 or len(name)>512:
                raise ValueError('bundle member budget')
            if stat.S_ISDIR(info.st_mode):
                rows.append([name,'directory'])
                pending.append(item)
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or total+info.st_size>MAX_BUNDLE:
                raise ValueError('invalid bundle file')
            with item.open('rb') as stream:
                data=stream.read(info.st_size+1)
            if len(data)!=info.st_size or item.stat().st_mtime_ns!=info.st_mtime_ns:
                raise ValueError('bundle changed')
            total+=len(data)
            rows.append([name,'file',len(data),hashlib.sha256(data).hexdigest()])
    return hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=True,separators=(',',':')).encode('ascii')).hexdigest()


def task_xml(name,executable,store,sid,reviewed_bundle,*,confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit diagnostic approval required')
    if not NAME.fullmatch(name) or not SID.fullmatch(sid) or not SHA.fullmatch(reviewed_bundle):
        raise ValueError('invalid task identity')
    exe,root=_path(executable),_path(store)
    if exe.name!='EinsteinDiagnostic.exe' or not exe.is_file() or not root.is_dir():
        raise ValueError('fixed frozen worker and runtime store required')
    if exe.parent.is_relative_to(root) or root.is_relative_to(exe.parent):
        raise ValueError('separate store required')
    if bundle_digest(exe.parent)!=reviewed_bundle:
        raise ValueError('bundle identity mismatch')
    consent=runtime_policy.background_status(root)
    p=consent['policy']
    if not consent['background_authorized'] or p['state']!='idle' or p['mode']!='offline' or p['archive_sha256']!=runtime_bootstrap.candidate()['sha256']:
        raise ValueError('independent offline consent required')
    # Deliberately no automatic trigger in this diagnostic. The native
    # scheduler must execute this action only after the explicit /Run test.
    task=ET.Element(N+'Task',{'version':'1.2'})
    reg=ET.SubElement(task,N+'RegistrationInfo')
    ET.SubElement(reg,N+'Description').text='Einstein generated diagnostic '+name
    principals=ET.SubElement(task,N+'Principals')
    principal=ET.SubElement(principals,N+'Principal',{'id':'Owner'})
    for tag,value in [('UserId',sid),('LogonType','InteractiveToken'),('RunLevel','LeastPrivilege')]:
        ET.SubElement(principal,N+tag).text=value
    settings=ET.SubElement(task,N+'Settings')
    for tag,value in [('MultipleInstancesPolicy','IgnoreNew'),('DisallowStartIfOnBatteries','false'),
                      ('StopIfGoingOnBatteries','false'),('StartWhenAvailable','false'),
                      ('AllowStartOnDemand','true'),('Enabled','true'),
                      ('Hidden','false'),('ExecutionTimeLimit','PT5M')]:
        ET.SubElement(settings,N+tag).text=value
    actions=ET.SubElement(task,N+'Actions',{'Context':'Owner'})
    action=ET.SubElement(actions,N+'Exec')
    ET.SubElement(action,N+'Command').text=str(exe)
    ET.SubElement(action,N+'Arguments').text=subprocess.list2cmdline(
        ['--internal-maintenance-worker','--directory',str(root),'--confirm-synthetic-worker','--background'])
    ET.SubElement(action,N+'WorkingDirectory').text=str(root)
    return ET.tostring(task,encoding='utf-16',xml_declaration=True)


def validate_export(raw,expected):
    """Check critical task semantics before run/delete; fail closed."""
    def parse(data):
        if len(data)>65536:
            raise ValueError('task XML budget')
        text=data.decode('utf-16') if data.startswith((b'\xff\xfe',b'\xfe\xff')) else data.decode('utf-8-sig')
        if '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():
            raise ValueError('unsafe XML')
        return ET.fromstring(text)
    actual,wanted=parse(raw),parse(expected)
    if actual.tag!=N+'Task' or wanted.tag!=N+'Task':
        return False
    # Scheduler may insert defaults and metadata. Compare the security-
    # relevant requested values; refuse extra principals/actions/triggers.
    for section in ('Principals','Actions'):
        a,b=actual.find(N+section),wanted.find(N+section)
        if a is None or b is None or len(a)!=1 or len(b)!=1:
            return False
        if a[0].tag!=b[0].tag:
            return False
        if section=='Actions' and (a.get('Context')!=b.get('Context') or len(a[0])!=3):
            return False
        if section=='Principals' and a[0].get('id')!=b[0].get('id'):
            return False
        for node in b[0]:
            if a[0].findtext(node.tag)!=node.text:
                return False
    triggers=actual.find(N+'Triggers')
    if triggers is not None and len(triggers):
        return False
    for path in ('RegistrationInfo/Description','Settings/MultipleInstancesPolicy','Settings/StartWhenAvailable',
                 'Settings/AllowStartOnDemand','Settings/Enabled','Settings/ExecutionTimeLimit'):
        path='/'.join(N+x for x in path.split('/'))
        if actual.findtext(path)!=wanted.findtext(path):
            return False
    return True


def _system(name):
    if os.name!='nt' or name not in ('schtasks.exe','whoami.exe'):
        raise ValueError('Windows diagnostic only')
    exe=Path(os.environ['SYSTEMROOT'])/'System32'/name
    if not exe.is_file():
        raise ValueError('system tool unavailable')
    return exe


def _call(tool,args):
    result=subprocess.run([str(_system(tool)),*args],stdin=subprocess.DEVNULL,
                          capture_output=True,timeout=30,shell=False)
    return result


def current_sid():
    # CSV output is independent of localized column headings.
    import csv
    r=_call('whoami.exe',['/user','/fo','csv','/nh'])
    if r.returncode:
        raise ValueError('current user unavailable')
    rows=list(csv.reader(r.stdout.decode('oem',errors='strict').splitlines()))
    if len(rows)!=1 or len(rows[0])!=2 or not SID.fullmatch(rows[0][1]):
        raise ValueError('unexpected current user output')
    return rows[0][1]


def _task(name,args):
    if not NAME.fullmatch(name):
        raise ValueError('generated task name required')
    return _call('schtasks.exe',args+['/TN',name])


def query(name):
    r=_task(name,['/Query','/XML'])
    return r.stdout if r.returncode==0 else None


def register(name,xml_path,expected,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    p=_path(xml_path)
    if not p.is_file() or p.stat().st_size>65536 or p.read_bytes()!=expected:
        raise ValueError('exact reviewed task XML required')
    if query(name) is not None:
        return {'status':'conflict'}
    # No /F: never overwrite an existing task.
    r=_task(name,['/Create','/XML',str(p)])
    if r.returncode:
        return {'status':'registration-unconfirmed'}
    observed=query(name)
    return {'status':'registered' if observed and validate_export(observed,expected) else 'registration-unconfirmed'}


def trigger(name,expected,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    observed=query(name)
    if not observed or not validate_export(observed,expected):
        return {'status':'conflict'}
    r=_task(name,['/Run'])
    return {'status':'triggered' if r.returncode==0 else 'trigger-unconfirmed'}


def remove(name,expected,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    observed=query(name)
    if observed is None:
        return {'status':'absent-or-unavailable'}
    if not validate_export(observed,expected):
        return {'status':'conflict'}
    r=_task(name,['/Delete','/F'])
    return {'status':'removed' if r.returncode==0 and query(name) is None else 'removal-unconfirmed'}
