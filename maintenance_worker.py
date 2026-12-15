"""One-shot owner-local maintenance worker for an external scheduler.

No OS registration, daemon, remote commands, directory discovery or implicit
setup. A durable stored policy and explicit diagnostic invocation are needed.
"""
import argparse
import json
from pathlib import Path
import time

import installed_runtime
import runtime_policy
from instance_guard import InstanceUnavailable


def run(directory,*,confirmed=False,safe_mode=False,now=None,background=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    if type(safe_mode) is not bool or type(background) is not bool:
        raise ValueError('invalid safe mode')
    if safe_mode:
        return {'status':'disabled'}
    try:
        root=installed_runtime._root(directory)
        if not (root/installed_runtime.DB).is_file():
            return {'status':'store-uninitialized'}
        tick=runtime_policy.background_tick if background else runtime_policy.tick
        return tick(root,now=int(time.time()) if now is None else now,
                                   safe_mode=safe_mode)
    except InstanceUnavailable:
        return {'status':'busy'}
    except Exception:
        # Cannot prove that no durable claim or state change occurred.
        return {'status':'reconcile-required'}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',required=True)
    p.add_argument('--confirm-synthetic-worker',required=True,action='store_true')
    p.add_argument('--safe-mode',action='store_true')
    p.add_argument('--background',action='store_true',help='Require independent persisted offline background consent')
    a=p.parse_args(argv)
    result=run(a.directory,confirmed=a.confirm_synthetic_worker,safe_mode=a.safe_mode,background=a.background)
    print(json.dumps(result,sort_keys=True))
    return 0 if result['status'] in ('disabled','not-due','completed','busy','background-consent-required') else 1


if __name__=='__main__':
    raise SystemExit(main())
