"""Actual pinned pypdf package and generated PDF extraction in a private Python."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

import runtime_bootstrap as bootstrap
from windows_build_evidence import fetch,select,wheel_metadata
from frozen_build import advisory_ids
import pdf_text_worker as worker

NAME='pypdf'
VERSION=worker.VERSION
FILENAME='pypdf-7.3.1-py3-none-any.whl'
SHA='2068a8b29c28e498eb1c1fe531c53ef8f9be323252cb42fb9b3d1d3190ea91c3'


def acquire(wheels):
    meta=json.loads(fetch(f'https://pypi.org/pypi/{NAME}/{VERSION}/json','pypi.org',4*1024*1024))
    item=select(meta,NAME,VERSION,FILENAME)
    ids=advisory_ids(meta)
    if ids:
        raise ValueError('advisory hold: '+', '.join(ids))
    if item['digests']['sha256']!=SHA or not 0<item['size']<=1024*1024:
        raise ValueError('upstream pin mismatch')
    data=fetch(item['url'],'files.pythonhosted.org',item['size'])
    if len(data)!=item['size'] or hashlib.sha256(data).hexdigest()!=SHA:
        raise ValueError('artifact mismatch')
    info=wheel_metadata(data,NAME,VERSION)
    if info['nested_metadata'] or not info['license_files']:
        raise ValueError('unreviewed nested or license metadata')
    path=wheels/FILENAME
    with path.open('xb') as f:
        f.write(data)
    return path,{'name':NAME,'version':VERSION,'sha256':SHA,'license_expression':info['license_expression'],
                 'license_files':info['license_files'],'requires_dist':info['requires_dist'],'advisory_ids':[]}


def fixture():
    # Generated single-page PDF with a real selectable text layer and xref.
    content=b'BT /F1 12 Tf 72 720 Td (Einstein generated PDF text) Tj ET'
    objects=[
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Length '+str(len(content)).encode()+b' >>\nstream\n'+content+b'\nendstream',
    ]
    data=bytearray(b'%PDF-1.4\n')
    offsets=[]
    for n,obj in enumerate(objects,1):
        offsets.append(len(data))
        data.extend(str(n).encode()+b' 0 obj\n'+obj+b'\nendobj\n')
    xref=len(data)
    data.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for off in offsets:
        data.extend(f'{off:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(data)


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-pdf-') as tmp:
        root=Path(tmp).resolve()
        archive,_=bootstrap.obtain(root)
        runtime=root/'private runtime';runtime.mkdir()
        bootstrap.extract(archive,runtime)
        base=runtime/'python'/('python.exe' if os.name=='nt' else 'bin/python3.12')
        wheels=root/'wheels';wheels.mkdir()
        wheel,evidence=acquire(wheels)
        env=root/'parser env'
        bootstrap._run(base,['-m','venv','--copies',str(env)],root)
        py=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        req=root/'requirements.txt'
        req.write_text(f'{NAME}=={VERSION} --hash=sha256:{SHA}\n',encoding='ascii')
        if hashlib.sha256(wheel.read_bytes()).hexdigest()!=SHA:
            raise ValueError('wheel changed')
        bootstrap._run(py,['-m','pip','--isolated','--disable-pip-version-check','--no-input',
            'install','--no-index','--no-deps','--no-cache-dir','--only-binary=:all:',
            '--require-hashes','--find-links',str(wheels),'-r',str(req)],root)
        # Check required dependencies for this interpreter; optional extras are
        # intentionally not installed. No generic resolver or network pip.
        bootstrap._run(py,['-m','pip','--isolated','check'],root)
        source=root/'generated.pdf';source.write_bytes(fixture())
        before=source.read_bytes()
        script=Path(worker.__file__).resolve()
        observed=json.loads(bootstrap._run(py,[str(script),'--file',str(source),'--confirm-generated-pdf'],root))
        if (observed['status']!='extracted' or observed['parser_version']!=VERSION
                or observed['pages']!=[{'page':1,'text':'Einstein generated PDF text'}]
                or observed['source_sha256']!=hashlib.sha256(before).hexdigest()
                or source.read_bytes()!=before or Path(observed['prefix']).resolve()!=env
                or Path(observed['base']).resolve()!=runtime/'python'):
            raise ValueError('PDF extraction or runtime binding mismatch')
        return {'status':'passed','scope':'generated-pinned-pdf-text-parser','package':evidence,
                'actual_pdf_extracted':True,'private_runtime':True,'source_preserved':True,
                'ocr':False,'production_install':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    print(json.dumps(drill(p.parse_args().confirm_synthetic_drill),sort_keys=True))
