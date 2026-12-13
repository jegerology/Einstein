"""Optional Linux reference adapter for explicitly enrolled, private local paths.

Caller owns stable exclusive directories, executable, password and receipt.
No mount detection, initialization, pruning, automatic dispatch or remote transport.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

_SHA = re.compile(r'[0-9a-f]{64}')
_LIMIT = 64 * 1024 * 1024


class BackupError(RuntimeError):
    pass


class BackupOutcomeUnknown(BackupError):
    """Dispatch may have created a snapshot; reconcile before retrying."""


def _require(condition, label):
    if not condition:
        raise BackupError(label)


def _sha(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def _path(value, directory=False):
    p = Path(value)
    _require(p.is_absolute() and p == p.resolve(), 'noncanonical-path')
    _require(p.is_dir() if directory else p.is_file(), 'missing-path')
    return p


def _hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _disjoint(a, b):
    return a != b and a not in b.parents and b not in a.parents


def inventory(root, *, prefix=''):
    result, size, entries = {}, 0, 0
    def walk_error(error):
        raise BackupError('inventory-unreadable') from error
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        for name in dirs + files:
            p = Path(directory) / name
            mode = p.lstat().st_mode
            entries += 1
            _require(entries <= 4096, 'inventory-limit')
            if name in dirs:
                _require(stat.S_ISDIR(mode), 'unsupported-directory')
                continue
            _require(stat.S_ISREG(mode), 'unsupported-file')
            length = p.stat().st_size
            size += length
            _require(size <= _LIMIT, 'inventory-limit')
            result[prefix + p.relative_to(root).as_posix()] = _hash(p)
    _require(bool(result), 'empty-inventory')
    return result


@dataclass(frozen=True)
class Enrollment:
    binary: Path
    binary_sha256: str
    repository: Path
    config_sha256: str
    password_file: Path

    def checked(self):
        _require(sys.platform.startswith('linux'), 'linux-reference-only')
        binary = _path(self.binary)
        repo = _path(self.repository, True)
        password = _path(self.password_file)
        config = _path(repo / 'config')
        _require(_sha(self.binary_sha256) and _hash(binary) == self.binary_sha256, 'engine-identity')
        _require(_sha(self.config_sha256) and _hash(config) == self.config_sha256, 'repository-identity')
        _require(password.stat().st_uid == os.getuid() and password.stat().st_mode & 0o077 == 0, 'password-permissions')
        _require(_disjoint(repo, password) and _disjoint(repo, binary), 'overlapping-enrollment')
        return binary, repo, password


def _run(enrollment, *args):
    binary, repo, password = enrollment.checked()
    with tempfile.TemporaryDirectory(prefix='einstein-restic-env-') as home:
        try:
            p = subprocess.run([str(binary), '--repo', str(repo), '--password-file', str(password), '--no-cache', *args],
                               cwd=home, env={'PATH': os.defpath, 'HOME': home, 'LANG': 'C.UTF-8', 'TZ': 'UTC'},
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise BackupError('engine-unavailable-or-timeout') from None
    _require(p.returncode == 0 and len(p.stdout) <= 1024 * 1024, 'engine-failed')
    return p.stdout


def _snapshots(enrollment):
    try:
        rows = json.loads(_run(enrollment, 'snapshots', '--json'))
        _require(type(rows) is list, 'invalid-snapshots')
        ids = [row['id'] for row in rows]
        _require(len(ids) <= 4096 and all(_sha(i) for i in ids) and len(set(ids)) == len(ids), 'invalid-snapshots')
        return set(ids)
    except (ValueError, TypeError, KeyError):
        raise BackupError('invalid-snapshots') from None


def backup(enrollment, source, *, confirmed=False):
    _require(confirmed is True, 'explicit-confirmation-required')
    binary, repo, password = enrollment.checked()
    source = _path(source, True)
    _require(all(_disjoint(source, p) for p in (repo, password, binary)), 'overlapping-source')
    prefix = source.relative_to('/').as_posix() + '/'
    expected = inventory(source, prefix=prefix)
    before = _snapshots(enrollment)
    try:
        _run(enrollment, 'backup', '--host', 'einstein-local', str(source))
        after = _snapshots(enrollment)
        _require(before <= after and len(after - before) == 1, 'snapshot-outcome-unknown')
        _require(inventory(source, prefix=prefix) == expected, 'source-changed')
    except (BackupError, OSError, ValueError) as exc:
        # Even an engine error or timeout is not proof that no snapshot exists.
        raise BackupOutcomeUnknown('reconcile-before-retry') from exc
    return {'snapshot': (after-before).pop(), 'config_sha256': enrollment.config_sha256,
            'files': expected, 'status': 'backup-recorded-not-restored'}


def restore(enrollment, receipt, destination, *, confirmed=False):
    _require(confirmed is True, 'explicit-confirmation-required')
    binary, repo, password = enrollment.checked()
    _require(type(receipt) is dict and set(receipt) == {'snapshot','config_sha256','files','status'}
             and _sha(receipt['snapshot']) and receipt['config_sha256'] == enrollment.config_sha256
             and receipt['status'] == 'backup-recorded-not-restored' and type(receipt['files']) is dict
             and 1 <= len(receipt['files']) <= 4096
             and all(type(k) is str and _sha(v) for k,v in receipt['files'].items()), 'invalid-receipt')
    target = _path(destination, True)
    _require(all(_disjoint(target, p) for p in (repo, password, binary)), 'overlapping-destination')
    _require(not any(target.iterdir()), 'destination-not-empty')
    _require(receipt['snapshot'] in _snapshots(enrollment), 'snapshot-missing')
    # Never publish into live application data. Failed stages are cleaned, no fallback.
    with tempfile.TemporaryDirectory(prefix='.einstein-restore-', dir=target) as tmp:
        stage = Path(tmp)
        _run(enrollment, 'restore', receipt['snapshot'], '--target', str(stage))
        _require(inventory(stage) == receipt['files'], 'restore-inventory-mismatch')
        # The parent is caller-controlled and exclusive; no overwrite of any entry.
        published = target / 'verified'
        _require(not os.path.lexists(published), 'destination-exists')
        stage.rename(published)
    return {'status': 'restored-verified', 'files': len(receipt['files']), 'activation_allowed': False}
