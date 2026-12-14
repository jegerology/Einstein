"""Explicit local SQLite snapshot export, never a full workspace/NAS backup."""
from contextlib import closing
from pathlib import Path
import os
import sqlite3
import workspace_admin
from sqlite_recovery import create_snapshot


def export_snapshot(directory,destination,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','encrypted':False}
    root=workspace_admin._root(directory)
    dest=Path(destination)
    if not dest.is_absolute() or dest.suffix.lower()!='.sqlite':
        raise ValueError('absolute .sqlite destination required')
    parent=dest.parent
    if parent!=parent.resolve() or not parent.is_dir() or parent.is_symlink():
        raise ValueError('trusted existing destination required')
    if parent==root or parent.is_relative_to(root) or root.is_relative_to(parent):
        raise ValueError('separate destination directory required')
    if os.path.lexists(dest) or any(os.path.lexists(str(dest)+s) for s in ('-wal','-shm','-journal')):
        raise ValueError('destination already exists')
    # Caller selects an existing private local folder, with no hostile concurrent
    # changes; this check does not establish filesystem/volume identity or ACLs.
    with closing(workspace_admin._connect(root)) as db:
        digest=create_snapshot(db,dest)
    return {'status':'exported','sha256':digest,'encrypted':False,'scope':'sqlite-state-only',
            'activation_allowed':False}


def build_dialog(parent,directory,language='zh-CN'):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    import queue
    import threading
    from desktop_language import tr
    def t(s):
        return tr(s,language)
    win=tk.Toplevel(parent)
    win.title(t('导出本地快照'))
    win.transient(parent)
    frame=ttk.Frame(win,padding=16)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('仅导出 Einstein SQLite 状态；不含外部文件、组件或模型。'),wraplength=460).pack(anchor='w')
    ttk.Label(frame,text=t('未加密。请选择独立、私有、本地目录。不会覆盖已有文件。'),wraplength=460).pack(anchor='w',pady=8)
    message=tk.StringVar(win,value=t('尚未导出'))
    ttk.Label(frame,textvariable=message,wraplength=460).pack(anchor='w',pady=6)
    digest=tk.StringVar(win,value='')
    ttk.Entry(frame,textvariable=digest,state='readonly',width=66).pack(fill='x',pady=4)
    pending=queue.Queue(maxsize=1)
    busy=False
    def worker(dest):
        try:
            result=export_snapshot(directory,dest,confirmed=True)
        except Exception:
            result={'status':'unconfirmed'}
        pending.put_nowait(result)
    def poll():
        nonlocal busy
        try:
            result=pending.get_nowait()
        except queue.Empty:
            win.after(100,poll)
            return
        busy=False
        start.configure(state='normal')
        if result['status']=='exported':
            message.set(t('已导出，请单独保存 SHA-256；尚未恢复或激活。'))
            digest.set(result['sha256'])
        else:
            message.set(t('导出未确认，请检查目标文件；不会自动重试。'))
    def select():
        nonlocal busy
        if busy:
            return
        dest=filedialog.asksaveasfilename(parent=win,defaultextension='.sqlite',
               filetypes=[('SQLite','*.sqlite')],initialfile='einstein-snapshot.sqlite')
        if not dest:
            return
        if not messagebox.askyesno(t('导出本地快照'),t('确认导出未加密快照到所选私有目录？'),parent=win):
            return
        busy=True
        start.configure(state='disabled')
        digest.set('')
        message.set(t('正在导出…'))
        threading.Thread(target=worker,args=(dest,),daemon=True).start()
        win.after(100,poll)
    start=ttk.Button(frame,text=t('选择位置并导出'),command=select)
    start.pack(anchor='e',pady=8)
    def close():
        if not busy:
            win.destroy()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',close)
    return win,start,message,digest
