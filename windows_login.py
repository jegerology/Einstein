"""User-level Windows startup command planning and isolated registry adapter.

No implicit registration. The production Run key is not written by the test
drill. Trusted caller, reviewed local executable/workspace and exclusive access
required; registry compare and write are not an atomic CAS.
"""
import os
from pathlib import Path
import subprocess

VALUE='EinsteinLocalWorkbench'
RUN_KEY=r'Software\Microsoft\Windows\CurrentVersion\Run'


def command_for(executable,workspace):
    exe=Path(executable)
    root=Path(workspace)
    if (not exe.is_absolute() or exe!=exe.resolve() or not exe.is_file()
            or exe.suffix.lower()!='.exe' or exe.is_symlink()):
        raise ValueError('reviewed executable required')
    if not root.is_absolute() or root!=root.resolve() or not root.is_dir():
        raise ValueError('reviewed workspace required')
    for p in (exe,root):
        s=str(p)
        if any(c in s for c in ('"','%','\r','\n','\x00')) or s.startswith('\\\\'):
            raise ValueError('unsupported startup path')
    # A Windows Run value is a direct command line, not a shell script.
    command=subprocess.list2cmdline([str(exe),'--directory',str(root),'login','--confirm-manual-entry'])
    if len(command)>260:
        raise ValueError('startup command exceeds Windows Run budget')
    return command


def classify(current,expected):
    if current is None:
        return 'absent'
    if current==expected:
        return 'matches'
    return 'conflict'


def reconcile(read,write,remove,expected,*,enabled,confirmed=False):
    if type(enabled) is not bool or type(confirmed) is not bool or type(expected) is not str or not expected:
        raise ValueError('invalid registration request')
    if not confirmed:
        return {'status':'confirmation-required','changed':False}
    state=classify(read(),expected)
    if state=='conflict':
        return {'status':'conflict','changed':False}
    if enabled and state=='absent':
        write(expected)
        return {'status':'registered' if read()==expected else 'outcome-unconfirmed','changed':True}
    if not enabled and state=='matches':
        remove()
        return {'status':'removed' if read() is None else 'outcome-unconfirmed','changed':True}
    return {'status':'unchanged','changed':False}


class WindowsValue:
    """Single fixed value under HKCU. No elevation; explicit caller operations."""
    def __init__(self,key=RUN_KEY):
        import winreg
        self.reg=winreg
        self.key=key

    def read(self):
        try:
            with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER,self.key,0,self.reg.KEY_QUERY_VALUE) as k:
                value,kind=self.reg.QueryValueEx(k,VALUE)
        except FileNotFoundError:
            return None
        if kind!=self.reg.REG_SZ or type(value) is not str:
            return object()  # conflict; never overwrite another type
        return value

    def write(self,value):
        with self.reg.CreateKeyEx(self.reg.HKEY_CURRENT_USER,self.key,0,self.reg.KEY_SET_VALUE) as k:
            self.reg.SetValueEx(k,VALUE,0,self.reg.REG_SZ,value)

    def remove(self):
        with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER,self.key,0,self.reg.KEY_SET_VALUE) as k:
            self.reg.DeleteValue(k,VALUE)


def register(executable,workspace,*,enabled,confirmed=False):
    """Not exposed in UI/CLI until frozen login entry is validated."""
    if os.name!='nt':
        return {'status':'unsupported','changed':False}
    expected=command_for(executable,workspace)
    from startup_control import inspect_startup
    if enabled and not inspect_startup(workspace).get('autostart_preference'):
        return {'status':'preference-disabled','changed':False}
    value=WindowsValue()
    return reconcile(value.read,value.write,value.remove,expected,enabled=enabled,confirmed=confirmed)
