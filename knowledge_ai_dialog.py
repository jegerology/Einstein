"""Explicit local knowledge question UI. No automatic reading or model invocation."""
from pathlib import Path
import queue
import threading

import knowledge_ai
import model_inventory
import text_index


def _worker(out,action,workspace,port,args):
    try:
        if action=='search':
            result=text_index.search(*args)
        elif action=='probe':
            result=model_inventory.inventory(confirmed=True,port=port)
        elif action=='preview':
            result=knowledge_ai.preview(*args,confirmed=True)
        elif action=='send':
            root,paths,keyword,question,review,model,digest=args
            result=knowledge_ai.send_reviewed(workspace,root,paths,keyword,question,
                revision=review['revision'],prompt=review['prompt'],model=model,digest=digest,
                confirmed=True,port=port)
        else:
            raise ValueError('invalid action')
    except Exception:
        result={'status':'outcome-unknown' if action=='send' else 'unconfirmed'}
    out.put_nowait((action,result))


def build_dialog(parent,workspace,language='zh-CN',*,port=11434):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    def t(zh,en):
        return en if language=='en' else zh
    win=tk.Toplevel(parent)
    win.title(t('本地知识库问答','Local knowledge Q&A'))
    win.transient(parent)
    win.geometry('980x740')
    frame=ttk.Frame(win,padding=12);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('只发送明确选中的索引快照片段（最多4份资料）；文本已规范化，不是原文引语。原件是否更新、本机服务是否转发均未验证。',
                          'Only selected index excerpts (up to four files) are sent. Normalized text is not an exact quotation; source freshness and provider forwarding are unverified.'),wraplength=940).pack(anchor='w')
    root=None
    rows={}
    models={}
    busy=False
    held=False
    review=None
    request=None
    pending=queue.Queue(maxsize=1)
    folder=tk.StringVar(win,value='')
    keyword=tk.StringVar(win,value='')
    model=tk.StringVar(win,value='')
    message=tk.StringVar(win,value=t('选择已有索引目录','Select an existing index folder'))
    review_label=tk.StringVar(win,value='')
    bar=ttk.Frame(frame);bar.pack(fill='x',pady=3)
    ttk.Entry(bar,textvariable=folder,state='readonly').pack(side='left',fill='x',expand=True)
    searchbar=ttk.Frame(frame);searchbar.pack(fill='x',pady=3)
    keyword_entry=ttk.Entry(searchbar,textvariable=keyword)
    keyword_entry.pack(side='left',fill='x',expand=True)
    table=ttk.Treeview(frame,columns=('path','sha'),show='headings',selectmode='extended',height=5)
    table.heading('path',text=t('资料路径（多选）','Document path (multi-select)'))
    table.heading('sha',text='SHA-256')
    table.column('path',width=400);table.column('sha',width=420)
    table.pack(fill='both',expand=True)
    modelbar=ttk.Frame(frame);modelbar.pack(fill='x',pady=3)
    selector=ttk.Combobox(modelbar,textvariable=model,state='disabled')
    selector.pack(side='left',fill='x',expand=True)
    ttk.Label(modelbar,text=f'127.0.0.1:{port}').pack(side='left')
    ttk.Label(frame,text=t('问题','Question')).pack(anchor='w')
    question=tk.Text(frame,height=3,wrap='word');question.pack(fill='x')
    controls_bar=ttk.Frame(frame);controls_bar.pack(fill='x',pady=3)
    ttk.Label(frame,textvariable=review_label,wraplength=940).pack(anchor='w')
    payload=tk.Text(frame,height=6,wrap='word',state='disabled');payload.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('模型回复（未核实，不自动保存）','Model reply (unverified; not automatically retained)')).pack(anchor='w')
    answer=tk.Text(frame,height=5,wrap='word',state='disabled');answer.pack(fill='both',expand=True)
    ttk.Label(frame,textvariable=message,wraplength=940).pack(anchor='w',pady=4)
    def replace(widget,text):
        widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text);widget.configure(state='disabled')
    def clear_review():
        nonlocal review,request
        review=None;request=None
        replace(payload,'');review_label.set('')
    def selected_paths():
        return tuple(rows[k] for k in table.selection() if k in rows)
    def inputs():
        return root,selected_paths(),keyword.get(),question.get('1.0','end-1c'),model.get(),models.get(model.get())
    def controls():
        normal='disabled' if busy else 'normal'
        for b in (choose,probe,keyword_entry,question):
            b.configure(state=normal)
        selector.configure(state='readonly' if models and not busy else 'disabled')
        run.configure(state='normal' if root is not None and not busy else 'disabled')
        prepare.configure(state='normal' if root is not None and 1<=len(selected_paths())<=4 and model.get() in models and not busy and not held else 'disabled')
        send.configure(state='normal' if review is not None and not busy and not held else 'disabled')
    def start(action,*args):
        nonlocal busy
        if busy:
            return
        busy=True;controls();message.set(t('正在处理…','Working…'))
        threading.Thread(target=_worker,args=(pending,action,workspace,port,args),daemon=True).start()
        win.after(80,poll)
    def poll():
        nonlocal busy,rows,models,review,request,held
        try:
            action,r=pending.get_nowait()
        except queue.Empty:
            win.after(80,poll);return
        busy=False
        status=r['status']
        if action=='search' and status=='available':
            rows={}
            table.delete(*table.get_children())
            for i,item in enumerate(r['matches']):
                key=str(i);rows[key]=item['relative_path']
                table.insert('','end',iid=key,values=(item['relative_path'],item['sha256']))
            message.set(t('快照搜索完成，请选择资料','Snapshot search complete; select documents')+f" | {len(rows)}"+('+' if r['more'] else ''))
        elif action=='probe' and status=='reported':
            models={item['name']:item['digest'] for item in r['models']}
            selector.configure(values=tuple(models));model.set(next(iter(models),''))
            message.set(t('已读取本机模型声明','Reported local models loaded'))
        elif action=='preview' and status=='review-required':
            review=r
            replace(payload,r['prompt'])
            review_label.set(t('实际发送内容','Exact proposed payload')+f" | {request[4]} | {request[5]} | revision {r['revision']}")
            message.set(t('请检查片段及来源后确认发送','Review excerpts and sources before sending'))
        elif action=='send' and status=='completed':
            replace(answer,r['text']);clear_review()
            message.set(t('回复完成（模型回答未经核实）','Reply completed (model answer unverified)'))
        else:
            clear_review()
            if action=='probe':
                models={};selector.configure(values=());model.set('')
            if action=='send' and status in ('outcome-unknown','busy-or-unresolved','request-mismatch'):
                held=True
            message.set(t('未完成，请核对状态；不自动重试：','Not completed; review state, no automatic retry: ')+str(status))
        controls()
    def select_index():
        nonlocal root,rows
        if busy:
            return
        value=filedialog.askdirectory(parent=win,mustexist=True)
        if not value:
            return
        p=Path(value)
        owner=Path(workspace).resolve()
        try:
            if p.resolve()!=p or p.is_relative_to(owner) or owner.is_relative_to(p):
                raise ValueError
        except (ValueError,OSError,RuntimeError):
            message.set(t('请选择与工作区分离的私有索引目录','Choose a private index separate from the workspace'));return
        root=p;folder.set(value);rows={};table.delete(*table.get_children());clear_review();controls()
    def search():
        nonlocal rows
        if not busy and root is not None:
            rows={};table.delete(*table.get_children());clear_review()
            start('search',root,keyword.get())
    def detect():
        if not busy:
            clear_review();start('probe')
    def prepare_action():
        nonlocal request
        if busy or held:
            return
        values=inputs()
        if values[0] is None or not 1<=len(values[1])<=4 or values[5] is None:
            return
        clear_review();request=values
        start('preview',*values[:4])
    def transmit():
        if busy or held or review is None:
            return
        if inputs()!=request:
            clear_review();controls();message.set(t('输入已变化，请重新预览','Inputs changed; preview again'));return
        if not messagebox.askyesno(win.title(),t('确认把预览的资料片段和问题发送到所选本机模型？','Send the reviewed document excerpts and question to the selected loopback model?'),parent=win):
            return
        if inputs()!=request:
            clear_review();controls();return
        index_root,paths,key,q,model_name,digest=request
        replace(answer,'')
        start('send',index_root,paths,key,q,dict(review),model_name,digest)
    choose=ttk.Button(bar,text=t('索引目录','Index folder'),command=select_index);choose.pack(side='right',padx=3)
    run=ttk.Button(searchbar,text=t('搜索资料','Search documents'),command=search);run.pack(side='right',padx=3)
    probe=ttk.Button(modelbar,text=t('检测模型','Detect models'),command=detect);probe.pack(side='right',padx=3)
    prepare=ttk.Button(controls_bar,text=t('预览发送内容','Preview payload'),command=prepare_action);prepare.pack(side='left')
    send=ttk.Button(controls_bar,text=t('确认发送','Confirm send'),command=transmit);send.pack(side='left',padx=3)
    table.bind('<<TreeviewSelect>>',lambda event:controls())
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    return win,dict(choose=choose,run=run,keyword=keyword,table=table,probe=probe,model=model,question=question,prepare=prepare,send=send,payload=payload,answer=answer,message=message)
