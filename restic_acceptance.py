"""Opt-in restic acceptance drill, using generated files in a fresh local directory only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile


class DrillError(RuntimeError):
    pass


def _require(condition, label):
    if not condition:
        raise DrillError(label)


def _write_secret(path):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags, 0o600), 'wb') as out:
        out.write((secrets.token_hex(32) + '\n').encode('ascii'))


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _restored_files(target):
    files = {}
    for path in target.rglob('*'):
        _require(not path.is_symlink(), 'unexpected-restored-link')
        if path.is_file():
            files[path.relative_to(target).as_posix()] = _digest(path)
        else:
            _require(path.is_dir(), 'unexpected-restored-entry')
    return files


def drill(binary):
    """Run only against a reviewed executable; never uses an existing repository."""
    executable = Path(binary)
    _require(executable.is_absolute() and executable.is_file(), 'invalid-executable')
    with tempfile.TemporaryDirectory(prefix='einstein-restic-fixture-') as temp:
        root = Path(temp).resolve()
        repo, source = root / 'repo', root / 'source'
        source.mkdir()
        key, wrong = root / 'secret', root / 'wrong-secret'
        _write_secret(key)
        _write_secret(wrong)
        env = {'PATH': os.defpath, 'HOME': str(root), 'LANG': 'C.UTF-8', 'TZ': 'UTC'}

        def run(label, *args, password=key, fail=False):
            cmd = [str(executable), '--repo', str(repo), '--password-file', str(password), '--no-cache', *args]
            try:
                p = subprocess.run(cmd, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
            except (OSError, subprocess.TimeoutExpired):
                raise DrillError(label) from None
            _require((p.returncode != 0) if fail else (p.returncode == 0), label)
            _require(len(p.stdout) <= 1024 * 1024, 'unexpected-output-size')
            print('fixture-step: ' + label, file=sys.stderr)
            return p.stdout

        def snapshot_ids(count):
            raw = run('list-snapshots', 'snapshots', '--json')
            try:
                rows = json.loads(raw)
                ids = [row['id'] for row in rows]
                _require(len(ids) == count and len(set(ids)) == count and all(
                    type(i) is str and re.fullmatch(r'[a-f0-9]{64}', i) for i in ids), 'snapshot-inventory')
                return set(ids)
            except (ValueError, TypeError, KeyError):
                raise DrillError('snapshot-inventory') from None

        def expected():
            return {p.relative_to('/').as_posix(): _digest(p) for p in source.rglob('*') if p.is_file()}

        def restore(snapshot, target, expected_files):
            target.mkdir()
            run('restore-snapshot', 'restore', snapshot, '--target', str(target))
            _require(_restored_files(target) == expected_files, 'restored-byte-mismatch')
            print('fixture-step: restored-byte-inventory-verified', file=sys.stderr)

        (source / 'sample.txt').write_bytes(b'first fixture\n')
        (source / '历史.txt').write_text('合成数据', encoding='utf-8')
        (source / 'removed.bin').write_bytes(bytes(range(256)))
        first = expected()
        run('init', 'init')
        run('backup-first', 'backup', '--host', 'einstein-fixture', str(source))
        old_id = snapshot_ids(1).pop()
        (source / 'sample.txt').write_bytes(b'second fixture\n')
        (source / 'removed.bin').unlink()  # generated fixture only
        (source / 'new.bin').write_bytes(b'\x00\xff' * 64)
        second = expected()
        run('backup-second', 'backup', '--host', 'einstein-fixture', str(source))
        both = snapshot_ids(2)
        _require(old_id in both, 'historical-snapshot-missing')
        new_id = (both - {old_id}).pop()
        run('check-all-packs', 'check', '--read-data')
        run('wrong-password-must-fail', 'snapshots', '--json', password=wrong, fail=True)
        restore(old_id, root / 'restore-old', first)
        restore(new_id, root / 'restore-new', second)
        _require(expected() == second, 'source-changed')
        packs = sorted(p for p in (repo / 'data').rglob('*') if p.is_file())
        _require(bool(packs), 'no-data-pack')
        # Corrupt one pack in the disposable repository, not in any user backup.
        _require(not packs[0].is_symlink(), 'unexpected-pack-link')
        # restic may mark pack files read-only; change only our disposable copy.
        packs[0].chmod(0o600)
        with packs[0].open('r+b') as f:
            byte = f.read(1)
            _require(bool(byte), 'empty-pack')
            f.seek(0)
            f.write(bytes([byte[0] ^ 1]))
        run('corruption-must-fail', 'check', '--read-data', fail=True)
        return {'status': 'passed', 'snapshots': 2, 'restores_verified': 2,
                'wrong_password_rejected': True, 'corruption_detected': True,
                'source_preserved': True, 'scope': 'synthetic-local-linux-only'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True)
    parser.add_argument('--confirm-synthetic-drill', required=True, action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(drill(args.binary), sort_keys=True))
        return 0
    except (DrillError, OSError, ValueError) as exc:
        # Do not echo paths, raw subprocess output or secrets.
        reason = str(exc) if isinstance(exc, DrillError) else type(exc).__name__
        result = {'status': 'failed', 'reason': reason}
        if isinstance(exc, OSError):
            result['errno'] = exc.errno
        print(json.dumps(result))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
