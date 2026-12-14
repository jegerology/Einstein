"""Native scoped filename search; read-only, no file launch or content access."""
import queue
import threading
from local_file_search import search


def _worker(out,folder,query):
    try:
        result=search(folder,query,confirmed=True)
    except Exception:
        result={'status':'unavailable','matches':[]}
    out.put_nowait(result)


def build_dialog(parent,language='zh-CN'):
    import tkinter as tk
    from tkinter import ttk,filedialog
    def t(zh,en):
        return en if language=='en' else zh
    win=tk.Toplevel(parent)
    win.title(t('本地文件搜索','Local file search'))
    win.transient(parent)
    win.geometry('820x480')
    frame=ttk.Frame(win,padding=12);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('仅搜索所选私有目录的文件名，不读取文件正文。','Search filenames in a selected private folder; no content reads.'),wraplength=700).pack(anchor='w')
    folder=tk.StringVar(win,value='')
    query=tk.StringVar(win,value='')
    message=tk.StringVar(win,value=t('请选择目录','Choose a folder'))
    selected=None
    busy=False
    pending=queue.Queue(maxsize=1)
    pathbar=ttk.Frame(frame);pathbar.pack(fill='x',pady=5)
    ttk.Entry(pathbar,textvariable=folder,state='readonly').pack(side='left',fill='x',expand=True)
    bar=ttk.Frame(frame);bar.pack(fill='x',pady=5)
    entry=ttk.Entry(bar,textvariable=query);entry.pack(side='left',fill='x',expand=True)
    table=ttk.Treeview(frame,columns=('path','bytes'),show='headings')
    table.heading('path',text=t('相对路径','Relative path'))
    table.heading('bytes',text=t('字节数','Bytes'))
    table.column('path',width=600)
    table.column('bytes',width=110,anchor='e')
    table.pack(fill='both',expand=True)
    ttk.Label(frame,textvariable=message,wraplength=750).pack(anchor='w',pady=5)
    def controls():
        choose.configure(state='disabled' if busy else 'normal')
        entry.configure(state='disabled' if busy else 'normal')
        run.configure(state='normal' if not busy and selected else 'disabled')
    def select():
        nonlocal selected
        if busy:
            return
        value=filedialog.askdirectory(parent=win,mustexist=True)
        if value:
            selected=value
            folder.set(value)
            table.delete(*table.get_children())
            message.set(t('目录已选择；输入关键词后搜索','Folder selected; enter a keyword'))
            controls()
    def poll():
        nonlocal busy
        try:
            result=pending.get_nowait()
        except queue.Empty:
            win.after(80,poll)
            return
        busy=False
        for row in result['matches']:
            table.insert('','end',values=(row['relative_path'],row['size_bytes']))
        if result['status'] in ('complete','partial'):
            label=t('部分结果（含跳过或达到限制）','Partial results (skips or limits)') if result['status']=='partial' else t('搜索完成','Search complete')
            message.set(label+f" | {len(result['matches'])} / {result['entries_examined']}")
        else:
            message.set(t('搜索失败；请检查目录和关键词','Search unavailable; check folder and query'))
        controls()
    def begin():
        nonlocal busy
        if busy or not selected:
            return
        keyword=query.get()
        if not keyword.strip() or len(keyword)>200:
            message.set(t('请输入有效关键词','Enter a valid keyword'))
            return
        busy=True
        table.delete(*table.get_children())
        message.set(t('正在搜索…','Searching…'))
        controls()
        threading.Thread(target=_worker,args=(pending,selected,keyword),daemon=True).start()
        win.after(80,poll)
    choose=ttk.Button(pathbar,text=t('选择目录','Choose folder'),command=select)
    choose.pack(side='right',padx=4)
    run=ttk.Button(bar,text=t('搜索','Search'),command=begin)
    run.pack(side='right',padx=4)
    entry.bind('<Return>',lambda event:begin())
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    return win,dict(choose=choose,run=run,query=query,table=table,message=message)
