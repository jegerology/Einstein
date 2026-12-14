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


def supervised_discover(*, enabled=False, port=11434, timeout=3.0):
    """Supervise the fixed trusted worker; do not call raw discover on UI thread."""
    if (type(enabled) is not bool or type(port) is not int or not 1 <= port <= 65535
            or type(timeout) not in (int, float) or not 0 < timeout <= 10):
        raise ValueError('invalid discovery settings')
    result = {'status':'disabled','models':[], 'inference_allowed':False}
    if not enabled:
        return result
    import subprocess
    import sys
    from pathlib import Path
    try:
        completed = subprocess.run([sys.executable, '-I', '-S', str(Path(__file__).resolve()), str(port)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return {**result, 'status':'timed-out'}
    except OSError:
        return {**result, 'status':'unavailable'}
    if completed.returncode != 0 or len(completed.stdout) > _MAX:
        return {**result, 'status':'unavailable'}
    try:
        reply = json.loads(completed.stdout.decode('utf-8'), object_pairs_hook=_unique)
        if (type(reply) is not dict or set(reply) != set(result)
                or type(reply['status']) is not str or reply['status'] not in ('reported','unavailable','invalid-response')
                or reply['inference_allowed'] is not False or type(reply['models']) is not list
                or len(reply['models']) > 256
                or any(type(name) is not str or not _NAME.fullmatch(name) for name in reply['models'])
                or reply['models'] != sorted(set(reply['models']))
                or (reply['status'] != 'reported' and reply['models'])):
            raise ValueError('invalid worker reply')
        return reply
    except (ValueError, RecursionError):
        return {**result, 'status':'invalid-response'}


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 2 or not re.fullmatch(r'[0-9]{1,5}', sys.argv[1]):
        raise SystemExit(2)
    print(json.dumps(discover(enabled=True, port=int(sys.argv[1])), sort_keys=True))
