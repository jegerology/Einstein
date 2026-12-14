"""Standalone SQLite recovery for a trusted snapshot and empty private directory."""
import argparse
import json
import os
from pathlib import Path
import sqlite3

from sqlite_recovery import restore_snapshot


def recover(source, directory, digest):
    source, directory = Path(source), Path(directory)
    if source.is_symlink() or not source.is_file():
        raise ValueError('invalid source')
    if any(os.path.lexists(str(source) + suffix) for suffix in ('-wal', '-shm', '-journal')):
        raise ValueError('source must be a closed standalone snapshot')
    if directory.is_symlink() or not directory.is_dir() or any(directory.iterdir()):
        raise ValueError('destination must be an empty private directory')
    # Caller must keep both source and destination under exclusive trusted control.
    restore_snapshot(source, directory / 'recovered.sqlite', digest)
    return {'status': 'restored', 'activation_allowed': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('directory')
    parser.add_argument('sha256')
    parser.add_argument('--confirm-private-directory', action='store_true', required=True)
    args = parser.parse_args(argv)
    try:
        result = recover(args.source, args.directory, args.sha256)
    except (ValueError, OSError, sqlite3.Error):
        print(json.dumps({'status': 'rejected', 'activation_allowed': False}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
