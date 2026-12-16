"""Actual Windows Task Scheduler diagnostic, isolated generated task only.

No production registration or generic command runner. Task uses the current
interactive user and least privilege. No passwords or elevation. Requires a
reviewed exact frozen bundle in trusted same-user local scratch storage.
"""
import base64
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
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


# Microsoft's Task Scheduler schema defines defaults for these optional
# settings. Missing required identity or action fields are never accepted.
_DEFAULTS={'MultipleInstancesPolicy':'IgnoreNew','StartWhenAvailable':'false',
           'AllowStartOnDemand':'true','Enabled':'true','Hidden':'false',
           'DisallowStartIfOnBatteries':'true','StopIfGoingOnBatteries':'true'}
_BOOLEAN={'StartWhenAvailable','AllowStartOnDemand','Enabled','Hidden',
          'DisallowStartIfOnBatteries','StopIfGoingOnBatteries'}


def _parse(data):
    if type(data) is not bytes or len(data)>65536:
        raise ValueError('task XML budget')
    if data.startswith((b'\xff\xfe',b'\xfe\xff')):
        text=data.decode('utf-16')
    elif data.startswith(b'<\x00'):
        text=data.decode('utf-16-le')
    else:
        text=data.decode('utf-8-sig')
    if '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():
        raise ValueError('unsafe XML')
    return ET.fromstring(text)


def _one(parent,tag):
    rows=parent.findall(N+tag)
    return rows[0] if len(rows)==1 else None


def _setting(parent,tag):
    nodes=parent.findall(N+tag)
    if len(nodes)>1:
        return None
    value=nodes[0].text if nodes else _DEFAULTS.get(tag)
    if tag in _BOOLEAN:
        return {'1':'true','0':'false'}.get(value,value)
    return value


def _duration(value):
    # Canonicalize the limited equivalent PT... duration forms emitted by
    # the scheduler; do not accept unbounded or calendar-dependent periods.
    if type(value) is not str:
        return None
    m=re.fullmatch(r'PT(?:(\d{1,4})H)?(?:(\d{1,4})M)?(?:(\d{1,4})S)?',value)
    if not m or not any(m.groups()):
        return None
    h,minutes,seconds=(int(v or '0') for v in m.groups())
    return h*3600+minutes*60+seconds


@dataclass(frozen=True)
class NativeExport:
    xml: bytes
    run_level: int


def _least_privilege(principal,*,allow_omission=False):
    levels=principal.findall(N+'RunLevel')
    if not levels:
        return allow_omission
    return (len(levels)==1 and not len(levels[0]) and not levels[0].attrib
            and levels[0].text=='LeastPrivilege')


def export_mismatches(raw,expected):
    """Return field names only; never log task paths, account or argument text."""
    native=isinstance(raw,NativeExport)
    if native and (type(raw.run_level) is not int or raw.run_level!=0):
        return ['Principal/RunLevel']
    try:
        actual,wanted=_parse(raw.xml if native else raw),_parse(expected)
    except (ValueError,UnicodeError,ET.ParseError):
        return ['XML']
    if actual.tag!=N+'Task' or wanted.tag!=N+'Task':
        return ['Task']
    errors=[]
    a,b=_one(actual,'Principals'),_one(wanted,'Principals')
    pa,pb=_one(a,'Principal') if a is not None else None,_one(b,'Principal') if b is not None else None
    if a is None or b is None or len(a)!=1 or len(b)!=1 or pa is None or pb is None:
        errors.append('Principals')
    else:
        # Principal IDs are references internal to the XML, not user identity.
        # Accept a normalized ID only when the action context still binds to it.
        # Windows may omit RunLevel. Only an independent COM reading of
        # TASK_RUNLEVEL_LUA (0) permits that omission in the native export.
        if not _least_privilege(pb) or not _least_privilege(pa,allow_omission=native):
            errors.append('Principal/RunLevel')
        for tag in ('UserId','LogonType'):
            x,y=_one(pa,tag),_one(pb,tag)
            if x is None or y is None or x.text!=y.text:
                errors.append('Principal/'+tag)
        if any(node.tag not in {N+t for t in ('UserId','LogonType','RunLevel','DisplayName')} for node in pa):
            errors.append('Principal/extra')
    a,b=_one(actual,'Actions'),_one(wanted,'Actions')
    ea,eb=_one(a,'Exec') if a is not None else None,_one(b,'Exec') if b is not None else None
    if a is None or b is None or len(a)!=1 or len(b)!=1 or ea is None or eb is None or len(ea)!=3:
        errors.append('Actions')
    else:
        if pa is None or pb is None or not pa.get('id') or a.get('Context')!=pa.get('id') or b.get('Context')!=pb.get('id'):
            errors.append('Actions/Context')
        for tag in ('Command','Arguments','WorkingDirectory'):
            x,y=_one(ea,tag),_one(eb,tag)
            if x is None or y is None or x.text!=y.text:
                errors.append('Exec/'+tag)
    triggers=actual.findall(N+'Triggers')
    if len(triggers)>1 or any(len(node) for node in triggers):
        errors.append('Triggers')
    ar,wr=_one(actual,'RegistrationInfo'),_one(wanted,'RegistrationInfo')
    if ar is None or wr is None or _one(ar,'Description') is None or _one(wr,'Description') is None or ar.findtext(N+'Description')!=wr.findtext(N+'Description'):
        errors.append('RegistrationInfo/Description')
    a,b=_one(actual,'Settings'),_one(wanted,'Settings')
    if a is None or b is None:
        errors.append('Settings')
    else:
        for tag in _DEFAULTS:
            if _setting(a,tag)!=_setting(b,tag) or _setting(a,tag) is None:
                errors.append('Settings/'+tag)
        x,y=(_duration(_one(parent,'ExecutionTimeLimit').text) if _one(parent,'ExecutionTimeLimit') is not None else None for parent in (a,b))
        if x is None or y is None or x!=y:
            errors.append('Settings/ExecutionTimeLimit')
    return errors


def validate_export(raw,expected):
    return not export_mismatches(raw,expected)


def _system(name):
    if os.name!='nt' or name not in ('schtasks.exe','whoami.exe','powershell.exe'):
        raise ValueError('Windows diagnostic only')
    system=Path(os.environ['SYSTEMROOT'])/'System32'
    exe=(system/'WindowsPowerShell'/'v1.0'/name if name=='powershell.exe' else system/name)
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
    """Return native XML and configured run level, or confirmed absence.

    A failed schtasks query is ambiguous (absent, denied, service error).
    Use the native COM service in a fixed noninteractive PowerShell reader.
    No other task names or definitions are emitted.
    """
    if not NAME.fullmatch(name):
        raise ValueError('generated task name required')
    script=(
        "$ErrorActionPreference='Stop';"
        "$service=New-Object -ComObject Schedule.Service;"
        "$service.Connect();"
        "$tasks=$service.GetFolder('\\').GetTasks(1);"
        "if($tasks.Count -gt 10000){throw 'task budget'};"
        "$match=@($tasks|Where-Object {$_.Name -ieq '"+name+"'});"
        "if($match.Count -eq 0){[Console]::WriteLine('ABSENT')}"
        "elseif($match.Count -eq 1){"
        "$level=$match[0].Definition.Principal.RunLevel;"
        "if($null -eq $level){throw 'run level unavailable'};"
        "[Console]::WriteLine('XML:'+[string]$level+':'+"
        "[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($match[0].Xml)))}"
        "else{throw 'task identity conflict'}")
    r=_call('powershell.exe',['-NoLogo','-NoProfile','-NonInteractive','-Command',script])
    if r.returncode or len(r.stdout)>90000:
        raise RuntimeError('native task query unavailable')
    value=r.stdout.strip()
    if value==b'ABSENT':
        return None
    if not value.startswith((b'XML:0:',b'XML:1:')):
        raise RuntimeError('unexpected native task query output')
    try:
        raw=base64.b64decode(value[6:],validate=True)
    except ValueError as exc:
        raise RuntimeError('invalid native task query encoding') from exc
    if not raw or len(raw)>65536:
        raise RuntimeError('native task XML budget')
    return NativeExport(raw,int(value[4:5]))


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
        return {'status':'registration-unconfirmed','created':False}
    # Preserve the successful /Create receipt even if the verification
    # service is temporarily unavailable. Cleanup must re-read the definition.
    try:
        observed=query(name)
    except (OSError,RuntimeError,subprocess.SubprocessError,ValueError):
        return {'status':'registration-unconfirmed','created':True,'mismatches':['Query']}
    errors=export_mismatches(observed,expected) if observed is not None else ['Query']
    result={'status':'registered' if not errors else 'registration-unconfirmed',
            'created':True,'mismatches':errors}
    if not errors and isinstance(observed,NativeExport):
        principal=_parse(observed.xml).find(N+'Principals/'+N+'Principal')
        result['run_level_source']='com-only' if principal.find(N+'RunLevel') is None else 'com-and-xml'
    return result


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
    errors=export_mismatches(observed,expected)
    if errors:
        return {'status':'conflict','mismatches':errors}
    r=_task(name,['/Delete','/F'])
    return {'status':'removed' if r.returncode==0 and query(name) is None else 'removal-unconfirmed'}
