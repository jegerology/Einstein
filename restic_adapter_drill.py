"""Real-engine integration test; accepts a reviewed absolute executable only."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from restic_adapter import Enrollment, backup, restore, BackupError, _hash, inventory


def drill(binary):
    with tempfile.TemporaryDirectory(prefix='einstein-adapter-fixture-') as t:
        root = Path(t).resolve()
        key = root / 'secret'; key.write_bytes(os.urandom(32).hex().encode()+b'\n'); key.chmod(0o600)
        repo = root / 'repo'
        subprocess.run([str(binary),'--repo',str(repo),'--password-file',str(key),'--no-cache','init'],
                       env={'PATH':os.defpath,'HOME':str(root),'LANG':'C.UTF-8'}, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=60)
        e = Enrollment(binary,_hash(binary),repo,_hash(repo/'config'),key)
        source = root/'source'; source.mkdir(); (source/'历史.txt').write_bytes(b'old')
        old = backup(e,source,confirmed=True)
        (source/'历史.txt').write_bytes(b'new'); (source/'new.bin').write_bytes(b'\x00\xff')
        new = backup(e,source,confirmed=True)
        assert old['snapshot'] != new['snapshot']
        for name, receipt in [('old',old),('new',new)]:
            target = root/name; target.mkdir()
            result = restore(e,receipt,target,confirmed=True)
            assert result['status'] == 'restored-verified' and not result['activation_allowed']
            assert inventory(target/'verified') == receipt['files']
        bad = root/'bad'; bad.mkdir()
        wrong = dict(new,files={k:'0'*64 for k in new['files']})
        try: restore(e,wrong,bad,confirmed=True)
        except BackupError as exc: assert str(exc)=='restore-inventory-mismatch'
        else: raise AssertionError('wrong receipt accepted')
        assert not list(bad.iterdir())
        assert (source/'历史.txt').read_bytes()==b'new'
        print(json.dumps({'status':'passed','verified_restores':2,'wrong_receipt_rejected':True,'source_preserved':True}))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    parser.add_argument('--confirm-synthetic-drill',required=True,action='store_true')
    drill(parser.parse_args().binary)
