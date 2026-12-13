"""Optional explicit Ollama loopback discovery; no inference or auto-start."""
import http.client
import json
import re

_MAX = 65536
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError('duplicate field')
        result[key] = value
    return result


def discover(*, enabled=False, port=11434):
    if type(enabled) is not bool or type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid discovery settings')
    result = {'status':'disabled','models':[], 'inference_allowed':False}
    if not enabled: return result
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        conn.request('GET','/api/tags',headers={'Accept':'application/json','Connection':'close'})
        response=conn.getresponse()
        if response.status != 200:
            return {**result,'status':'unavailable'}
        data=response.read(_MAX+1)
        if len(data)>_MAX: raise ValueError('oversize')
        obj=json.loads(data.decode('utf-8'),object_pairs_hook=_unique)
        if type(obj) is not dict or type(obj.get('models')) is not list or len(obj['models'])>256:
            raise ValueError('invalid response')
        names=set()
        for item in obj['models']:
            if type(item) is not dict or type(item.get('name')) is not str or not _NAME.fullmatch(item['name']):
                raise ValueError('invalid model')
            names.add(item['name'])
        return {**result,'status':'reported','models':sorted(names)}
    except (OSError,http.client.HTTPException):
        return {**result,'status':'unavailable'}
    except (ValueError,RecursionError):
        return {**result,'status':'invalid-response'}
    finally:
        conn.close()
