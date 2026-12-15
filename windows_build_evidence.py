"""Collect fixed Windows build-tool candidate evidence from official PyPI.

Download and hash wheel bytes, inspect metadata in memory, never install or
execute a downloaded package. Evidence does not authorize redistribution.
"""
import argparse
from email.parser import BytesParser
from email.policy import default
import hashlib
import io
import json
from pathlib import Path
import urllib.request
from urllib.parse import urlsplit
import zipfile

CANDIDATES=(
    ('pyinstaller','6.22.3','pyinstaller-6.22.3-py3-none-win_amd64.whl'),
    ('pyinstaller-hooks-contrib','2026.11','pyinstaller_hooks_contrib-2026.11-py3-none-any.whl'),
    ('altgraph','0.17.4','altgraph-0.17.4-py2.py3-none-any.whl'),
    ('packaging','25.0','packaging-25.0-py3-none-any.whl'),
    ('pefile','2023.2.7','pefile-2023.2.7-py3-none-any.whl'),
    ('pywin32-ctypes','0.2.3','pywin32_ctypes-0.2.3-py3-none-any.whl'),
    ('setuptools','84.2.1','setuptools-84.2.1-py3-none-any.whl'),
)
MAX_WHEEL=32*1024*1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('unexpected redirect')


def fetch(url,host,limit):
    parsed=urlsplit(url)
    if parsed.scheme!='https' or parsed.netloc!=host or parsed.query or parsed.fragment:
        raise ValueError('unexpected origin')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(urllib.request.Request(url,headers={'User-Agent':'Einstein-build-evidence/1'}),timeout=20) as response:
        data=response.read(limit+1)
    if len(data)>limit:
        raise ValueError('download too large')
    return data


def select(metadata,name,version,filename):
    if metadata['info']['name'].lower().replace('_','-')!=name or metadata['info']['version']!=version:
        raise ValueError('unexpected project identity')
    matches=[r for r in metadata['urls'] if r['filename']==filename and r['packagetype']=='bdist_wheel']
    if len(matches)!=1:
        raise ValueError('exact wheel missing')
    item=matches[0]
    if item['yanked'] or type(item['size']) is not int or not 0<item['size']<=MAX_WHEEL:
        raise ValueError('unavailable wheel')
    sha=item['digests']['sha256']
    if len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha):
        raise ValueError('invalid digest')
    return item


def wheel_metadata(data,name,version):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        if len(infos)>10000 or len(set(z.namelist()))!=len(infos) or sum(i.file_size for i in infos)>128*1024*1024:
            raise ValueError('wheel budget exceeded')
        candidates=[i for i in infos if i.filename.count('/')==1 and i.filename.endswith('.dist-info/METADATA')]
        nested=[i for i in infos if i.filename.count('/')>1 and i.filename.endswith('.dist-info/METADATA')]
        if len(candidates)!=1 or candidates[0].file_size>1024*1024:
            raise ValueError('invalid wheel metadata')
        m=BytesParser(policy=default).parsebytes(z.read(candidates[0]))
        if str(m['Name']).lower().replace('_','-')!=name or str(m['Version'])!=version:
            raise ValueError('wheel metadata identity mismatch')
        vendored=[]
        for i in nested:
            if i.file_size>1024*1024 or len(vendored)>=128:
                raise ValueError('nested metadata budget')
            raw=z.read(i)
            nested_m=BytesParser(policy=default).parsebytes(raw)
            vendored.append({'path':i.filename,'sha256':hashlib.sha256(raw).hexdigest(),
                             'name':str(nested_m.get('Name','')),'version':str(nested_m.get('Version',''))})
        license_files=[]
        for i in infos:
            leaf=i.filename.rsplit('/',1)[-1].lower()
            if '.dist-info/' in i.filename and (leaf.startswith(('license','copying','notice')) or '/licenses/' in i.filename) and not i.is_dir():
                if i.file_size>1024*1024 or len(license_files)>=256:
                    raise ValueError('license evidence budget')
                license_files.append({'path':i.filename,'sha256':hashlib.sha256(z.read(i)).hexdigest()})
        return {'requires_dist':[str(x) for x in m.get_all('Requires-Dist',[])],
                'requires_python':str(m.get('Requires-Python','')),
                'license_expression':str(m.get('License-Expression','')),
                'license_field':str(m.get('License',''))[:4096],
                'license_classifiers':[str(x) for x in m.get_all('Classifier',[]) if str(x).startswith('License ::')],
                'license_files':license_files,'nested_metadata':vendored}


def advisory_ids(meta):
    if type(meta.get('vulnerabilities')) is not list:
        raise ValueError('advisory evidence unavailable')
    return sorted(str(v['id']) for v in meta['vulnerabilities'] if not v.get('withdrawn'))


def collect():
    entries=[]
    audited={}
    def audit(name,version,meta=None):
        key=(name.lower().replace('_','-'),version)
        if key not in audited:
            if meta is None:
                import re
                if not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',name) or not re.fullmatch(r'[A-Za-z0-9_.+-]{1,64}',version):
                    raise ValueError('invalid nested identity')
                meta=json.loads(fetch(f'https://pypi.org/pypi/{name}/{version}/json','pypi.org',4*1024*1024))
            if type(meta.get('vulnerabilities')) is not list:
                raise ValueError('missing advisory evidence')
            audited[key]=sorted(str(v['id']) for v in meta['vulnerabilities'] if not v.get('withdrawn'))
    for name,version,filename in CANDIDATES:
        print(f'Collecting {name} {version}',flush=True)
        endpoint=f'https://pypi.org/pypi/{name}/{version}/json'
        meta=json.loads(fetch(endpoint,'pypi.org',4*1024*1024))
        item=select(meta,name,version,filename)
        data=fetch(item['url'],'files.pythonhosted.org',item['size'])
        sha=hashlib.sha256(data).hexdigest()
        if len(data)!=item['size'] or sha!=item['digests']['sha256']:
            raise ValueError('official wheel digest mismatch')
        info=wheel_metadata(data,name,version)
        audit(name,version,meta)
        for item_nested in info['nested_metadata']:
            audit(item_nested['name'],item_nested['version'])
        entries.append({'name':name,'version':version,'filename':filename,'source':item['url'],
                        'metadata_source':endpoint,'size':len(data),'sha256':sha,
                        **info})
    return {'schema':1,'status':'evidence-collected-not-approved','target':'windows-x86_64',
            'package_count':len(entries),'installed':False,'executed':False,'release_allowed':False,
            'dependency_closure_reviewed':False,'packages':entries,
            'advisory_check':[{'name':k[0],'version':k[1],'advisories':v} for k,v in sorted(audited.items())],
            'advisory_hold':any(audited.values())}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',required=True)
    p.add_argument('--confirm-public-metadata-only',required=True,action='store_true')
    a=p.parse_args()
    report=collect()
    with Path(a.output).open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2,sort_keys=True)
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    main()
