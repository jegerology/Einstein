"""Fixed uv adapter diagnostic; no arbitrary package resolution or commands.

Pin official wheel bytes independently; live PyPI advisory check is limited
and does not cover embedded Rust/native libraries. Generated scratch only.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from windows_build_evidence import fetch,select,wheel_metadata
from frozen_build import advisory_ids
import runtime_bootstrap as bootstrap
from offline_wheel_drill import fixture_wheel,NAME,MODULE

VERSION='0.13.15'
PINS={
    'win32':('uv-0.13.15-py3-none-win_amd64.whl','6183584b554ee33119f58fde4fb7b30bbabc31515a8b4f6bcc7933dc9810c97b'),
    'linux':('uv-0.13.15-py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl','58264a947daa2a6da71cd7d63542c0cb3369e70aec905fa13d936d7c67c93b28'),
}


def acquire(directory):
    bootstrap.candidate() # fixed supported x64 platform gate
    filename,sha=PINS[sys.platform]
    meta=json.loads(fetch(f'https://pypi.org/pypi/uv/{VERSION}/json','pypi.org',4*1024*1024))
    item=select(meta,'uv',VERSION,filename)
    if item['digests']['sha256']!=sha:
        raise ValueError('upstream pin mismatch')
    ids=advisory_ids(meta)
    if ids:
        raise ValueError('uv advisory hold: '+', '.join(ids))
    data=fetch(item['url'],'files.pythonhosted.org',item['size'])
    if len(data)!=item['size'] or hashlib.sha256(data).hexdigest()!=sha:
        raise ValueError('uv archive mismatch')
    info=wheel_metadata(data,'uv',VERSION)
    if info['nested_metadata']:
        raise ValueError('unreviewed nested package metadata')
    with (directory/filename).open('xb') as f:
        f.write(data)
    return {'version':VERSION,'sha256':sha,'filename':filename,'bytes':len(data),
            'license_expression':info['license_expression'],'license_files':info['license_files'],
            'requires_dist':info['requires_dist'],'advisory_ids':[]}


def _python(env):
    return env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')


def _run(uv,args,root,*,expect_success=True):
    env={k:os.environ[k] for k in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','TEMP','TMP','TMPDIR') if k in os.environ}
    env.update({'PATH':str(Path(env['SYSTEMROOT'])/'System32') if os.name=='nt' else '/usr/bin:/bin',
                'UV_PYTHON_DOWNLOADS':'never','UV_NO_CONFIG':'1','UV_NO_PROGRESS':'1',
                'UV_CACHE_DIR':str(root/'uv-cache'),'UV_PYTHON_INSTALL_DIR':str(root/'uv-python'),
                'UV_TOOL_DIR':str(root/'uv-tools'),'UV_TOOL_BIN_DIR':str(root/'uv-bin')})
    p=subprocess.run([str(uv),'--no-config','--offline','--no-cache',*map(str,args)],cwd=root,env=env,
                     stdin=subprocess.DEVNULL,capture_output=True,timeout=120)
    if expect_success and p.returncode:
        raise ValueError('uv subprocess failed: '+p.stderr.decode('utf-8','replace')[-2000:])
    return p


def _fixture(root,version):
    wheels=root/'wheels';wheels.mkdir()
    name,data=fixture_wheel(version)
    path=wheels/name;path.write_bytes(data)
    req=root/'requirements.txt'
    req.write_text(f'{NAME}=={version} --hash=sha256:{hashlib.sha256(data).hexdigest()}\n',encoding='ascii')
    return wheels,req,path


def _verify_fixture(path,version):
    name,data=fixture_wheel(version)
    if path.name!=name or not path.is_file() or path.is_symlink() or path.stat().st_size!=len(data):
        raise ValueError('fixture artifact mismatch')
    if hashlib.sha256(path.read_bytes()).digest()!=hashlib.sha256(data).digest():
        raise ValueError('fixture artifact mismatch')


def _install(uv,base,root,version,*,tamper=False):
    root.mkdir()
    wheels,req,artifact=_fixture(root,version)
    if tamper:
        artifact.write_bytes(artifact.read_bytes()+b'tampered')
    try:
        _verify_fixture(artifact,version)
    except ValueError:
        if tamper:
            return None
        raise
    if tamper:
        raise ValueError('independent preflight failed to reject tampering')
    target=root/'component env'
    _run(uv,['venv','--python',base,'--no-python-downloads',target],root)
    py=_python(target)
    _run(uv,['pip','install','--python',py,'--no-index','--no-deps','--only-binary',':all:',
                    '--require-hashes','--find-links',wheels,'-r',req],root)
    _run(uv,['pip','check','--python',py],root)
    return py


def _probe(py,root,base_prefix):
    observed=json.loads(bootstrap._run(py,['-B','-c',
        f'import json,sys,{MODULE} as m; print(json.dumps(dict(version=m.VERSION,prefix=sys.prefix,base=sys.base_prefix)))'],root))
    if Path(observed['base']).resolve()!=base_prefix or Path(observed['prefix']).resolve()==base_prefix:
        raise ValueError('runtime binding mismatch')
    return observed['version']


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated uv drill required')
    with tempfile.TemporaryDirectory(prefix='einstein-uv-') as tmp:
        root=Path(tmp).resolve()
        archive,_=bootstrap.obtain(root)
        private=root/'private runtime';private.mkdir()
        bootstrap.extract(archive,private)
        base=private/'python'/('python.exe' if os.name=='nt' else 'bin/python3.12')
        wheels=root/'uv-wheels';wheels.mkdir()
        evidence=acquire(wheels)
        req=root/'uv-requirements.txt'
        req.write_text(f'uv=={VERSION} --hash=sha256:{evidence["sha256"]}\n',encoding='ascii')
        tool=root/'uv tool'
        bootstrap._run(base,['-m','venv','--copies',str(tool)],root)
        bootstrap._run(_python(tool),['-m','pip','--isolated','--disable-pip-version-check','--no-input',
            'install','--no-index','--no-deps','--no-cache-dir','--only-binary=:all:','--require-hashes',
            '--find-links',str(wheels),'-r',str(req)],root)
        uv=tool/('Scripts/uv.exe' if os.name=='nt' else 'bin/uv')
        result=_run(uv,['--version'],root).stdout.decode('ascii','replace').strip()
        if not result.startswith('uv '+VERSION+' ') and result!='uv '+VERSION:
            raise ValueError('uv identity mismatch')
        a=_install(uv,base,root/'a','1.0.0')
        b=_install(uv,base,root/'b','2.0.0')
        _install(uv,base,root/'bad','2.0.0',tamper=True)
        observed=[_probe(p,root,private/'python') for p in (a,b,a)]
        if observed!=['1.0.0','2.0.0','1.0.0']:
            raise ValueError('component isolation failed')
        return {'status':'passed','scope':'generated-pinned-uv-adapter','uv':evidence,
                'versions':observed,'tampered_rejected_by_einstein_preflight':True,'explicit_private_python':True,
                'system_path_modified':False,'production_install':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
