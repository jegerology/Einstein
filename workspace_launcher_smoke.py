"""Native Tk picker smoke; selected directory and confirmation are stubbed."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from workspace_launcher import choose_workspace
from workspace_admin import DB_NAME


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated-data confirmation required')
    with tempfile.TemporaryDirectory(prefix='einstein-picker-') as tmp:
        root=Path(tmp).resolve()
        with patch('desktop_view.launch') as launch:
            with patch('tkinter.filedialog.askdirectory',return_value=''):
                if choose_workspace()!=0:
                    raise RuntimeError('picker cancel failed')
            with patch('tkinter.filedialog.askdirectory',return_value=str(root)),patch('tkinter.messagebox.askyesno',return_value=False):
                if choose_workspace()!=0 or list(root.iterdir()):
                    raise RuntimeError('init cancel failed')
            launch.assert_not_called()
            with patch('tkinter.filedialog.askdirectory',return_value=str(root)),patch('tkinter.messagebox.askyesno',return_value=True):
                if choose_workspace()!=0 or not (root/DB_NAME).is_file():
                    raise RuntimeError('explicit init failed')
            launch.assert_called_once_with(str(root))
            before=(root/DB_NAME).read_bytes()
            launch.reset_mock()
            with patch('tkinter.filedialog.askdirectory',return_value=str(root)),patch('tkinter.messagebox.askyesno') as ask:
                if choose_workspace()!=0:
                    raise RuntimeError('reopen failed')
                ask.assert_not_called()
            launch.assert_called_once_with(str(root))
            if (root/DB_NAME).read_bytes()!=before:
                raise RuntimeError('reopen mutated database')
    return {'status':'passed','scope':'generated-native-picker-stubbed-selection',
            'cancel_preserved':True,'explicit_init':True,'reopen_read_only':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(smoke(a.confirm_synthetic_smoke),sort_keys=True))
