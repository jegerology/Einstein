"""Real persistent parser, selected mixed-format index, and damage preservation."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import pdf_parser_store as store
import pdf_parser_drill as package
import text_index


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-pdf-index-') as tmp:
        root=Path(tmp).resolve()
        src=root/'source';src.mkdir()
        dst=root/'index';dst.mkdir()
        parser=root/'parser';parser.mkdir()
        doc=src/'example.pdf'
        # Different content from the setup fixture; equal-length replacement
        # preserves all xref offsets. Never use private PDFs on CI.
        data=package.fixture().replace(b'Einstein generated PDF text',b'Einstein selectedx PDF text')
        doc.write_bytes(data)
        (src/'note.txt').write_text('selectedx plain text',encoding='utf-8')
        first=store.ensure(parser,online=True,confirmed=True)
        if first['status']!='activated':
            raise ValueError('parser unavailable')
        text_index.initialize(dst,confirmed=True)
        with patch('runtime_bootstrap.obtain',side_effect=AssertionError('unexpected download')),patch('pdf_parser_drill.acquire',side_effect=AssertionError('unexpected wheel acquisition')):
            result=text_index.rebuild(dst,src,('example.pdf','note.txt'),0,confirmed=True,pdf_store=parser)
            if result['status']!='indexed' or result['documents']!=2:
                raise ValueError('mixed index unavailable')
            matches=text_index.search(dst,'selectedx')['matches']
            if len(matches)!=2 or matches[0]['relative_path']!='example.pdf' or matches[0]['sha256']!=hashlib.sha256(data).hexdigest():
                raise ValueError('PDF search or source provenance mismatch')
            if doc.read_bytes()!=data:
                raise ValueError('original changed')
            (src/'broken.pdf').write_bytes(b'bad')
            try:
                text_index.rebuild(dst,src,('broken.pdf',),1,confirmed=True,pdf_store=parser)
            except ValueError:
                pass
            else:
                raise ValueError('bad PDF admitted')
            if text_index.inspect(dst)['revision']!=1 or len(text_index.search(dst,'selectedx')['matches'])!=2:
                raise ValueError('bad PDF lost old index')
            script=parser/first['generation']/'python'/'einstein_pdf_worker.py'
            with script.open('ab') as f:f.write(b'\n# generated damage\n')
            try:
                text_index.rebuild(dst,src,('example.pdf',),1,confirmed=True,pdf_store=parser)
            except ValueError:
                pass
            else:
                raise ValueError('damaged parser admitted')
            if text_index.inspect(dst)['revision']!=1:
                raise ValueError('damaged parser lost old index')
        return {'status':'passed','scope':'generated-pdf-index-integration','mixed_index':True,
                'source_preserved':True,'malformed_held':True,'damaged_parser_held':True,
                'offline_reuse':True,'production_install':False}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    print(json.dumps(drill(p.parse_args().confirm_synthetic_drill),sort_keys=True))
