"""Actual once-authorized pinned runtime maintenance with synthetic clock."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import installed_runtime as runtime
import runtime_policy as policy


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-runtime-policy-') as tmp:
        root=Path(tmp).resolve()
        runtime.initialize(root,confirmed=True)
        current=policy.initialize(root,confirmed=True)
        if policy.tick(root,now=100)['status']!='disabled':
            raise RuntimeError('manual default not respected')
        saved=policy.configure(root,current['revision'],mode='online',
                               interval=3600,confirmed=True)
        if saved['status']!='recorded':
            raise RuntimeError('policy configuration failed')
        first=policy.tick(root,now=100)
        if (first['status']!='completed' or first['maintenance']['status']!='activated'
                or not first['maintenance']['downloaded']):
            raise RuntimeError('automatic initial deployment failed')
        gen=first['maintenance']['generation']
        if policy.tick(root,now=101)['status']!='not-due':
            raise RuntimeError('duplicate attempt')
        if policy.tick(root,now=3700,safe_mode=True)['status']!='disabled':
            raise RuntimeError('safe mode not respected')
        # No download or extraction on a healthy subsequent invocation.
        with patch('runtime_cache.obtain',side_effect=RuntimeError('unexpected network')),patch('installed_runtime.bootstrap.extract',side_effect=RuntimeError('unexpected extraction')):
            reused=policy.tick(root,now=3700)
        if (reused['status']!='completed' or reused['maintenance']['status']!='healthy'
                or reused['maintenance']['generation']!=gen):
            raise RuntimeError('healthy installed runtime not reused')
        # Switch to offline once, then repair without any further confirmation.
        old=policy.read(root)
        if policy.configure(root,old['revision'],mode='offline',interval=3600,confirmed=True)['status']!='recorded':
            raise RuntimeError('offline policy failed')
        marker=root/'generations'/gen/'python'/'generated-damage.txt'
        marker.write_bytes(b'synthetic damage')
        with patch('runtime_cache.obtain',side_effect=RuntimeError('unexpected download')):
            fixed=policy.tick(root,now=7300)
        if (fixed['status']!='completed' or fixed['maintenance']['status']!='activated'
                or fixed['maintenance']['generation']==gen or fixed['maintenance']['downloaded']):
            raise RuntimeError('offline maintenance repair failed')
        if not marker.is_file():
            raise RuntimeError('old generation deleted')
        # Claim without completion simulates interrupted process; next tick holds.
        attempt=policy.claim(root,now=10900)
        if attempt['status']!='claimed' or policy.tick(root,now=20000)['status']!='reconcile-required':
            raise RuntimeError('interrupted operation not held')
        return {'status':'passed','scope':'generated-once-authorized-runtime-maintenance',
                'manual_default':True,'online_initial_install':True,'periodic_reuse':True,
                'offline_repair':True,'safe_mode':True,'interrupted_held':True,
                'system_path_modified':False,'production_install':False,'timer_installed':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
