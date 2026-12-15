"""Native saved local conversation diagnostic; explicit preview and retention."""
import queue
import threading

import conversation_history as history
import conversation_send
import model_inventory


def _worker(out,action,directory,port,args):
    try:
        if action=='initialize':
            result=history.initialize(directory,confirmed=True)
            if result['status']=='available':
                result=history.listing(directory)
        elif action=='listing':
            result=history.listing(directory,offset=args[0])
        elif action=='create':
            result=history.create(directory,args[0],confirmed=True)
        elif action=='history':
            result=history.history(directory,args[0],before=args[1])
        elif action=='archive':
            result=history.archive(directory,args[0],args[1],archived=args[2],confirmed=True)
        elif action=='probe':
            result=model_inventory.inventory(confirmed=True,port=port)
        elif action=='preview':
            key,question,include,model,digest=args
            result=history.preview(directory,key,question,include_history=include)
            if result['status']=='review-required':
                result=result|dict(key=key,question=question,include_history=include,model=model,digest=digest)
        elif action=='send':
            p=args[0]
            result=conversation_send.send_reviewed(directory,p['key'],p['revision'],p['question'],
                        model=p['model'],digest=p['digest'],prompt=p['prompt'],
                        include_history=p['include_history'],confirmed=True,port=port)
        else:
            raise ValueError('invalid conversation action')
    except Exception:
        result={'status':'outcome-unknown' if action=='send' else 'unconfirmed'}
    out.put_nowait((action,result))


def build_dialog(parent,directory,language='zh-CN',*,port=11434):
    import tkinter as tk
    from tkinter import ttk,messagebox
    def t(zh,en):
        return en if language=='en' else zh
    win=tk.Toplevel(parent)
    win.title(t('本地 AI 会话与历史','Local AI conversations and history'))
    win.transient(parent)
    win.geometry('980x760')
    frame=ttk.Frame(win,padding=12);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('仅与本机模型服务通信；服务自身转发无法验证。发送后明确保存成功问答到未加密的本地工作区（含备份）。',
                          'Loopback provider only; its forwarding is unverified. Successful turns are retained in the unencrypted workspace and its snapshots.'),wraplength=940).pack(anchor='w')
    sessions_bar=ttk.Frame(frame);sessions_bar.pack(fill='x',pady=4)
    model_bar=ttk.Frame(frame);model_bar.pack(fill='x',pady=4)
    title=tk.StringVar(win,value='')
    chosen=tk.StringVar(win,value='')
    model=tk.StringVar(win,value='')
    include=tk.BooleanVar(win,value=False)
    msg=tk.StringVar(win,value=t('先读取或初始化会话，再选择本地模型','Load or initialize conversations, then choose a local model'))
    review_label=tk.StringVar(win,value='')
    session_box=ttk.Combobox(sessions_bar,textvariable=chosen,state='disabled',width=35)
    session_box.pack(side='left',fill='x',expand=True)
    title_box=ttk.Entry(sessions_bar,textvariable=title,width=20)
    title_box.pack(side='left',padx=3)
    model_box=ttk.Combobox(model_bar,textvariable=model,state='disabled')
    model_box.pack(side='left',fill='x',expand=True)
    ttk.Label(model_bar,text=f'127.0.0.1:{port}').pack(side='left',padx=3)
    ttk.Label(frame,text=t('已保存历史（最近20轮，可读取更早记录）','Saved history (latest 20 turns; older turns available)')).pack(anchor='w')
    transcript=tk.Text(frame,height=8,wrap='word',state='disabled')
    transcript.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('本次问题','Current question')).pack(anchor='w')
    question=tk.Text(frame,height=3,wrap='word')
    question.pack(fill='x')
    context_bar=ttk.Frame(frame);context_bar.pack(fill='x',pady=3)
    include_box=ttk.Checkbutton(context_bar,text=t('包含近期历史（可选）','Include recent history (optional)'),variable=include)
    include_box.pack(side='left')
    ttk.Label(frame,textvariable=review_label,wraplength=940).pack(anchor='w')
    payload=tk.Text(frame,height=5,wrap='word',state='disabled')
    payload.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('本次回复','Current reply')).pack(anchor='w')
    answer=tk.Text(frame,height=4,wrap='word',state='disabled')
    answer.pack(fill='both',expand=True)
    ttk.Label(frame,textvariable=msg,wraplength=940).pack(anchor='w',pady=4)
    pending=queue.Queue(maxsize=1)
    busy=False
    held=False
    initialized=False
    sessions={}
    models={}
    current=None
    review=None
    offset=0
    more_sessions=False
    before=None
    history_rows=[]
    def replace(widget,text):
        widget.configure(state='normal')
        widget.delete('1.0','end')
        widget.insert('1.0',text)
        widget.configure(state='disabled')
    def clear_review():
        nonlocal review
        review=None
        replace(payload,'')
        review_label.set('')
    def controls():
        normal='disabled' if busy else 'normal'
        for b in (setup,reload,probe,title_box):
            b.configure(state=normal)
        session_box.configure(state='readonly' if sessions and not busy else 'disabled')
        model_box.configure(state='readonly' if models and not busy else 'disabled')
        create.configure(state='normal' if initialized and not busy else 'disabled')
        next_page.configure(state='normal' if more_sessions and not busy else 'disabled')
        older.configure(state='normal' if current and before is not None and not busy else 'disabled')
        archive.configure(state='normal' if current and not busy else 'disabled')
        archive.configure(text=t('恢复','Reopen') if current and current['archived'] else t('归档','Archive'))
        question.configure(state=normal)
        include_box.configure(state=normal)
        prepare.configure(state='normal' if current and not current['archived'] and model.get() in models and not held and not busy else 'disabled')
        send.configure(state='normal' if review is not None and not held and not busy else 'disabled')
    def start(action,*args):
        nonlocal busy
        if busy:
            return
        busy=True
        msg.set(t('正在处理…','Working…'))
        controls()
        threading.Thread(target=_worker,args=(pending,action,directory,port,args),daemon=True).start()
        win.after(80,poll)
    def display_history():
        replace(transcript,'\n\n'.join(f"{t('问题','Question')} [{r['revision']}]: {r['question']}\n{t('回复','Reply')}: {r['answer']}\n{r['model']}" for r in reversed(history_rows)))
    def poll():
        nonlocal busy,initialized,sessions,models,current,review,more_sessions,before,history_rows,offset,held
        try:
            action,r=pending.get_nowait()
        except queue.Empty:
            win.after(80,poll);return
        busy=False
        status=r['status']
        if action in ('initialize','listing') and status=='available':
            initialized=True
            sessions={f"{x['title']} [{x['id']}]":x for x in r['sessions']}
            session_box.configure(values=tuple(sessions))
            chosen.set('')
            current=None;before=None;history_rows=[]
            display_history();clear_review()
            more_sessions=r['more']
            msg.set(t('会话列表已读取','Conversations loaded'))
        elif action=='create' and status=='created':
            current=None;clear_review()
            offset=0;start('listing',offset);return
        elif action=='history' and status=='available':
            current=r['session']
            history_rows.extend(r['turns'])
            before=r['next_before']
            display_history()
            clear_review()
            msg.set(t('历史已读取','History loaded'))
        elif action=='archive' and status in ('recorded','unchanged'):
            key=current['id']
            history_rows=[];before=None;clear_review()
            start('history',key,None);return
        elif action=='probe' and status=='reported':
            models={x['name']:x['digest'] for x in r['models']}
            model_box.configure(values=tuple(models));model.set(next(iter(models),''))
            clear_review()
            msg.set(t('本机模型声明已读取','Reported local models loaded'))
        elif action=='preview' and status=='review-required':
            review=r
            replace(payload,r['prompt'])
            review_label.set(f"{t('待审核发送内容','Review exact payload')} | {r['model']} | {r['digest']} | {r['turns_included']} {t('轮历史','prior turns')}")
            msg.set(t('请核对实际发送文本，确认后发送并保存成功问答','Review the exact payload; confirm to send and retain a successful turn'))
        elif action=='send' and status=='completed':
            replace(answer,r['text'])
            current=current|{'revision':r['revision']}
            history_rows.insert(0,dict(revision=r['revision'],question=review['question'],answer=r['text'],model=review['model']))
            display_history()
            clear_review()
            question.configure(state='normal')
            question.delete('1.0','end')
            msg.set(t('回复完成，已保存本地历史','Reply completed and saved locally'))
        elif action=='send' and status=='completed-history-unconfirmed':
            replace(answer,r['text'])
            clear_review();current=None
            msg.set(t('回复已收到；本地保存未确认。请复制回复并重新读取历史，不会自动重发。','Reply received; local save unconfirmed. Copy reply and reload history. No automatic resend.'))
        else:
            clear_review()
            if action=='probe':
                models={};model_box.configure(values=());model.set('')
            if action=='send' and status in ('outcome-unknown','busy-or-unresolved','request-mismatch'):
                held=True
            msg.set(t('未完成，请核对状态；不自动重试：','Not completed; review state, no automatic retry: ')+str(status))
        controls()
    def setup_action():
        if not busy and messagebox.askyesno(win.title(),t('初始化会话表？成功问答将按发送确认保存为未加密本地历史。','Initialize conversation tables? Successful turns are retained as unencrypted local history with send confirmation.'),parent=win):
            start('initialize')
    def load():
        nonlocal offset
        if not busy:
            offset=0;start('listing',offset)
    def next_sessions():
        nonlocal offset
        if not busy and more_sessions:
            offset+=100;start('listing',offset)
    def choose(event=None):
        nonlocal current,history_rows,before
        if not busy and chosen.get() in sessions:
            current=None;history_rows=[];before=None;clear_review()
            start('history',sessions[chosen.get()]['id'],None)
    session_box.bind('<<ComboboxSelected>>',choose)
    def new_session():
        if not busy and initialized and title.get().strip():
            start('create',title.get())
    def older_history():
        if current and before is not None and not busy:
            start('history',current['id'],before)
    def archive_session():
        if current and not busy and messagebox.askyesno(win.title(),t('变更归档状态？保留历史，不删除。','Change archive state? History is retained, never deleted.'),parent=win):
            start('archive',current['id'],current['revision'],not current['archived'])
    def make_preview():
        if busy or held or not current or current['archived'] or model.get() not in models:
            return
        clear_review()
        start('preview',current['id'],question.get('1.0','end-1c'),include.get(),model.get(),models[model.get()])
    def transmit():
        if busy or held or review is None:
            return
        if (question.get('1.0','end-1c')!=review['question'] or include.get()!=review['include_history']
                or model.get()!=review['model'] or models.get(model.get())!=review['digest']):
            clear_review();controls();msg.set(t('输入已变化，请重新预览','Inputs changed; preview again'));return
        if messagebox.askyesno(win.title(),t('确认将已预览文本发送至所选本机模型，并在成功后保存本次问答？','Send the reviewed payload to the selected loopback model and retain the successful turn?'),parent=win):
            replace(answer,'');start('send',dict(review))
    setup=ttk.Button(sessions_bar,text=t('初始化','Initialize'),command=setup_action)
    reload=ttk.Button(sessions_bar,text=t('读取','Load'),command=load)
    next_page=ttk.Button(sessions_bar,text=t('下一页','Next'),command=next_sessions)
    create=ttk.Button(sessions_bar,text=t('新会话','New session'),command=new_session)
    archive=ttk.Button(sessions_bar,text=t('归档','Archive'),command=archive_session)
    older=ttk.Button(sessions_bar,text=t('更早历史','Older turns'),command=older_history)
    for b in (setup,reload,next_page,create,archive,older):
        b.pack(side='left',padx=2)
    probe=ttk.Button(model_bar,text=t('检测模型','Detect models'),command=lambda:start('probe'))
    probe.pack(side='left',padx=3)
    prepare=ttk.Button(context_bar,text=t('预览发送内容','Preview payload'),command=make_preview)
    send=ttk.Button(context_bar,text=t('确认发送并保存','Send and retain'),command=transmit)
    prepare.pack(side='left',padx=3);send.pack(side='left',padx=3)
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    return win,dict(setup=setup,reload=reload,create=create,title=title,session_box=session_box,chosen=chosen,
                    probe=probe,model=model,question=question,include=include,prepare=prepare,send=send,
                    payload=payload,answer=answer,message=msg,archive=archive,history=transcript)
