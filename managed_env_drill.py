"""Actual generated offline install, rebuild, update and rollback lifecycle."""
import argparse
import json
from pathlib import Path
import tempfile
from managed_fixture_env import initialize,maintain,status,rollback,_DIGEST,MODULE
import os
import sys


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated drill required')
    with tempfile.TemporaryDirectory(prefix='einstein-managed-') as tmp:
        root=Path(tmp).resolve()
        initialize(root,confirmed=True)
        a=maintain(root,'component-a',allowed=('1.0.0',),confirmed=True)
        b=maintain(root,'component-b',allowed=('2.0.0',),confirmed=True)
        if a['status']!='activated' or b['status']!='activated':
            raise RuntimeError('initial automatic install failed')
        old=a['active']
        second=b['active']
        if old['version']!='1.0.0' or second['version']!='2.0.0':
            raise RuntimeError('wrong initial versions')
        if maintain(root,'component-a',confirmed=True)['status']!='healthy':
            raise RuntimeError('unrequested update')
        failed=maintain(root,'component-a',update=True,confirmed=True,fail_health=True)
        if failed['status']!='health-failed' or status(root,'component-a')!=old:
            raise RuntimeError('failed upgrade changed active generation')
        new=maintain(root,'component-a',update=True,confirmed=True)
        if new['status']!='activated' or new['active']['version']!='2.0.0':
            raise RuntimeError('upgrade failed')
        held=rollback(root,'component-a',revoked=frozenset((_DIGEST['1.0.0'],)),confirmed=True)
        if held['status']!='held' or status(root,'component-a')!=new['active']:
            raise RuntimeError('revoked rollback allowed')
        back=rollback(root,'component-a',confirmed=True)
        if back['status']!='rolled-back' or back['active']['generation']!=old['generation']:
            raise RuntimeError('rollback failed')
        env=root/old['generation']/'environment'
        site=env/'Lib'/'site-packages' if os.name=='nt' else env/'lib'/f'python{sys.version_info.major}.{sys.version_info.minor}'/'site-packages'
        (site/(MODULE+'.py')).write_bytes(b'# damaged generated fixture\n')
        if status(root,'component-a')['status']!='broken':
            raise RuntimeError('damage not detected')
        repaired=maintain(root,'component-a',confirmed=True)
        if (repaired['status']!='activated' or repaired['active']['version']!='1.0.0'
                or repaired['active']['generation']==old['generation']):
            raise RuntimeError('repair did not rebuild same version')
        if status(root,'component-b')!=second:
            raise RuntimeError('other component changed')
    return {'status':'passed','scope':'generated-managed-env-lifecycle',
            'auto_install':True,'repair_new_generation':True,'upgrade':True,'rollback':True,
            'failed_upgrade_preserved':True,'revoked_rollback_held':True,'other_component_preserved':True,
            'real_user_environment':False,'production_installer':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
