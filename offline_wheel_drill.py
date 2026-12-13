"""Actual offline pip install drill using only two fixed generated wheel fixtures.

No caller-supplied package, package index, download, persistent environment,
third-party dependency or arbitrary execution. venv is not a security sandbox.
"""
import argparse
import base64
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from environment_lock import inspect
from environment_drill import _run

NAME='einstein-fixture-dependency'
MODULE='einstein_fixture_dependency'
VERSIONS=('1.0.0','2.0.0')


def fixture_wheel(version):
    if version not in VERSIONS:
        raise ValueError('generated fixtures only')
    dist=f'{MODULE}-{version}.dist-info'
    payload={
        MODULE+'.py':f'VERSION = {version!r}\n'.encode('ascii'),
        dist+'/METADATA':f'Metadata-Version: 2.1\nName: {NAME}\nVersion: {version}\n\n'.encode('ascii'),
        dist+'/WHEEL':b'Wheel-Version: 1.0\nGenerator: einstein-generated-fixture\nRoot-Is-Purelib: true\nTag: py3-none-any\n'
    }
    record=io.StringIO(newline='')
    writer=csv.writer(record,lineterminator='\n')
    for name,data in sorted(payload.items()):
        h=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode('ascii').rstrip('=')
        writer.writerow((name,'sha256='+h,len(data)))
    writer.writerow((dist+'/RECORD','',''))
    payload[dist+'/RECORD']=record.getvalue().encode('ascii')
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_STORED) as z:
        for name,data in sorted(payload.items()):
            item=zipfile.ZipInfo(name,(2020,1,1,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            z.writestr(item,data)
    return f'{MODULE}-{version}-py3-none-any.whl',output.getvalue()


def _env():
    allowed=('SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','TEMP','TMP','TMPDIR')
    result={k:os.environ[k] for k in allowed if k in os.environ}
    result['PIP_CONFIG_FILE']=os.devnull
    result['PIP_DISABLE_PIP_VERSION_CHECK']='1'
    result['PIP_NO_INDEX']='1'
    return result


def _pip(executable,requirements,wheelhouse,root):
    result=subprocess.run([str(executable),'-I','-m','pip','--isolated',
                           '--disable-pip-version-check','--no-input','install',
                           '--no-index','--no-deps','--no-cache-dir','--only-binary=:all:',
                           '--require-hashes','--find-links',str(wheelhouse),'-r',str(requirements)],
                          env=_env(),cwd=root,stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90,check=False)
    return result.returncode


def _prepare(root,wheels,component,version):
    name,data=fixture_wheel(version)
    wheel=wheels/name
    with wheel.open('xb') as stream:
        stream.write(data)
    sha=hashlib.sha256(data).hexdigest()
    lock={'schema':1,'component':component,'version':version,
          'packages':[{'name':NAME,'version':version,'wheel':name,'sha256':sha,'size':len(data)}]}
    raw=json.dumps(lock,sort_keys=True).encode()
    report=inspect(raw,wheels,reviewed_sha256=hashlib.sha256(raw).hexdigest())
    if report['status']!='bytes-verified-not-installable':
        raise ValueError('generated artifact verification failed')
    # Only bytes produced by the fixed fixture function are admitted here.
    target=root/component
    _run(sys.executable,['-m','venv','--copies',str(target)],root)
    python=target/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    req=root/(component+'.txt')
    req.write_text(f'{NAME}=={version} --hash=sha256:{sha}\n',encoding='ascii')
    if _pip(python,req,wheels,root)!=0:
        raise ValueError('offline fixture install failed')
    return python,req,wheel


def _version(executable,root):
    return _run(executable,['-c',f'import {MODULE} as m; print(m.VERSION)'],root).decode('ascii').strip()


def drill(*,confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit synthetic confirmation required')
    with tempfile.TemporaryDirectory(prefix='einstein-wheel-drill-') as tmp:
        root=Path(tmp).resolve()
        wheels=root/'wheelhouse'
        wheels.mkdir()
        a,_,_= _prepare(root,wheels,'component-a',VERSIONS[0])
        b,req,wheel= _prepare(root,wheels,'component-b',VERSIONS[1])
        observed=[_version(p,root) for p in (a,b,a)]
        if observed!=['1.0.0','2.0.0','1.0.0']:
            raise ValueError('dependency isolation failed')
        # A new separate environment must reject changed bytes even when
        # the filename and expected version remain the same.
        wheel.write_bytes(wheel.read_bytes()+b'tampered')
        target=root/'reject'
        _run(sys.executable,['-m','venv','--copies',str(target)],root)
        python=target/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        if _pip(python,req,wheels,root)==0:
            raise ValueError('pip accepted altered bytes')
        if _version(a,root)!='1.0.0' or _version(b,root)!='2.0.0':
            raise ValueError('existing environments changed')
    return {'status':'passed','scope':'generated-offline-wheel-install',
            'versions':observed,'tampered_rejected':True,'existing_preserved':True,
            'persistent_install':False,'security_sandbox':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(confirmed=a.confirm_synthetic_drill),sort_keys=True))


if __name__=='__main__':
    main()
