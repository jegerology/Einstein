"""Actual persistent deployment/reuse/tamper hold on generated PDF only."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import pdf_parser_store as store
import pdf_parser_drill as package


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        directory=root/'parser';directory.mkdir()
        p=root/'fixture.pdf';p.write_bytes(package.fixture())
        first=store.ensure(directory,online=True,confirmed=True)
        if first['status']!='activated':
            raise ValueError('parser deployment failed')
        with patch('runtime_bootstrap.obtain',side_effect=AssertionError('unexpected download')),patch('pdf_parser_drill.acquire',side_effect=AssertionError('unexpected package acquisition')):
            reuse=store.ensure(directory,confirmed=True)
            if reuse['status']!='healthy' or reuse['generation']!=first['generation']:
                raise ValueError('offline reuse failed')
            result=store.extract_generated(directory,p,confirmed=True)
            if result['pages']!=[{'page':1,'text':'Einstein generated PDF text'}]:
                raise ValueError('persistent parser result mismatch')
            script=directory/first['generation']/'python'/'einstein_pdf_worker.py'
            with script.open('ab') as f:f.write(b'\n# generated damage\n')
            with patch('pdf_parser_store._call',side_effect=AssertionError('damaged generation executed')):
                if store.extract_generated(directory,p,confirmed=True)['status']!='parser-held':
                    raise ValueError('damage was not held')
                if store.ensure(directory,confirmed=True)['status']!='damaged-held':
                    raise ValueError('damage inspection failed')
        return {'status':'passed','scope':'generated-persistent-pdf-parser','offline_reuse':True,'damage_held':True,'package':first['package'],'production_install':False}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    print(json.dumps(drill(p.parse_args().confirm_synthetic_drill),sort_keys=True))
