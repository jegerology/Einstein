"""Explicit diagnostic runtime management in a separate private scratch store.

Not a production dependency installer. No automatic startup/download, app
environment binding or modification of system Python. Worker code has no Tk
references. Trusted local directory and fixed reviewed diagnostic pins only.
"""
from pathlib import Path
import queue
import threading


def operate(workspace,directory,operation,*,confirmed=False,online=False):
    from installed_runtime import DB,initialize,inspect,ensure
    if confirmed is not True:
        return {'status':'confirmation-required'}
    if type(online) is not bool or operation not in ('inspect','ensure'):
        raise ValueError('invalid diagnostic request')
    root=Path(directory)
    owner=Path(workspace).resolve()
    if (not root.is_absolute() or root!=root.resolve() or not root.is_dir()
            or root.is_symlink() or getattr(root,'is_junction',lambda:False)()
            or root.is_relative_to(owner) or owner.is_relative_to(root)):
        return {'status':'directory-rejected'}
    if not any(root.iterdir()):
        if operation=='inspect':
            return {'status':'store-uninitialized'}
        initialize(root,confirmed=True)
    elif not (root/DB).is_file() or (root/DB).is_symlink():
        return {'status':'directory-rejected'}
    if operation=='inspect':
        return inspect(root)
    return ensure(root,online=online,confirmed=True)


def _worker(output,args,online):
    try:
        result=operate(*args,confirmed=True,online=online)
    except Exception:
        result={'status':'unconfirmed'}
    output.put_nowait(result)


def build_dialog(parent,workspace,language='zh-CN'):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    from desktop_language import tr
    from runtime_bootstrap import VERSION
    def t(s):
        return tr(s,language)
    win=tk.Toplevel(parent)
    win.title(t('运行环境诊断'))
    win.transient(parent)
    frame=ttk.Frame(win,padding=16)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('独立 Python 诊断版：不修改系统 Python，也不接管其他应用。'),wraplength=500).pack(anchor='w')
    ttk.Label(frame,text=t('请选择单独的私有测试目录；不要使用真实项目或现有程序目录。'),wraplength=500).pack(anchor='w',pady=6)
    ttk.Label(frame,text='Python '+VERSION+' / x64').pack(anchor='w')
    path=tk.StringVar(win,value='')
    message=tk.StringVar(win,value=t('请选择目录'))
    details=tk.StringVar(win,value='')
    ttk.Entry(frame,textvariable=path,state='readonly',width=64).pack(fill='x',pady=6)
    ttk.Label(frame,textvariable=message,wraplength=500).pack(anchor='w',pady=4)
    ttk.Label(frame,textvariable=details,wraplength=500).pack(anchor='w')
    pending=queue.Queue(maxsize=1)
    busy=False
    selected=None
    labels={'store-uninitialized':'测试目录尚未初始化','missing':'尚未部署',
            'healthy':'环境健康，可复用','damaged':'环境损坏','held':'策略阻止',
            'activated':'已部署或修复','offline-unavailable':'离线缓存不可用',
            'directory-rejected':'目录不符合要求','cache-held':'缓存需要检查',
            'generation-budget-hold':'环境保留数量已达上限','revoked':'版本已撤销',
            'stage-failed':'部署测试失败，未启用新环境','stale':'状态已变化，请重新检测',
            'unconfirmed':'结果未确认，请重新检测；不会自动重试。'}
    def controls():
        choose.configure(state='disabled' if busy else 'normal')
        state='normal' if selected is not None and not busy else 'disabled'
        for b in (check,offline,online):
            b.configure(state=state)
    def poll():
        nonlocal busy
        try:
            result=pending.get_nowait()
        except queue.Empty:
            win.after(100,poll)
            return
        busy=False
        message.set(t(labels.get(result.get('status'),'未知状态')))
        generation=result.get('generation')
        details.set(('Generation: '+generation) if isinstance(generation,str) else '')
        controls()
    def select():
        nonlocal selected
        if busy:
            return
        value=filedialog.askdirectory(parent=win,title=t('请选择目录'),mustexist=True)
        if value:
            selected=value
            path.set(value)
            details.set('')
            message.set(t('目录已选择，尚未检测'))
            controls()
    def begin(op,network=False):
        nonlocal busy
        if busy or selected is None:
            return
        prompt=('允许从固定官方来源下载约 22–31 MB 的 Python 测试运行时并部署？'
                if network else '确认在所选独立测试目录执行检测或离线维护？')
        if not messagebox.askyesno(t('运行环境诊断'),t(prompt),parent=win):
            return
        busy=True
        controls()
        details.set('')
        message.set(t('正在检测或维护…'))
        threading.Thread(target=_worker,args=(pending,(workspace,selected,op),network),daemon=True).start()
        win.after(100,poll)
    bar=ttk.Frame(frame)
    bar.pack(fill='x',pady=(12,0))
    choose=ttk.Button(bar,text=t('选择目录'),command=select)
    check=ttk.Button(bar,text=t('检测'),command=lambda:begin('inspect'))
    offline=ttk.Button(bar,text=t('离线安装或修复'),command=lambda:begin('ensure'))
    online=ttk.Button(bar,text=t('联网安装或修复'),command=lambda:begin('ensure',True))
    for b in (choose,check,offline,online):
        b.pack(side='left',padx=3)
    controls()
    def close():
        if not busy:
            win.destroy()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',close)
    return win,choose,check,offline,online,message
