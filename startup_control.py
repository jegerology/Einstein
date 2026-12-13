"""Explicit startup preferences and guarded login entry; no OS registration."""
import argparse
from contextlib import closing
import json
import sqlite3
import settings_store
import workspace_admin
from startup_policy import login_plan


def change_startup(directory,revision,*,autostart=None,background=None,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','os_registration':False}
    if (type(revision) is not int or not 0<=revision<2**63-1
            or (autostart is None and background is None)
            or any(v is not None and type(v) is not bool for v in (autostart,background))):
        raise ValueError('invalid startup preference')
    changes={k:v for k,v in dict(autostart=autostart,background=background).items() if v is not None}
    with closing(workspace_admin._connect(directory,write=True)) as db:
        actual,old=settings_store.read(db)
        if actual!=revision:
            return {'status':'stale','os_registration':False}
        result=settings_store.save(db,revision,old|changes)
    return {'status':result,'os_registration':False}


def inspect_startup(directory,*,safe_mode=False):
    if type(safe_mode) is not bool:
        raise ValueError('invalid safe mode')
    settings=workspace_admin.overview(directory)['settings']
    if settings['status']!='available':
        return {'status':'unavailable','launch_desktop':False,'start_background':False,'os_registration':False}
    values=settings['values']
    plan=login_plan({'autostart':values['autostart'],'background':values['background'],
                     'tray':False,'backup_checks':False,'update_checks':False},safe_mode=safe_mode)
    return {'status':'planned','revision':settings['revision'],
            'autostart_preference':values['autostart'],'background_preference':values['background'],
            'launch_desktop':plan['core'] and not safe_mode,'start_background':False,
            'background_implemented':False,'os_registration':False}


def login_entry(directory,*,confirmed=False,safe_mode=False):
    """Manual invocation for future native scheduler adapter, never installs one."""
    if confirmed is not True:
        return {'status':'confirmation-required','os_registration':False}
    plan=inspect_startup(directory,safe_mode=safe_mode)
    if not plan['launch_desktop']:
        return {'status':'skipped','os_registration':False}
    try:
        from desktop_view import launch
        launch(directory)
    except Exception:
        return {'status':'desktop-unavailable','os_registration':False}
    return {'status':'desktop-closed','os_registration':False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',required=True)
    sub=parser.add_subparsers(dest='operation',required=True)
    preview=sub.add_parser('preview')
    preview.add_argument('--safe-mode',action='store_true')
    edit=sub.add_parser('set')
    edit.add_argument('--revision',type=int,required=True)
    edit.add_argument('--autostart',choices=('on','off'))
    edit.add_argument('--background',choices=('on','off'))
    edit.add_argument('--confirm-preference-only',required=True,action='store_true')
    login=sub.add_parser('login')
    login.add_argument('--confirm-manual-entry',required=True,action='store_true')
    login.add_argument('--safe-mode',action='store_true')
    args=parser.parse_args(argv)
    try:
        if args.operation=='preview':
            result=inspect_startup(args.directory,safe_mode=args.safe_mode)
        elif args.operation=='set':
            convert=lambda x: None if x is None else x=='on'
            result=change_startup(args.directory,args.revision,autostart=convert(args.autostart),
                                  background=convert(args.background),confirmed=args.confirm_preference_only)
        else:
            result=login_entry(args.directory,confirmed=args.confirm_manual_entry,safe_mode=args.safe_mode)
    except (ValueError,OSError,sqlite3.Error):
        result={'status':'rejected','os_registration':False}
    print(json.dumps(result,sort_keys=True))
    return 1 if result['status'] in ('rejected','stale','unavailable','desktop-unavailable') else 0


if __name__=='__main__':
    raise SystemExit(main())
