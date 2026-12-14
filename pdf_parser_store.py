"""Persistent private PDF parser diagnostic, separate from Core.

Explicit first-time online deployment, offline reuse, full tree integrity
before/after a fixed worker. Trusted local owner, generated inputs only.
Not a production installer, sandbox, or automatic repair/rollback service.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

import installed_runtime
from instance_guard import workspace_instance
import runtime_bootstrap as bootstrap
import pdf_parser_drill as package
import pdf_text_worker as worker

ACTIVE='active.json'
GEN=re.compile(r'g-[a-f0-9]{32}')
SHA=re.compile(r'[a-f0-9]{64}')


def _root(directory):
    root=installed_runtime._root(directory)
    if root.parent==root or str(root).startswith('\\\\'):
        raise ValueError('private local store required')
    return root


def _active(root):
    p=root/ACTIVE
    if not os.path.lexists(p):
        return None
    if p.resolve()!=p or not p.is_file() or p.stat().st_nlink!=1 or p.stat().st_size>4096:
        raise ValueError('invalid parser pointer')
    value=json.loads(p.read_text(encoding='ascii'))
    if (type(value) is not dict or set(value)!={'generation','manifest','runtime_sha','wheel_sha'}
            or type(value['generation']) is not str or not GEN.fullmatch(value['generation'])
            or any(type(value[k]) is not str or not SHA.fullmatch(value[k]) for k in ('manifest','runtime_sha','wheel_sha'))):
        raise ValueError('invalid parser pointer')
    return value


def _verified(root,record):
    if record['runtime_sha']!=bootstrap.candidate()['sha256'] or record['wheel_sha']!=package.SHA:
        return None
    path=root/record['generation']
    try:
        return path if installed_runtime._manifest(path)==record['manifest'] else None
    except (ValueError,OSError,RuntimeError):
        return None


def _exe(path):
    return path/'python'/('python.exe' if os.name=='nt' else 'bin/python3.12')


def _call(path,source):
    # The worker and its dependencies live inside the verified generation.
    # -I ignores the host environment; -B avoids runtime bytecode writes.
    script=path/'python'/'einstein_pdf_worker.py'
    packages=path/'python'/'einstein_pdf_packages'
    loader="import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_path(sys.argv.pop(1),run_name='__main__')"
    result=json.loads(bootstrap._run(_exe(path),['-B','-c',loader,str(packages),str(script),
                      '--file',str(source),'--confirm-generated-pdf'],path))
    if (result.get('status')!='extracted' or result.get('parser_version')!=worker.VERSION
            or Path(result['prefix']).resolve()!=path/'python'
            or Path(result['base']).resolve()!=path/'python'):
        raise ValueError('parser binding failed')
    return result


def ensure(directory,*,online=False,confirmed=False):
    if type(online) is not bool or type(confirmed) is not bool:
        raise ValueError('explicit policy required')
    root=_root(directory)
    if not confirmed:
        return {'status':'confirmation-required'}
    with workspace_instance(root):
        old=_active(root)
        if old is not None:
            return {'status':'healthy' if _verified(root,old) else 'damaged-held',
                    'downloaded':False,'generation':old['generation']}
        if any(p.name!='.einstein-desktop.lock' for p in root.iterdir()):
            return {'status':'interrupted-held','downloaded':False}
        if not online:
            return {'status':'offline-unavailable','downloaded':False}
        gen='g-'+uuid.uuid4().hex
        path=root/gen;path.mkdir()
        with tempfile.TemporaryDirectory(prefix='.pdf-stage-',dir=root) as tmp:
            stage=Path(tmp)
            archive,_=bootstrap.obtain(stage)
            bootstrap.extract(archive,path)
            wheels=stage/'wheels';wheels.mkdir()
            wheel,evidence=package.acquire(wheels)
            if hashlib.sha256(wheel.read_bytes()).hexdigest()!=package.SHA:
                raise ValueError('wheel changed')
            # A disposable venv is used for pip; the persistent generation
            # holds only its own standalone Python and fixed parser package.
            venv=stage/'venv'
            bootstrap._run(_exe(path),['-m','venv','--copies',str(venv)],stage)
            py=venv/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
            req=stage/'requirements.txt'
            req.write_text(f'{package.NAME}=={package.VERSION} --hash=sha256:{package.SHA}\n',encoding='ascii')
            target=path/'python'/'einstein_pdf_packages'
            bootstrap._run(py,['-m','pip','--isolated','--disable-pip-version-check','--no-input',
                'install','--no-index','--no-deps','--no-cache-dir','--no-compile','--only-binary=:all:',
                '--require-hashes','--find-links',str(wheels),'--target',str(target),'-r',str(req)],stage)
            script=path/'python'/'einstein_pdf_worker.py'
            script.write_bytes(Path(worker.__file__).read_bytes())
            source=stage/'generated.pdf';source.write_bytes(package.fixture())
            manifest=installed_runtime._manifest(path)
            result=_call(path,source)
            if (result['pages']!=[{'page':1,'text':'Einstein generated PDF text'}]
                    or result['source_sha256']!=hashlib.sha256(source.read_bytes()).hexdigest()
                    or installed_runtime._manifest(path)!=manifest):
                raise ValueError('parser health or integrity failed')
            record=dict(generation=gen,manifest=manifest,runtime_sha=bootstrap.candidate()['sha256'],wheel_sha=package.SHA)
            pointer=stage/ACTIVE
            with pointer.open('x',encoding='ascii') as f:
                json.dump(record,f,sort_keys=True);f.flush();os.fsync(f.fileno())
            os.link(pointer,root/ACTIVE)
        return {'status':'activated','downloaded':True,'generation':gen,'package':evidence}


def extract_generated(directory,source,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    root=_root(directory)
    p=Path(source)
    expected=package.fixture()
    if (not p.is_absolute() or p.resolve()!=p or p.is_relative_to(root) or not p.is_file()
            or p.is_symlink() or p.stat().st_nlink!=1 or p.stat().st_size!=len(expected)):
        raise ValueError('only exact generated diagnostic PDF allowed')
    with p.open('rb') as stream:
        if stream.read(len(expected)+1)!=expected:
            raise ValueError('only exact generated diagnostic PDF allowed')
    with workspace_instance(root):
        row=_active(root)
        path=_verified(root,row) if row else None
        if path is None:
            return {'status':'parser-held'}
        result=_call(path,p)
        if _verified(root,row)!=path:
            return {'status':'parser-held'}
        return result
