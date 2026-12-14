"""Optional explicit preferences editor; no service activation or implicit writes."""
import queue
import threading


def read_preferences(directory):
    from workspace_admin import overview
    result=overview(directory)['settings']
    if result['status']!='available':
        return {'status':'unavailable'}
    return {'status':'available','revision':result['revision'],'values':result['values']}


def save_preferences(directory, revision, theme, language, scale, *, confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','automatic_actions':False}
    if (type(revision) is not int or revision<0 or type(scale) is not int
            or theme not in ('system','light','dark')
            or language not in ('system','zh-CN','en') or not 75<=scale<=200):
        return {'status':'rejected','automatic_actions':False}
    from workspace_admin import set_preferences
    try:
        return set_preferences(directory,revision,theme=theme,language=language,scale=scale)
    except Exception:
        # A failure is not proof that persistence did not occur; refresh before retry.
        return {'status':'read-before-retry','automatic_actions':False}


def build_dialog(parent,directory,on_saved=None,ui_language='zh-CN'):
    from desktop_language import tr
    def t(text):
        return tr(text,ui_language)
    import tkinter as tk
    from tkinter import ttk
    win=tk.Toplevel(parent)
    win.title(t('Einstein | 界面偏好'))
    win.transient(parent)
    frame=ttk.Frame(win,padding=16)
    frame.pack(fill='both',expand=True)
    theme=tk.StringVar(win)
    language=tk.StringVar(win)
    scale=tk.StringVar(win)
    message=tk.StringVar(win,value=t('正在读取…'))
    ttk.Label(frame,text=t('界面偏好')).grid(row=0,column=0,columnspan=2,sticky='w')
    ttk.Label(frame,text=t('主题')).grid(row=1,column=0,sticky='w',pady=6)
    theme_box=ttk.Combobox(frame,textvariable=theme,values=('system','light','dark'),state='disabled')
    theme_box.grid(row=1,column=1,sticky='ew')
    ttk.Label(frame,text=t('语言')).grid(row=2,column=0,sticky='w',pady=6)
    lang_box=ttk.Combobox(frame,textvariable=language,values=('system','zh-CN','en'),state='disabled')
    lang_box.grid(row=2,column=1,sticky='ew')
    ttk.Label(frame,text=t('缩放 (%)')).grid(row=3,column=0,sticky='w',pady=6)
    scale_box=ttk.Spinbox(frame,from_=75,to=200,textvariable=scale,state='disabled')
    scale_box.grid(row=3,column=1,sticky='ew')
    ttk.Label(frame,text=t('主题和字号缩放随工作台刷新应用；语言暂仅保存。') if ui_language=='en' else '外观和语言随工作台刷新应用；重新打开设置以切换设置窗口语言。',wraplength=330).grid(row=4,column=0,columnspan=2,sticky='w',pady=6)
    ttk.Label(frame,textvariable=message,wraplength=330).grid(row=5,column=0,columnspan=2,sticky='w',pady=6)
    frame.columnconfigure(1,weight=1)
    pending=queue.Queue(maxsize=1)
    revision=None
    busy=False
    def enable(allowed):
        theme_box.configure(state='readonly' if allowed else 'disabled')
        lang_box.configure(state='readonly' if allowed else 'disabled')
        scale_box.configure(state='normal' if allowed else 'disabled')
        save.configure(state='normal' if allowed else 'disabled')
        reload.configure(state='disabled' if busy else 'normal')
    def worker(operation,fn):
        try:
            pending.put_nowait((operation,fn()))
        except Exception:
            pending.put_nowait((operation,{'status':'unavailable' if operation=='read' else 'read-before-retry'}))
    def poll():
        nonlocal busy,revision
        try:
            operation,result=pending.get_nowait()
        except queue.Empty:
            win.after(60,poll)
            return
        busy=False
        if operation=='read':
            if result['status']=='available':
                revision=result['revision']
                theme.set(result['values']['theme'])
                language.set(result['values']['language'])
                scale.set(str(result['values']['scale']))
                message.set(t('已读取；修改后点击保存。'))
            else:
                revision=None
                message.set(t('设置不可用，不会创建或覆盖数据库。'))
        else:
            if result['status'] in ('recorded','unchanged'):
                message.set(t('保存成功，请重新读取后再编辑。'))
                if on_saved is not None:
                    on_saved()
            elif result['status']=='stale':
                message.set(t('其他操作已修改设置，请重新读取。'))
            else:
                message.set(t('未确认保存结果，请重新读取。'))
            revision=None
        enable(revision is not None)
    def start(operation,fn):
        nonlocal busy
        if busy:
            return
        busy=True
        enable(False)
        threading.Thread(target=worker,args=(operation,fn),daemon=True).start()
        win.after(60,poll)
    def read():
        message.set(t('正在读取…'))
        start('read',lambda:read_preferences(directory))
    def write():
        if busy or revision is None:
            return
        try:
            value=int(scale.get())
            if not 75<=value<=200:
                raise ValueError
        except ValueError:
            message.set(t('请输入 75–200 的整数。'))
            return
        args=(directory,revision,theme.get(),language.get(),value)
        message.set(t('正在保存…'))
        start('save',lambda:save_preferences(*args,confirmed=True))
    reload=ttk.Button(frame,text=t('重新读取'),command=read)
    reload.grid(row=6,column=0,sticky='w',pady=8)
    save=ttk.Button(frame,text=t('保存'),command=write,state='disabled')
    save.grid(row=6,column=1,sticky='e',pady=8)
    def close():
        if not busy:
            win.destroy()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',close)
    win.after(0,read)
    return win,theme,language,scale,save,reload,message
