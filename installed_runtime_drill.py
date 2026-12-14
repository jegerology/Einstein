"""Real pinned runtime deployment/reuse and offline repair in a scratch store."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import installed_runtime as runtime
import runtime_bootstrap as bootstrap


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('generated diagnostic confirmation required')
    with tempfile.TemporaryDirectory(prefix='einstein-installed-runtime-') as tmp:
        root=Path(tmp).resolve()
        runtime.initialize(root,confirmed=True)
        if runtime.inspect(root)['status']!='missing':
            raise RuntimeError('unexpected initial state')
        if runtime.ensure(root,confirmed=True)['status']!='offline-unavailable':
            raise RuntimeError('offline missing runtime not held')
        first=runtime.ensure(root,online=True,confirmed=True)
        if first['status']!='activated' or not first['downloaded']:
            raise RuntimeError('initial deployment failed')
        with patch('runtime_cache.obtain',side_effect=RuntimeError('unexpected download')),patch('installed_runtime.bootstrap.extract',side_effect=RuntimeError('unexpected reinstall')):
            again=runtime.ensure(root,confirmed=True)
            if again['status']!='healthy' or again['changed'] or again['generation']!=first['generation']:
                raise RuntimeError('installed runtime not reused')
        old=root/'generations'/first['generation']
        # Damage a generated generation's tree without running its interpreter.
        marker=old/'python'/'einstein-generated-damage.txt'
        marker.write_bytes(b'generated unexpected file')
        with patch('installed_runtime._probe',side_effect=RuntimeError('damaged runtime executed')):
            if runtime.inspect(root)['status']!='damaged':
                raise RuntimeError('unexpected file not detected')
        # Simulate an interrupted previous stage: it must never become active.
        orphan=root/'generations'/('g-'+'0'*32)
        orphan.mkdir()
        (orphan/'partial.txt').write_bytes(b'generated interrupted stage')
        with patch('runtime_cache.obtain',side_effect=RuntimeError('unexpected network')):
            fixed=runtime.ensure(root,confirmed=True)
        if (fixed['status']!='activated' or fixed['generation']==first['generation']
                or fixed['downloaded'] or fixed['revision']!=first['revision']+1):
            raise RuntimeError('offline runtime repair failed')
        if marker.read_bytes()!=b'generated unexpected file' or not (orphan/'partial.txt').is_file():
            raise RuntimeError('old generation or interrupted stage deleted')
        if runtime.inspect(root)['status']!='healthy':
            raise RuntimeError('repaired runtime not healthy')
        with patch('installed_runtime._probe',side_effect=RuntimeError('revoked runtime executed')):
            held=runtime.ensure(root,confirmed=True,revoked=frozenset((bootstrap.candidate()['sha256'],)))
            if held['status']!='revoked' or held['changed']:
                raise RuntimeError('revocation gate failed')
        return {'status':'passed','scope':'generated-installed-runtime-lifecycle',
                'initial_download_and_deployment':True,'installed_reuse':True,
                'tree_verified_before_execution':True,'offline_repair':True,
                'damaged_and_interrupted_preserved':True,'revoked_execution_held':True,
                'system_path_modified':False,'production_install':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
