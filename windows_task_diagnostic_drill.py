"""Actual Task Scheduler lifecycle with the extracted frozen diagnostic only."""
import argparse
import json
from pathlib import Path
import tempfile
import time
import uuid

import installed_runtime
import runtime_policy as policy
import windows_task_diagnostic as task
from instance_guard import InstanceUnavailable


def drill(executable,*,confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    exe=Path(executable)
    digest=task.bundle_digest(exe.parent)
    name='EinsteinDiagnostic-'+uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='einstein-task-') as tmp:
        base=Path(tmp).resolve()
        store=base/'store';store.mkdir()
        installed_runtime.initialize(store,confirmed=True)
        p=policy.initialize(store,confirmed=True)
        p=policy.configure(store,p['revision'],mode='offline',interval=3600,confirmed=True)['policy']
        policy.configure_background(store,p['revision'],enabled=True,confirmed=True)
        xml=task.task_xml(name,exe,store,task.current_sid(),digest,confirmed=True)
        path=base/'task.xml';path.write_bytes(xml)
        registration=None
        try:
            registration=task.register(name,path,xml,confirmed=True)
            if registration['status']!='registered':
                print(json.dumps({'registration':registration},sort_keys=True),flush=True)
                raise RuntimeError('native task registration not confirmed: '+json.dumps(registration,sort_keys=True))
            if task.register(name,path,xml,confirmed=True)['status']!='conflict':
                raise RuntimeError('duplicate registration not held')
            if task.bundle_digest(exe.parent)!=digest:
                raise RuntimeError('bundle changed before trigger')
            if task.trigger(name,xml,confirmed=True)['status']!='triggered':
                raise RuntimeError('native task trigger failed')
            deadline=time.monotonic()+90
            while time.monotonic()<deadline:
                try:
                    p=policy.read(store)
                except InstanceUnavailable:
                    time.sleep(.2);continue
                if p['last_attempt'] is not None and p['state']=='idle':
                    break
                time.sleep(.2)
            else:
                raise RuntimeError('scheduled worker did not finish durable claim')
            if p['revision']!=4:
                raise RuntimeError('unexpected worker revision')
            policy.configure_background(store,p['revision'],enabled=False,confirmed=True)
            if policy.background_status(store)['background_authorized']:
                raise RuntimeError('revocation not persisted')
        finally:
            # Fail closed even if native registration or export validation fails.
            # Revocation does not forcibly interrupt a claim already in flight.
            try:
                for _ in range(20):
                    try:
                        state=policy.read(store)
                        revoked=policy.configure_background(store,state['revision'],enabled=False,confirmed=True)
                        if revoked['status'] in ('recorded','unchanged'):
                            break
                    except InstanceUnavailable:
                        pass
                    time.sleep(.1)
                else:
                    raise RuntimeError('diagnostic background revocation unconfirmed')
            finally:
                # Even an identical pre-existing task belongs to someone else.
                conflict=registration is not None and registration['status']=='conflict'
                if not conflict and task.query(name) is not None:
                    result=task.remove(name,xml,confirmed=True)
                    if result['status']!='removed':
                        print(json.dumps({'cleanup':result},sort_keys=True),flush=True)
                        raise RuntimeError('generated task cleanup unconfirmed: '+json.dumps(result,sort_keys=True))
        if task.query(name) is not None:
            raise RuntimeError('generated task still present')
    return {'status':'passed','scope':'generated-native-task-scheduler','actual_registration':True,
            'run_level_source':registration['run_level_source'],
            'actual_worker_claim':True,'consent_revoked':True,'duplicate_registration_held':True,
            'cleanup_confirmed':True,'automatic_trigger':False,'production_registration':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--executable',required=True)
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.executable,confirmed=a.confirm_synthetic_drill),sort_keys=True))
