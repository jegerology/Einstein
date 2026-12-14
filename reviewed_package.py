"""Actual reviewed-candidate third-party wheel installation diagnostic.

Fixed packaging 25.0 candidate already pinned by the V5 build. No generic
resolver, dynamic package names, production installer or system changes.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from windows_build_evidence import fetch,select,wheel_metadata
from frozen_build import advisory_ids
import runtime_bootstrap as bootstrap

NAME='packaging'
VERSION='25.0'
FILENAME='packaging-25.0-py3-none-any.whl'
SHA='29572ef2b1f17581046b3a2227d5c611fb25ec70ca1ba8554b24b0e69331a484'


def acquire(wheelhouse):
    meta=json.loads(fetch(f'https://pypi.org/pypi/{NAME}/{VERSION}/json','pypi.org',4*1024*1024))
    item=select(meta,NAME,VERSION,FILENAME)
    ids=advisory_ids(meta)
    if ids:
        raise ValueError('advisory hold: '+', '.join(ids))
    if item['digests']['sha256']!=SHA:
        raise ValueError('upstream digest mismatch')
    data=fetch(item['url'],'files.pythonhosted.org',item['size'])
    if len(data)!=item['size'] or hashlib.sha256(data).hexdigest()!=SHA:
        raise ValueError('artifact mismatch')
    info=wheel_metadata(data,NAME,VERSION)
    if info['requires_dist'] or info['nested_metadata'] or not info['license_files']:
        raise ValueError('unreviewed dependency or license metadata')
    path=wheelhouse/FILENAME
    with path.open('xb') as f:
        f.write(data)
    return path,{'name':NAME,'version':VERSION,'sha256':SHA,'bytes':len(data),
                 'license_expression':info['license_expression'],'license_files':info['license_files'],
                 'requires_dist':[],'advisory_ids':[]}


def verify(path):
    if (not path.is_file() or path.is_symlink() or path.name!=FILENAME
            or not 0<path.stat().st_size<=1024*1024):
        raise ValueError('artifact mismatch')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SHA:
        raise ValueError('artifact mismatch')


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-reviewed-package-') as tmp:
        root=Path(tmp).resolve()
        archive,_=bootstrap.obtain(root)
        runtime=root/'private runtime';runtime.mkdir()
        bootstrap.extract(archive,runtime)
        base=runtime/'python'/('python.exe' if os.name=='nt' else 'bin/python3.12')
        wheels=root/'wheelhouse';wheels.mkdir()
        wheel,evidence=acquire(wheels)
        verify(wheel)
        env=root/'component env'
        bootstrap._run(base,['-m','venv','--copies',str(env)],root)
        py=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        req=root/'requirements.txt'
        req.write_text(f'{NAME}=={VERSION} --hash=sha256:{SHA}\n',encoding='ascii')
        verify(wheel)
        bootstrap._run(py,['-m','pip','--isolated','--disable-pip-version-check','--no-input',
            'install','--no-index','--no-deps','--no-cache-dir','--only-binary=:all:',
            '--require-hashes','--find-links',str(wheels),'-r',str(req)],root)
        bootstrap._run(py,['-m','pip','--isolated','check'],root)
        result=json.loads(bootstrap._run(py,['-B','-c',
            "import packaging,json,sys; from packaging.version import Version; from packaging.specifiers import SpecifierSet; print(json.dumps(dict(version=packaging.__version__,semantic=Version('2.0')>Version('1.9'),compatible=Version('3.12.16') in SpecifierSet('>=3.12,<3.13'),prefix=sys.prefix,base=sys.base_prefix)))"],root))
        if (result['version']!=VERSION or result['semantic'] is not True or result['compatible'] is not True
                or Path(result['prefix']).resolve()!=env or Path(result['base']).resolve()!=runtime/'python'):
            raise ValueError('actual third-party functionality or runtime binding failed')
        with wheel.open('ab') as f:
            f.write(b'generated corruption')
        try:
            verify(wheel)
        except ValueError:
            pass
        else:
            raise ValueError('modified wheel not rejected')
        return {'status':'passed','scope':'pinned-third-party-package-diagnostic','package':evidence,
                'actual_functionality':True,'private_runtime':True,'tampered_rejected':True,
                'system_path_modified':False,'production_install':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
