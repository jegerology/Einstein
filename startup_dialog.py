"""Explicit startup preferences editor; never registers an OS startup item."""
import queue
import threading


def build_dialog(parent,directory,language='zh-CN',on_saved=None):
    import tkinter as tk
    from tkinter import ttk
    from desktop_language import tr
    from startup_control import inspect_startup,change_startup
    def t(s):
        return tr(s,language)
    win=tk.Toplevel(parent)
    win.title(t('启动管理'))
    win.transient(parent)
    frame=ttk.Frame(win,padding=16)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('仅保存偏好；尚未注册系统启动项，也不会启动后台服务。'),
              wraplength=420).pack(anchor='w',pady=(0,8))
    autostart=tk.BooleanVar(win,value=False)
    background=tk.BooleanVar(win,value=False)
    a=ttk.Checkbutton(frame,text=t('登录时启动桌面（偏好）'),variable=autostart,state='disabled')
    b=ttk.Checkbutton(frame,text=t('后台运行（偏好）'),variable=background,state='disabled')
    a.pack(anchor='w',pady=4)
    b.pack(anchor='w',pady=4)
    message=tk.StringVar(win,value=t('正在读取…'))
    ttk.Label(frame,textvariable=message,wraplength=420).pack(anchor='w',pady=8)
    pending=queue.Queue(maxsize=1)
    busy=False
    revision=None
    def controls():
        state='normal' if revision is not None and not busy else 'disabled'
        a.configure(state=state)
        b.configure(state=state)
        save.configure(state=state)
        reload.configure(state='disabled' if busy else 'normal')
    def worker(op,fn):
        try:
            result=fn()
        except Exception:
            result={'status':'unconfirmed'}
        pending.put_nowait((op,result))
    def poll():
        nonlocal busy,revision
        try:
            op,result=pending.get_nowait()
        except queue.Empty:
            win.after(100,poll)
            return
        busy=False
        revision=None
        if op=='read' and result['status']=='planned':
            revision=result['revision']
            autostart.set(result['autostart_preference'])
            background.set(result['background_preference'])
            message.set(t('已读取；修改后点击保存。'))
        elif op=='save' and result['status'] in ('recorded','unchanged'):
            message.set(t('偏好已保存；没有注册启动项。'))
            if on_saved is not None:
                on_saved()
        elif result['status']=='stale':
            message.set(t('其他操作已修改设置，请重新读取。'))
        else:
            message.set(t('操作未确认，请重新读取；不会自动重试。'))
        controls()
    def begin(op,fn):
        nonlocal busy
        if busy:
            return
        busy=True
        message.set(t('正在读取…' if op=='read' else '正在保存…'))
        controls()
        threading.Thread(target=worker,args=(op,fn),daemon=True).start()
        win.after(100,poll)
    def read():
        begin('read',lambda:inspect_startup(directory))
    def write():
        if busy or revision is None:
            return
        args=(revision,bool(autostart.get()),bool(background.get()))
        begin('save',lambda:change_startup(directory,args[0],autostart=args[1],background=args[2],confirmed=True))
    bar=ttk.Frame(frame)
    bar.pack(fill='x')
    reload=ttk.Button(bar,text=t('重新读取'),command=read)
    reload.pack(side='left')
    save=ttk.Button(bar,text=t('保存'),command=write,state='disabled')
    save.pack(side='right')
    def close():
        if not busy:
            win.destroy()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',close)
    win.after(0,read)
    return win,autostart,background,save,reload,message
