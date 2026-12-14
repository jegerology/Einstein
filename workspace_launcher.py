"""Explicit first-run workspace picker for generated-data trials.

Never chooses a default location, imports private files, migrates or registers
startup items. Caller must select a trusted private local directory.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import workspace_admin


def prepare(directory,*,initialize_confirmed=False):
    if type(initialize_confirmed) is not bool:
        raise ValueError('invalid confirmation')
    root=Path(directory)
    if (not root.is_absolute() or root!=root.resolve() or root.is_symlink()
            or getattr(root,'is_junction',lambda:False)() or not root.is_dir()):
        return 'rejected'
    try:
        if any(root.iterdir()):
            with closing(workspace_admin._connect(root)):
                pass
            return 'ready'
        if not initialize_confirmed:
            return 'confirmation-required'
        if workspace_admin.initialize(root)['status']=='initialized':
            return 'ready'
    except (ValueError,OSError,sqlite3.Error):
        pass
    return 'rejected'


def choose_workspace():
    """Return 0 on cancellation, 1 on rejected/failed launch.

    No work occurs until the user chooses a directory. The picker closes
    before the workbench starts its own Tk root.
    """
    import tkinter as tk
    from tkinter import filedialog,messagebox
    root=tk.Tk()
    root.withdraw()
    title='Einstein | 选择工作区 / Choose workspace'
    selected=None
    try:
        directory=filedialog.askdirectory(parent=root,title=title,mustexist=True)
        if not directory:
            return 0
        status=prepare(directory)
        if status=='confirmation-required':
            if not messagebox.askyesno(title,
                '在此空目录创建新的测试工作区？仅使用合成数据。\n'
                'Initialize this empty private directory for generated-data trials only?',
                parent=root):
                return 0
            status=prepare(directory,initialize_confirmed=True)
        if status!='ready':
            messagebox.showerror(title,
                '目录不可用或不属于当前 Einstein 版本；不会覆盖或迁移。\n'
                'Unavailable or incompatible workspace. No overwrite or migration.',
                parent=root)
            return 1
        selected=directory
    finally:
        root.destroy()
    from desktop_view import launch
    try:
        launch(selected)
    except Exception:
        root=tk.Tk()
        root.withdraw()
        try:
            messagebox.showerror(title,
                '工作台无法打开，请检查工作区、程序文件及是否已运行。\n'
                'Workbench unavailable. Check workspace, files or another instance.',
                parent=root)
        finally:
            root.destroy()
        return 1
    return 0
