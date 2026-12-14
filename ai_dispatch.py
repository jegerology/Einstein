"""Explicit single-job dispatch: no scheduler thread, prompt persistence or auto retry.

Caller owns the private queue and has authenticated scope, grant and provider.
The job is atomically matched to its exact request before any inference.
"""
import hashlib
import json
import ai_queue
import local_ai


def request_digest(request):
    if not local_ai._request_valid(request):
        raise ValueError('invalid request')
    raw=json.dumps(request,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode('ascii')
    return hashlib.sha256(raw).hexdigest()


def dispatch_one(db, job, claim, request, *, grants, enabled=False, confirmed=False,
                 port=11434, timeout=10):
    if enabled is not True:
        return {'status':'disabled','text':None}
    if confirmed is not True:
        return {'status':'confirmation-required','text':None}
    digest=request_digest(request)
    scope=tuple(request[k] for k in ('app','workspace','model','digest'))
    if (type(port) is not int or not 1<=port<=65535
            or type(timeout) not in (int,float) or not 0<timeout<=60):
        raise ValueError('invalid provider settings')
    claimed=ai_queue.claim_next(db,claim,grants=grants,confirmed=True,
                                expected=(job,scope,digest))
    if claimed['status']!='claimed-not-dispatched':
        return {'status':claimed['status'],'text':None}
    try:
        reply=local_ai.infer(request,grants=grants,enabled=True,confirmed=True,
                             port=port,timeout=timeout)
        state=reply['status']
        if state=='completed':
            outcome='succeeded'
        elif state in ('rejected','provider-unavailable','model-mismatch','authorization-required',
                       'confirmation-required','disabled','worker-unavailable'):
            outcome='failed'
        else:
            outcome='unknown'
    except Exception:
        state='outcome-unknown'
        outcome='unknown'
        reply={'text':None}
    # If commit fails, do not return a successful reply or release the claim.
    # Exclusive restart recovery must reconcile the still-running/unknown job.
    try:
        recorded=ai_queue.finish(db,job,claim,outcome)
    except Exception:
        recorded='not-recorded'
    if recorded!='recorded':
        return {'status':'outcome-unknown','text':None}
    return {'status':state if outcome!='unknown' else 'outcome-unknown',
            'text':reply['text'] if outcome=='succeeded' else None}
