"""Bounded read-only component status for a caller-owned registry and store.

No process execution, installation, mutation, network or health claim.
Caller supplies stable exclusive store paths and reviewed policy snapshots.
"""
import sqlite3
from component_store import _ID, _SHA, _matches, _policy, _artifact, _read, _digest, StoreError

MAX_COMPONENTS = 128


def inspect_components(db, root, registry):
    """Registry maps component IDs to (trusted, revoked) frozenset pairs.

    Only requested IDs are queried. Results contain no filesystem paths or
    exception details. Byte verification does not imply runtime health.
    """
    if type(registry) is not dict or len(registry) > MAX_COMPONENTS:
        raise ValueError('invalid-registry')
    if not all(_matches(_ID, name) for name in registry):
        raise ValueError('invalid-component-id')
    if not registry:
        return {'state': 'available', 'components': []}
    names = sorted(registry)
    try:
        marks = ','.join('?' for _ in names)
        rows = dict((name, (digest, generation)) for name, digest, generation in
                    db.execute('SELECT id,digest,generation FROM activation_state WHERE id IN (' +
                               marks + ')', names))
    except sqlite3.Error:
        return {'state': 'unavailable', 'components': [
            {'id': name, 'status': 'state-unavailable'} for name in names]}
    result = []
    for name in names:
        item = {'id': name}
        try:
            pair = registry[name]
            if type(pair) is not tuple or len(pair) != 2:
                raise StoreError('invalid-policy')
            trusted, revoked = pair
            for group in (trusted, revoked):
                if type(group) is not frozenset or not all(_matches(_SHA, d) for d in group):
                    raise StoreError('invalid-policy')
        except StoreError:
            item['status'] = 'policy-invalid'
            result.append(item)
            continue
        if name not in rows:
            item['status'] = 'inactive'
            result.append(item)
            continue
        digest, generation = rows[name]
        if not _matches(_SHA, digest) or type(generation) is not int or not 0 <= generation < 2**63:
            item['status'] = 'state-invalid'
        else:
            item.update(digest=digest, generation=generation)
            if not _policy(name, digest, trusted, revoked):
                item['status'] = 'policy-hold'
            else:
                try:
                    data = _read(_artifact(root, name, digest))
                    item['status'] = ('bytes-verified-not-health' if _digest(data) == digest
                                      else 'artifact-invalid')
                except FileNotFoundError:
                    item['status'] = 'artifact-missing'
                except (OSError, ValueError, RuntimeError):
                    item['status'] = 'artifact-unavailable'
        result.append(item)
    ok = {'inactive', 'bytes-verified-not-health'}
    return {'state': 'available' if all(i['status'] in ok for i in result) else 'partial',
            'components': result}
