"""Explicit read-only model name/digest inventory, optional supervised worker.

Provider reports are untrusted declarations; no inference, grants or auto-start.
"""
import http.client
import json
import re
import subprocess
import sys
from pathlib import Path

_NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}')
_SHA=re.compile(r'[a-f0-9]{64}')
_MAX=65536


def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError('duplicate field')
        result[k]=v
    return result


def _reject_constant(value):
    raise ValueError('nonfinite JSON')


def _decode(raw):
    if len(raw)>_MAX:
        raise ValueError('oversize')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=_unique,parse_constant=_reject_constant)


def _result(status,models=None):
    return {'status':status,'models':[] if models is None else models,'inference_allowed':False}


def _parse(obj):
    if type(obj) is not dict or type(obj.get('models')) is not list or len(obj['models'])>128:
        raise ValueError('invalid models')
    rows=[]
    seen=set()
    for item in obj['models']:
        if type(item) is not dict:
            raise ValueError('invalid model')
        name=item.get('name')
        digest=item.get('digest')
        if type(digest) is str and digest.startswith('sha256:'):
            digest=digest[7:]
        if (type(name) is not str or not _NAME.fullmatch(name) or name in seen
                or type(digest) is not str or not _SHA.fullmatch(digest)):
            raise ValueError('invalid identity')
        seen.add(name)
        rows.append({'name':name,'digest':digest})
    return sorted(rows,key=lambda r:r['name'])


def _probe(port):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    try:
        conn.request('GET','/api/tags',headers={'Accept':'application/json','Connection':'close'})
        r=conn.getresponse()
        if r.status!=200:
            return _result('unavailable')
        return _result('reported',_parse(_decode(r.read(_MAX+1))))
    except (OSError,http.client.HTTPException):
        return _result('unavailable')
    except (ValueError,RecursionError):
        return _result('invalid-response')
    finally:
        conn.close()


def inventory(*,confirmed=False,port=11434,timeout=4):
    if type(confirmed) is not bool or type(port) is not int or not 1<=port<=65535 or type(timeout) not in (int,float) or not 0<timeout<=10:
        raise ValueError('invalid inventory settings')
    if not confirmed:
        return _result('not-requested')
    # Only the reviewed frozen launcher advertises its fixed worker route.
    if getattr(sys,'frozen',False):
        if getattr(sys,'_einstein_inventory_worker',False) is not True:
            return _result('worker-unavailable')
        args=[sys.executable,'--internal-model-inventory',str(port)]
    else:
        args=[sys.executable,'-I','-S',str(Path(__file__).resolve()),str(port)]
    try:
        p=subprocess.run(args,
                         stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         timeout=timeout,check=False)
    except subprocess.TimeoutExpired:
        return _result('timed-out')
    except OSError:
        return _result('worker-unavailable')
    if p.returncode!=0:
        return _result('worker-unavailable')
    try:
        reply=_decode(p.stdout)
        if (type(reply) is not dict or set(reply)!=set(_result('')) or reply['inference_allowed'] is not False
                or reply['status'] not in ('reported','unavailable','invalid-response')):
            raise ValueError('invalid worker result')
        rows=_parse(reply)
        if rows!=reply['models'] or (reply['status']!='reported' and rows):
            raise ValueError('invalid worker models')
        return reply
    except (ValueError,RecursionError,TypeError):
        return _result('invalid-response')


if __name__=='__main__':
    if len(sys.argv)!=2 or not re.fullmatch(r'[0-9]{1,5}',sys.argv[1]) or not 1<=int(sys.argv[1])<=65535:
        raise SystemExit(2)
    print(json.dumps(_probe(int(sys.argv[1])),sort_keys=True))
