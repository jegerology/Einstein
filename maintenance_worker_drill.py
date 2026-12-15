"""Actual separate-process maintenance worker test, offline generated store."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import installed_runtime as runtime
import runtime_policy as policy


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-worker-') as tmp:
        root=Path(tmp).resolve()
        runtime.initialize(root,confirmed=True)
        p=policy.initialize(root,confirmed=True)
        def call(*args):
            script=Path(__file__).resolve().with_name('maintenance_worker.py')
            cmd=([sys.executable,'--internal-maintenance-worker'] if getattr(sys,'frozen',False)
                 else [sys.executable,str(script)])
            result=subprocess.run(cmd+['--directory',str(root),'--confirm-synthetic-worker',*args],
                                  capture_output=True,timeout=30,cwd=root)
            return result.returncode,json.loads(result.stdout)
        if call()[1]['status']!='disabled':
            raise RuntimeError('manual default failed')
        policy.configure(root,p['revision'],mode='offline',interval=3600,confirmed=True)
        if call('--safe-mode')[1]['status']!='disabled':
            raise RuntimeError('safe mode failed')
        if call('--background')[1]['status']!='background-consent-required':
            raise RuntimeError('foreground policy incorrectly authorizes background')
        revision=policy.read(root)['revision']
        grant=policy.configure_background(root,revision,enabled=True,confirmed=True)
        if grant['status']!='recorded' or not grant['background_authorized']:
            raise RuntimeError('background consent not recorded')
        rc,first=call('--background')
        if rc!=0 or first['status']!='completed' or first['maintenance']['status']!='offline-unavailable':
            raise RuntimeError('worker did not use durable offline policy')
        if call('--background')[1]['status']!='not-due':
            raise RuntimeError('duplicate worker attempt')
        before=policy.read(root)
        revoked=policy.configure_background(root,before['revision'],enabled=False,confirmed=True)
        if revoked['status']!='recorded' or call('--background')[1]['status']!='background-consent-required':
            raise RuntimeError('revoked consent did not stop new background claim')
        before=policy.read(root)
        if policy.claim(root,now=before['last_attempt']+3600)['status']!='claimed':
            raise RuntimeError('interruption fixture failed')
        rc,held=call()
        if rc==0 or held['status']!='reconcile-required':
            raise RuntimeError('unknown outcome not held')
        return {'status':'passed','scope':'generated-independent-maintenance-worker',
                'separate_process':True,'offline_policy':True,'independent_background_consent':True,'revocation_held':True,'duplicate_held':True,
                'interrupted_held':True,'safe_mode':True,'os_registration':False,
                'daemon_started':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
