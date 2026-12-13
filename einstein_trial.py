"""Explicit Foundation V3 source trial entry. No network or automatic services."""
import argparse
import json
import sys


def main(argv=None):
    if list(sys.argv[1:] if argv is None else argv)==['--choose-workspace']:
        from workspace_launcher import choose_workspace
        return choose_workspace()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',required=True)
    sub=parser.add_subparsers(dest='operation',required=True)
    init=sub.add_parser('init')
    init.add_argument('--confirm-empty-private-directory',action='store_true',required=True)
    sub.add_parser('status')
    desktop=sub.add_parser('desktop')
    desktop.add_argument('--registry')
    a=parser.parse_args(argv)
    try:
        if a.operation=='init':
            from workspace_admin import initialize
            result=initialize(a.directory)
        elif a.operation=='status':
            from workbench_status import overview
            result=overview(a.directory)
        else:
            from desktop_view import launch
            launch(a.directory,a.registry)
            return 0
    except Exception:
        print(json.dumps({'status':'unavailable-or-rejected','automatic_actions':False}))
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
