"""Internal Windows diagnostic only. No executable is published or uploaded.

Exact build-tool wheel hashes from #48 evidence. Advisory query is a limited
PyPI-known-vulnerability gate, not a full security or distribution approval.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from windows_build_evidence import CANDIDATES,fetch,select,wheel_metadata,advisory_ids

PINS=(
    '500bd58c7bf7e584a8435adccbd763a0b918d5c12b08d74ff50fd79b2915458b',
    '20709535dc4e30d19b1767097ce622f40e12c3112b88d084a1289d01f1183f1b',
    '642743b4750de17e655e6711601b077bc6598dbfa3ba5fa2b2a35ce12b508dff',
    '29572ef2b1f17581046b3a2227d5c611fb25ec70ca1ba8554b24b0e69331a484',
    'da185cd2af68c08a6cd4481f7325ed600a88f6a813bad9dea07ab3ef73d8d8d6',
    '8a1513379d709975552d202d942d9837758905c8d01eb82b8bcc30918929e7b8',
    'ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2',
)


def metadata(name,version):
    import re
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',name) or not re.fullmatch(r'[A-Za-z0-9_.+-]{1,64}',version):
        raise ValueError('invalid package identity')
    return json.loads(fetch(f'https://pypi.org/pypi/{name}/{version}/json','pypi.org',4*1024*1024))


def acquire(wheelhouse):
    requirements=[]
    issues=[]
    audited=set()
    def audit(name,version,meta=None):
        key=(name.lower().replace('_','-'),version)
        if key in audited:
            return
        audited.add(key)
        ids=advisory_ids(metadata(name,version) if meta is None else meta)
        if ids:
            issues.append({'name':name,'version':version,'advisories':ids})
    for (name,version,filename),pin in zip(CANDIDATES,PINS,strict=True):
        meta=metadata(name,version)
        item=select(meta,name,version,filename)
        if item['digests']['sha256']!=pin:
            raise ValueError('pinned upstream digest changed')
        data=fetch(item['url'],'files.pythonhosted.org',item['size'])
        if len(data)!=item['size'] or hashlib.sha256(data).hexdigest()!=pin:
            raise ValueError('pinned bytes mismatch')
        info=wheel_metadata(data,name,version)
        audit(name,version,meta)
        for nested in info['nested_metadata']:
            audit(nested['name'],nested['version'])
        with (wheelhouse/filename).open('xb') as f:
            f.write(data)
        requirements.append(f'{name}=={version} --hash=sha256:{pin}')
    return requirements,issues,len(audited)


def clean_env():
    env={k:os.environ[k] for k in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA') if k in os.environ}
    env['PATH']=str(Path(env['SYSTEMROOT'])/'System32')
    env['PIP_CONFIG_FILE']=os.devnull
    env['PIP_DISABLE_PIP_VERSION_CHECK']='1'
    env['PIP_NO_INDEX']='1'
    return env


def command(args,cwd,env,timeout=120,parse=False):
    r=subprocess.run([str(a) for a in args],cwd=cwd,env=env,stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    if r.returncode:
        print(r.stdout.decode('utf-8','replace')[-6000:])
        print(r.stderr.decode('utf-8','replace')[-6000:])
        raise RuntimeError('diagnostic subprocess failed')
    return json.loads(r.stdout) if parse else None


def build(source,output):
    if sys.platform!='win32' or sys.version_info[:3]!=(3,12,10) or sys.maxsize<=2**32:
        raise ValueError('expected Windows x64 CPython 3.12.10 runner')
    source=Path(source).resolve()
    env=clean_env()
    with tempfile.TemporaryDirectory(prefix='einstein-frozen-ci-') as tmp:
        root=Path(tmp).resolve()
        wheels=root/'wheels'
        wheels.mkdir()
        requirements,issues,audited=acquire(wheels)
        if issues:
            return {'status':'advisory-hold','audited_versions':audited,'issues':issues,
                    'installed':False,'binary_built':False,'release_allowed':False}
        req=root/'requirements.txt'
        req.write_text('\n'.join(requirements)+'\n',encoding='ascii')
        venv=root/'venv'
        command([sys.executable,'-I','-m','venv','--copies',venv],root,env)
        python=venv/'Scripts/python.exe'
        command([python,'-I','-m','pip','--isolated','--disable-pip-version-check','--no-input',
                 'install','--no-index','--no-cache-dir','--only-binary=:all:',
                 '--require-hashes','--find-links',wheels,'-r',req],root,env)
        command([python,'-I','-m','pip','--isolated','check'],root,env)
        command([python,'-I','-m','PyInstaller','--noconfirm','--clean','--onedir','--console',
                 '--noupx','--name','EinsteinDiagnostic','--paths',source,
                 '--distpath',root/'dist','--workpath',root/'build','--specpath',root,
                 '--add-data',str(source/'contracts')+':contracts',
                 '--add-data',str(source/'pdf_text_worker.py')+':.',source/'frozen_trial.py'],root,env,240)
        bundle=root/'dist'/'EinsteinDiagnostic'
        # Generate a real internal ZIP and test its extracted bytes, never publish the binary.
        archive=root/'EinsteinDiagnostic.zip'
        member_hashes={}
        total=0
        with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for path in sorted(bundle.rglob('*')):
                if path.is_symlink() or getattr(path,'is_junction',lambda:False)():
                    raise ValueError('unexpected bundle link')
                if not path.is_file():
                    continue
                name=path.relative_to(bundle).as_posix()
                data=path.read_bytes()
                total+=len(data)
                if len(member_hashes)>=10000 or total>512*1024*1024:
                    raise ValueError('bundle budget exceeded')
                member_hashes[name]=hashlib.sha256(data).hexdigest()
                z.writestr(name,data)
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest()
        archive_size=archive.stat().st_size
        extracted=root/'extracted candidate'
        extracted.mkdir()
        with zipfile.ZipFile(archive) as z:
            if len(z.infolist())!=len(member_hashes) or set(z.namelist())!=set(member_hashes):
                raise ValueError('archive member mismatch')
            for name,sha in member_hashes.items():
                data=z.read(name)
                if hashlib.sha256(data).hexdigest()!=sha:
                    raise ValueError('archive hash mismatch')
                target=extracted/name
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(data)
        exe=extracted/'EinsteinDiagnostic.exe'
        workspace=root/'generated workspace'
        workspace.mkdir()
        args=[exe,'--directory',workspace]
        if command(args+['status'],root,env,parse=True)['workspace']['settings']['status']!='unavailable':
            raise RuntimeError('unexpected initial state')
        if list(workspace.iterdir()):
            raise RuntimeError('implicit initialization')
        if command(args+['init','--confirm-empty-private-directory'],root,env,parse=True)['status']!='initialized':
            raise RuntimeError('frozen initialization failed')
        if command(args+['status'],root,env,parse=True)['workspace']['settings']['status']!='available':
            raise RuntimeError('frozen status failed')
        login=command(args+['login','--confirm-manual-entry','--safe-mode'],root,env,parse=True)
        if login.get('status')!='skipped' or login.get('os_registration') is not False:
            raise RuntimeError('frozen guarded login route failed')
        smoke={k:command([exe,'--confirm-generated-native-smoke',k],root,env,timeout=540 if k=='pdf_index' else 90,parse=True)
               for k in ('desktop','preferences','models','backup','startup','picker','runtime','worker','personal','ai','conversation','search','text_index','copy','knowledge','ecosystem','pdf_index')}
        if any(smoke[k]['status']!='passed' for k in ('desktop','preferences','models','backup','startup','picker','runtime','worker','personal','ai','conversation','search','text_index','copy','knowledge','ecosystem','pdf_index')):
            raise RuntimeError('frozen GUI failed')
        from windows_task_diagnostic_drill import drill as task_drill
        scheduled=task_drill(exe,confirmed=True)
        if scheduled['status']!='passed':
            raise RuntimeError('native scheduled worker diagnostic failed')
        inventory=[]
        total=0
        for path in sorted(extracted.rglob('*')):
            if path.is_symlink():
                raise ValueError('unexpected bundle link')
            if path.is_file():
                data=path.read_bytes()
                total+=len(data)
                if len(inventory)>=10000 or total>512*1024*1024:
                    raise ValueError('bundle budget exceeded')
                inventory.append({'path':path.relative_to(extracted).as_posix(),'size':len(data),
                                  'sha256':hashlib.sha256(data).hexdigest()})
        return {'status':'diagnostic-passed','audited_versions':audited,'python':sys.version.split()[0],
                'binary_built':True,'file_count':len(inventory),'total_bytes':total,
                'native_gui':smoke,'native_task_scheduler':scheduled,'guarded_login':True,'files':inventory,'archive_sha256':archive_sha256,
                'archive_bytes':archive_size,'archive_members_verified':len(member_hashes),
                'release_allowed':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True)
    p.add_argument('--output',required=True)
    p.add_argument('--confirm-internal-generated-diagnostic',required=True,action='store_true')
    a=p.parse_args()
    result=build(a.source,a.output)
    with Path(a.output).open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k!='files'},sort_keys=True))
    return 0 if result['status']=='diagnostic-passed' else 1


if __name__=='__main__':
    raise SystemExit(main())
