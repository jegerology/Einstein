"""Actual HKCU registry drill under a unique non-startup test key."""
import argparse
import json
import uuid
from windows_login import WindowsValue,reconcile,VALUE


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated drill required')
    import winreg
    key=r'Software\EinsteinSyntheticTest-'+uuid.uuid4().hex
    value=WindowsValue(key)
    expected='generated command never executed'
    def change(enabled):
        return reconcile(value.read,value.write,value.remove,expected,enabled=enabled,confirmed=True)
    try:
        if value.read() is not None or change(True)['status']!='registered':
            raise RuntimeError('registry write failed')
        if value.read()!=expected or change(True)['status']!='unchanged':
            raise RuntimeError('registry idempotence failed')
        value.write('foreign')
        if change(False)['status']!='conflict' or value.read()!='foreign':
            raise RuntimeError('foreign value protection failed')
        value.write(expected)
        if change(False)['status']!='removed' or value.read() is not None:
            raise RuntimeError('registry remove failed')
    finally:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_SET_VALUE) as k:
                try: winreg.DeleteValue(k,VALUE)
                except FileNotFoundError: pass
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
        except FileNotFoundError:
            pass
    return {'status':'passed','scope':'generated-isolated-hkcu-value',
            'foreign_preserved':True,'idempotent':True,'actual_run_key_modified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_synthetic_drill),sort_keys=True))
