"""Optional local-only text inference reference, not an authenticated broker.

Caller must authenticate the application, workspace, grant and loopback provider.
No document access, tools, cloud fallback, auto-start, or implicit retries.
A tags digest check is not atomic model revision pinning.
"""
import http.client
import json
import re
import subprocess
import sys
from pathlib import Path

_ID = re.compile(r'[a-z][a-z0-9_-]{0,63}')
_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}')
_SHA = re.compile(r'[a-f0-9]{64}')
_MAX = 65536


def _matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _constant(value):
    raise ValueError('nonfinite JSON')


def _decode(raw):
    if len(raw) > _MAX:
        raise ValueError('oversize')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,parse_constant=_constant)


def _digest(value):
    if type(value) is str and value.startswith('sha256:'):
        value = value[7:]
    return value if _matches(_SHA, value) else None


def _request_valid(request):
    return (type(request) is dict and set(request) == {'app','workspace','model','digest','prompt'}
            and _matches(_ID, request['app']) and _matches(_ID, request['workspace'])
            and _matches(_MODEL, request['model']) and _matches(_SHA, request['digest'])
            and type(request['prompt']) is str and 0 < len(request['prompt'].encode('utf-8')) <= 8192)


def _result(status, text=None):
    return {'status':status,'text':text,'automatic_retry':False,'cloud_fallback':False}


def _exchange(port, method, path, body=None):
    conn = http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    try:
        headers = {'Accept':'application/json','Connection':'close'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        conn.request(method,path,body=body,headers=headers)
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError('non-success response')
        return _decode(reply.read(_MAX+1))
    finally:
        conn.close()


def _worker(port, request):
    try:
        if not _request_valid(request):
            return _result('rejected')
        tags = _exchange(port,'GET','/api/tags')
        rows = tags.get('models') if type(tags) is dict else None
        if type(rows) is not list or len(rows)>256 or any(type(row) is not dict for row in rows):
            return _result('provider-unavailable')
        matches = [row for row in rows if row.get('name') == request['model']]
        if len(matches)!=1 or _digest(matches[0].get('digest')) != request['digest']:
            return _result('model-mismatch')
    except (ValueError, OSError, http.client.HTTPException, RecursionError):
        return _result('provider-unavailable')
    # Once POST is attempted, failure is uncertain. Never retry automatically.
    try:
        body = json.dumps({'model':request['model'],'prompt':request['prompt'],
                           'stream':False,'options':{'num_predict':256}}).encode('utf-8')
        reply = _exchange(port,'POST','/api/generate',body)
        if (type(reply) is not dict or reply.get('model') != request['model']
                or reply.get('done') is not True or type(reply.get('response')) is not str
                or len(reply['response'].encode('utf-8')) > 16384):
            raise ValueError('invalid reply')
        return _result('completed',reply['response'])
    except (ValueError,OSError,http.client.HTTPException,RecursionError):
        return _result('outcome-unknown')


def infer(request, *, grants=frozenset(), enabled=False, confirmed=False, port=11434, timeout=10):
    """grants: caller-reviewed (app, workspace, model, digest) tuples, in process only."""
    if (type(enabled) is not bool or type(confirmed) is not bool
            or type(port) is not int or not 1 <= port <= 65535
            or type(timeout) not in (int,float) or not 0 < timeout <= 60):
        raise ValueError('invalid settings')
    if not enabled:
        return _result('disabled')
    if not confirmed:
        return _result('confirmation-required')
    try:
        if not _request_valid(request) or type(grants) is not frozenset or len(grants)>256:
            return _result('rejected')
        if any(type(g) is not tuple or len(g)!=4
               or not _matches(_ID,g[0]) or not _matches(_ID,g[1])
               or not _matches(_MODEL,g[2]) or not _matches(_SHA,g[3]) for g in grants):
            return _result('rejected')
    except ValueError:
        return _result('rejected')
    if tuple(request[k] for k in ('app','workspace','model','digest')) not in grants:
        return _result('authorization-required')
    raw = json.dumps(request,ensure_ascii=False).encode('utf-8')
    if getattr(sys,'frozen',False):
        if getattr(sys,'_einstein_inference_worker',False) is not True:
            return _result('worker-unavailable')
        args=[sys.executable,'--internal-local-inference',str(port)]
    else:
        args=[sys.executable,'-I','-S',str(Path(__file__).resolve()),str(port)]
    try:
        p = subprocess.run(args,
                           input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                           timeout=timeout,check=False)
    except OSError:
        return _result('worker-unavailable')
    except subprocess.TimeoutExpired:
        return _result('outcome-unknown')
    if p.returncode != 0:
        return _result('outcome-unknown')
    try:
        reply = _decode(p.stdout)
        if (type(reply) is not dict or set(reply)!=set(_result(''))
                or reply['automatic_retry'] is not False or reply['cloud_fallback'] is not False
                or reply['status'] not in ('rejected','provider-unavailable','model-mismatch','completed','outcome-unknown')
                or (reply['status']=='completed' and (type(reply['text']) is not str or len(reply['text'].encode('utf-8'))>16384))
                or (reply['status']!='completed' and reply['text'] is not None)):
            raise ValueError('bad worker reply')
        return reply
    except (ValueError,RecursionError,TypeError):
        return _result('outcome-unknown')


def worker_main(args):
    if len(args)!=1 or not re.fullmatch(r'[0-9]{1,5}',args[0]) or not 1<=int(args[0])<=65535:
        return 2
    try:
        req = _decode(sys.stdin.buffer.read(_MAX+1))
        reply = _worker(int(args[0]),req)
    except (ValueError,RecursionError):
        reply = _result('rejected')
    print(json.dumps(reply))
    return 0


if __name__ == '__main__':
    raise SystemExit(worker_main(sys.argv[1:]))
