"""Explicit graphical copy of a different, closed Einstein workspace."""
from pathlib import Path
import queue
import threading
from current_workspace_copy import copy_current


def _worker(out,source,destination):
    try:
        result=copy_current(source,destination,confirmed=True)
    except Exception:
        result={'status':'unconfirmed'}
    out.put_nowait(result)


def build_dialog(parent,workspace,language='zh-CN'):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    def t(zh,en):
        return en if language=='en' else zh
    win=tk.Toplevel(parent)
    win.title(t('复制已关闭的工作区','Copy a closed workspace'))
    win.transient(parent)
    frame=ttk.Frame(win,padding=16);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('仅复制其他已关闭工作区的 SQLite 状态（含待办和对话历史），不复制外部文件、模型或索引。副本未加密，不自动打开。',
                          'Copy SQLite state of another closed workspace, including tasks and conversations. External files, models and indexes are excluded. Copy is unencrypted and not opened automatically.'),wraplength=620).pack(anchor='w')
    owner=Path(workspace).resolve()
    paths=[None,None]
    values=[tk.StringVar(win,value=''),tk.StringVar(win,value='')]
    message=tk.StringVar(win,value=t('选择源目录与独立空目标目录','Choose source and separate empty destination'))
    digest=tk.StringVar(win,value='')
    busy=False
    pending=queue.Queue(maxsize=1)
    buttons=[]
    def controls():
        for button in buttons:
            button.configure(state='disabled' if busy else 'normal')
        run.configure(state='normal' if not busy and all(paths) else 'disabled')
    def choose(i):
        if busy:return
        path=filedialog.askdirectory(parent=win,mustexist=True)
        if not path:return
        p=Path(path)
        try:
            if p.resolve()!=p or p.is_relative_to(owner) or owner.is_relative_to(p):
                raise ValueError
        except (ValueError,OSError,RuntimeError):
            message.set(t('不能选择当前打开的工作区或重叠目录','Cannot select the open workspace or overlapping folder'));return
        paths[i]=p;values[i].set(str(p));digest.set('');controls()
    def poll():
        nonlocal busy
        try:r=pending.get_nowait()
        except queue.Empty:win.after(80,poll);return
        busy=False
        if r['status']=='copied-not-activated':
            digest.set(r['copied_sha256'])
            message.set(t('复制完成，未激活；请保留校验摘要','Copied, not activated; retain the checksum')+' | '+str(r['counts']))
        else:
            message.set(t('复制未确认，请检查源已关闭、目标为空；不会自动重试','Copy unconfirmed; check closed source and empty target. No automatic retry.'))
        controls()
    def begin():
        nonlocal busy
        if busy or not all(paths):return
        if not messagebox.askyesno(win.title(),t('确认源工作区及其他写入程序均已关闭，并复制到独立空目录？','Confirm source and other writers are closed, and copy into a separate empty folder?'),parent=win):return
        busy=True;digest.set('');controls()
        threading.Thread(target=_worker,args=(pending,*paths),daemon=True).start()
        win.after(80,poll)
    for i,label in enumerate((t('源工作区','Source workspace'),t('空目标目录','Empty destination'))):
        bar=ttk.Frame(frame);bar.pack(fill='x',pady=5)
        ttk.Entry(bar,textvariable=values[i],state='readonly',width=55).pack(side='left',fill='x',expand=True)
        b=ttk.Button(bar,text=label,command=lambda i=i:choose(i));b.pack(side='right');buttons.append(b)
    ttk.Label(frame,textvariable=message,wraplength=620).pack(anchor='w',pady=6)
    ttk.Entry(frame,textvariable=digest,state='readonly',width=66).pack(fill='x')
    run=ttk.Button(frame,text=t('确认复制','Confirm copy'),command=begin);run.pack(anchor='e',pady=5)
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    return win,dict(source=buttons[0],destination=buttons[1],run=run,message=message,digest=digest)
