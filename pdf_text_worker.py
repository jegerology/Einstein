"""Bounded text-only PDF parser subprocess, diagnostic not a sandbox."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys

VERSION='7.3.1'
MAX_FILE=4*1024*1024
MAX_PAGES=32
MAX_TEXT=128*1024


def extract(path,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    p=Path(path)
    if (not p.is_absolute() or p!=p.resolve() or p.suffix.lower()!='.pdf'
            or p.is_symlink() or not p.is_file() or p.stat().st_nlink!=1
            or not 0<p.stat().st_size<=MAX_FILE):
        raise ValueError('invalid local PDF path or size')
    with p.open('rb') as stream:
        data=stream.read(MAX_FILE+1)
    if len(data)>MAX_FILE or not data.startswith(b'%PDF-'):
        raise ValueError('invalid PDF input')
    import pypdf
    if pypdf.__version__!=VERSION:
        raise ValueError('parser identity mismatch')
    reader=pypdf.PdfReader(io.BytesIO(data),strict=True)
    if reader.is_encrypted:
        raise ValueError('encrypted PDF unsupported')
    if not 1<=len(reader.pages)<=MAX_PAGES:
        raise ValueError('page budget exceeded')
    pages=[]
    total=0
    for number,page in enumerate(reader.pages,1):
        text=page.extract_text() or ''
        total+=len(text.encode('utf-8'))
        if total>MAX_TEXT:
            raise ValueError('text budget exceeded')
        pages.append({'page':number,'text':text})
    return {'status':'extracted','source_sha256':hashlib.sha256(data).hexdigest(),
            'pages':pages,'parser_version':VERSION,'source_modified':False,
            'ocr':False,'scope':'PDF text layer only','prefix':sys.prefix,'base':sys.base_prefix}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--file',required=True)
    p.add_argument('--confirm-generated-pdf',required=True,action='store_true')
    a=p.parse_args()
    try:
        result=extract(a.file,confirmed=a.confirm_generated_pdf)
    except Exception:
        print(json.dumps({'status':'rejected'}))
        return 1
    print(json.dumps(result,ensure_ascii=True,sort_keys=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
