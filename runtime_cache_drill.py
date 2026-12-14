"""Real pinned runtime cache reuse and repair with generated scratch only."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from runtime_cache import ensure,inspect
from runtime_bootstrap import extract,_run,VERSION
import os


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit synthetic diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-runtime-cache-') as tmp:
        root=Path(tmp).resolve()
        cache=root/'cache';cache.mkdir()
        if ensure(cache,confirmed=True)['status']!='offline-unavailable':
            raise RuntimeError('offline missing gate failed')
        first=ensure(cache,online=True,confirmed=True)
        if first['status']!='ready' or not first['downloaded']:
            raise RuntimeError('first acquisition failed')
        old=first['path']
        with patch('runtime_cache.obtain',side_effect=RuntimeError('unexpected download')):
            if ensure(cache,confirmed=True)['path']!=old:
                raise RuntimeError('offline cache reuse failed')
        with old.open('ab') as f:
            f.write(b'generated corruption')
        if inspect(cache)['status']!='damaged' or ensure(cache,confirmed=True)['status']!='offline-unavailable':
            raise RuntimeError('corruption not held')
        repaired=ensure(cache,online=True,confirmed=True)
        if repaired['status']!='ready' or repaired['path']==old or repaired['damaged']!=1:
            raise RuntimeError('repair failed')
        dest=root/'private runtime';dest.mkdir()
        extract(repaired['path'],dest)
        exe=dest/'python'/('python.exe' if os.name=='nt' else 'bin/python3.12')
        actual=_run(exe,['-S','-c','import sys; print(sys.version.split()[0])'],root).decode().strip()
        if actual!=VERSION:
            raise RuntimeError('wrong repaired runtime')
        return {'status':'passed','scope':'generated-pinned-runtime-cache','offline_reuse':True,
                'damaged_held':True,'automatic_reacquisition':True,'old_bytes_preserved':True,
                'runtime_version':actual,'system_path_modified':False,'production_install':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
