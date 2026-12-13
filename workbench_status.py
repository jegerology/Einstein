"""Unified read-only workbench view; no worker startup or automatic actions."""
import argparse
from contextlib import closing
import json
import sqlite3
import sys
import workspace_admin
from foundation_cli import status


def parse_registry(raw):
    from bounded_json import parse_request
    from component_status import MAX_COMPONENTS
    from component_store import _ID, _SHA, _matches
    data = parse_request(raw)
    if type(data) is not dict or len(data) > MAX_COMPONENTS:
        raise ValueError('invalid registry')
    result = {}
    for name, entry in data.items():
        if not _matches(_ID, name):
            raise ValueError('invalid component id')
        if type(entry) is not dict or set(entry) != {'trusted', 'revoked'}:
            result[name] = None
            continue
        groups = []
        for key in ('trusted', 'revoked'):
            values = entry[key]
            if (type(values) is not list or len(values) > 128
                    or not all(_matches(_SHA, v) for v in values)
                    or len(values) != len(set(values))):
                break
            groups.append(frozenset(values))
        result[name] = tuple(groups) if len(groups) == 2 else None
    return result


def overview(directory, *, limit=20, registry_raw=None):
    result = {'schema': 1, 'foundation': status(),
              'workspace': workspace_admin.overview(directory, limit=limit),
              'components': {'state': 'not-requested', 'components': []}}
    if registry_raw is None:
        return result
    try:
        registry = parse_registry(registry_raw)
    except (ValueError, ImportError):
        result['components']['state'] = 'registry-invalid'
        return result
    try:
        from component_status import inspect_components
        root = workspace_admin._root(directory)
        with closing(workspace_admin._connect(root)) as db:
            result['components'] = inspect_components(db, root / 'components', registry)
    except (ValueError, OSError, sqlite3.Error, ImportError):
        result['components'] = {'state': 'unavailable', 'components': [
            {'id': name, 'status': 'state-unavailable'} for name in sorted(registry)]}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', required=True)
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--components', action='store_true',
                        help='read one reviewed registry JSON from stdin')
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100:
        parser.error('invalid history limit')
    raw = None
    if args.components:
        from bounded_json import MAX_BYTES
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    print(json.dumps(overview(args.directory, limit=args.limit, registry_raw=raw), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
