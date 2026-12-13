"""Private content-addressed file store and fixed synthetic component runtime.

Not a package installer or sandbox. Caller supplies per-component reviewed policy,
trusted exclusive directories/ancestors and a private activation database.
"""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from types import MappingProxyType
from activation_state import switch

_ID = re.compile(r'[a-z][a-z0-9_-]{0,63}')
_SHA = re.compile(r'[a-f0-9]{64}')
_MAX = 1024 * 1024
# Only these exact generated programs may execute, regardless of caller policy.
_FIXTURES = MappingProxyType({
    hashlib.sha256(b"print('fixture-v1')\n").hexdigest(): b'fixture-v1',
    hashlib.sha256(b"print('fixture-v2')\n").hexdigest(): b'fixture-v2',
    hashlib.sha256(b'raise SystemExit(7)\n').hexdigest(): b'never',
})


class StoreError(ValueError):
    pass


def _require(condition, label):
    if not condition:
        raise StoreError(label)


def _matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _canonical(path, directory=False):
    p = Path(path)
    _require(p.is_absolute() and p == p.resolve(), 'noncanonical-path')
    _require(not p.is_symlink() and not getattr(p, 'is_junction', lambda: False)(), 'link-path')
    mode = p.lstat().st_mode
    _require(stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode), 'wrong-path-type')
    return p


def _read(path):
    p = _canonical(path)
    with p.open('rb') as stream:
        data = stream.read(_MAX + 1)
    _require(0 < len(data) <= _MAX, 'artifact-size')
    return data


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _policy(component, digest, trusted, revoked):
    _require(_matches(_ID, component) and _matches(_SHA, digest), 'invalid-identity')
    for group in (trusted, revoked):
        _require(type(group) is frozenset and all(_matches(_SHA, item) for item in group), 'invalid-policy')
    return digest in trusted and digest not in revoked


def _artifact(root, component, digest, *, create=False):
    parent = _canonical(root, True) / component
    if create:
        parent.mkdir(mode=0o700, exist_ok=True)
    parent = _canonical(parent, True)
    return parent / (digest + '.artifact')


def stage(root, component, source, digest, *, trusted, revoked, confirmed=False):
    _require(confirmed is True, 'confirmation-required')
    _require(_policy(component, digest, trusted, revoked), 'hold')
    data = _read(source)
    _require(_digest(data) == digest, 'artifact-mismatch')
    dest = _artifact(root, component, digest, create=True)
    if os.path.lexists(dest):
        _require(_digest(_read(dest)) == digest, 'stored-artifact-mismatch')
        return 'already-staged'
    with tempfile.TemporaryDirectory(prefix='.stage-', dir=dest.parent) as temp:
        staged = Path(temp) / 'artifact'
        with staged.open('xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == 'posix':
            staged.chmod(0o400)
        # Refuses any existing destination, no overwrite fallback.
        os.link(staged, dest)
    return 'staged'


def _probe(root, component, digest):
    _require(digest in _FIXTURES, 'fixture-only')
    artifact = _artifact(root, component, digest)
    data = _read(artifact)
    _require(_digest(data) == digest, 'stored-artifact-mismatch')
    # Copy exact reviewed fixture bytes into a private temp directory; no imports
    # from stored component paths, no dependency loading, no arbitrary argv.
    with tempfile.TemporaryDirectory(prefix='einstein-fixture-run-') as temp:
        script = Path(temp) / 'fixture.py'
        script.write_bytes(data)
        env = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR') if k in os.environ}
        try:
            result = subprocess.run([sys.executable, '-I', '-S', str(script)], cwd=temp, env=env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=3, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
    if result.returncode != 0 or result.stdout.strip() != _FIXTURES[digest]:
        return None
    return _FIXTURES[digest].decode('ascii')


def activate_fixture(db, root, component, digest, generation, *, trusted, revoked, confirmed=False):
    _require(confirmed is True, 'confirmation-required')
    if not _policy(component, digest, trusted, revoked):
        return 'hold'
    _require(type(generation) is int and -1 <= generation < 2**63-1 and not db.in_transaction, 'invalid-generation-or-transaction')
    if _probe(root, component, digest) is None:
        return 'health-failed'
    return switch(db, component, generation, digest, trusted=trusted, revoked=revoked, verified=frozenset((digest,)))


def run_active_fixture(db, root, component, *, trusted, revoked, confirmed=False):
    _require(confirmed is True and _matches(_ID, component), 'invalid-invocation')
    row = db.execute('SELECT digest FROM activation_state WHERE id=?', (component,)).fetchone()
    if row is None:
        return None
    digest = row[0]
    if not _policy(component, digest, trusted, revoked):
        return None
    return _probe(root, component, digest)
