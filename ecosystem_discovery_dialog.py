"""Native read-only ecosystem declaration viewer."""
from pathlib import Path
import queue
import threading
from ecosystem_discovery import discover


def _worker(out,folder):
    try:
        result=discover(folder,confirmed=True)
    except Exception:
        result={'status':'unavailable','apps':[]}
    out.put_nowait(result)


def build_dialog(parent,language='zh-CN'):
    import tkinter as tk
    from tkinter import ttk,filedialog
    def t(zh,en):
        return en if language=='en' else zh
    win=tk.Toplevel(parent)
    win.title(t('生态应用识别','Ecosystem discovery'))
    win.transient(parent)
    win.geometry('880x420')
    frame=ttk.Frame(win,padding=12);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('只读取所选目录中的 V0.1 候选应用声明。未声明不代表未安装；已发现不代表连接或授权。不会扫描端口、启动应用或传输资料。',
                          'Read only candidate V0.1 declarations in a selected directory. Missing is not proof of absence; discovery is not connection or authorization. No port scan, launch or transfer.'),wraplength=840).pack(anchor='w')
    root=None
    busy=False
    pending=queue.Queue(maxsize=1)
    folder=tk.StringVar(win,value='')
    message=tk.StringVar(win,value=t('请选择声明目录','Choose declaration folder'))
    bar=ttk.Frame(frame);bar.pack(fill='x',pady=5)
    ttk.Entry(bar,textvariable=folder,state='readonly').pack(side='left',fill='x',expand=True)
    table=ttk.Treeview(frame,columns=('app','state','caps'),show='headings',height=5)
    for key,label,width in [('app',t('应用','Application'),160),('state',t('识别状态','Discovery state'),250),('caps',t('候选能力（未授权）','Candidate capabilities (not granted)'),400)]:
        table.heading(key,text=label);table.column(key,width=width)
    table.pack(fill='both',expand=True)
    ttk.Label(frame,textvariable=message,wraplength=840).pack(anchor='w',pady=5)
    states={
        'not-reported':t('未声明；无法判断是否运行','Not reported; running state unknown'),
        'unavailable':t('声明无法读取','Declaration unavailable'),
        'invalid-advertisement':t('声明异常','Invalid declaration'),
        'incompatible':t('协议不兼容','Incompatible protocol'),
        'conflicting-declaration':t('声明冲突','Conflicting declaration'),
        'declared-review-required':t('已声明；身份未验证','Declared; identity unverified')}
    def controls():
        choose.configure(state='disabled' if busy else 'normal')
        run.configure(state='normal' if root is not None and not busy else 'disabled')
    def select():
        nonlocal root
        if busy:return
        value=filedialog.askdirectory(parent=win,mustexist=True)
        if value:
            root=Path(value);folder.set(value);table.delete(*table.get_children());controls()
    def poll():
        nonlocal busy
        try:r=pending.get_nowait()
        except queue.Empty:win.after(80,poll);return
        busy=False
        for item in r['apps']:
            table.insert('','end',iid=item['app_id'],values=(item['app_id'],states.get(item['status'],item['status']),', '.join(item['candidate_capabilities'])))
        message.set(t('识别完成；未建立连接','Discovery complete; no connection established') if r['status']=='review-only'
                    else t('无法读取所选声明目录','Unable to read selected declaration folder'))
        controls()
    def begin():
        nonlocal busy
        if busy or root is None:return
        busy=True;table.delete(*table.get_children());controls()
        threading.Thread(target=_worker,args=(pending,root),daemon=True).start()
        win.after(80,poll)
    choose=ttk.Button(bar,text=t('选择目录','Choose folder'),command=select);choose.pack(side='right',padx=3)
    run=ttk.Button(bar,text=t('识别应用','Discover apps'),command=begin);run.pack(side='right',padx=3)
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    return win,dict(choose=choose,run=run,table=table,message=message)
