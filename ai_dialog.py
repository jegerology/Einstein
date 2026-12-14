"""Optional single-turn local AI dialog, generated diagnostic only.

The user explicitly chooses a reported loopback model and submits text. No
document access, tools, chat context upload or cloud fallback. Only job metadata
and request digest persist in the private workspace; not prompt/reply text.
Provider identity and remote forwarding cannot be independently verified.
"""
from contextlib import closing
import queue
import threading
import uuid

import ai_dispatch
import ai_queue
import local_ai
import model_inventory
import workspace_admin


def submit(directory,model,digest,prompt,*,confirmed=False,port=11434):
    if confirmed is not True:
        return {'status':'confirmation-required','text':None}
    # Local UI grants only this selected model/digest for this request.
    request=dict(app='einstein',workspace='local-ui',model=model,digest=digest,prompt=prompt)
    if not local_ai._request_valid(request):
        return {'status':'rejected','text':None}
    if type(port) is not int or not 1<=port<=65535:
        raise ValueError('invalid port')
    grants=frozenset((('einstein','local-ui',model,digest),))
    job='job-'+uuid.uuid4().hex
    claim='claim-'+uuid.uuid4().hex
    with closing(workspace_admin._connect(directory,write=True)) as db:
        ai_queue.initialize(db)
        # Hold rather than accumulating new requests after an interrupted
        # enqueue/dispatch. No implicit recovery or cancellation of old jobs.
        if db.execute("SELECT 1 FROM ai_jobs WHERE state IN ('queued','running','unknown') LIMIT 1").fetchone():
            return {'status':'busy-or-unresolved','text':None}
        queued=ai_queue.enqueue(db,job,tuple(request[k] for k in ('app','workspace','model','digest')),
                               ai_dispatch.request_digest(request),grants=grants,confirmed=True)
        if queued!='queued':
            return {'status':queued,'text':None}
        return ai_dispatch.dispatch_one(db,job,claim,request,grants=grants,enabled=True,
                                       confirmed=True,port=port,timeout=60)


def _worker(out,op,directory,port,args):
    try:
        result=(model_inventory.inventory(confirmed=True,port=port) if op=='probe'
                else submit(directory,*args,confirmed=True,port=port))
    except Exception:
        result={'status':'outcome-unknown' if op=='send' else 'unavailable','text':None}
    out.put_nowait((op,result))


def build_dialog(parent,directory,language='zh-CN',*,port=11434):
    import tkinter as tk
    from tkinter import ttk,messagebox
    def t(zh,en):
        return en if language=='en' else zh
    win=tk.Toplevel(parent)
    win.title(t('本地 AI 对话诊断','Local AI conversation diagnostic'))
    win.transient(parent)
    win.geometry('820x570')
    frame=ttk.Frame(win,padding=12)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('仅发送明确输入的文本至本机模型服务；不读取文件、不自动联网回退。服务自身是否转发无法验证。',
                          'Only explicitly entered text goes to the loopback provider. No file access or cloud fallback; provider forwarding is unverified.'),wraplength=760).pack(anchor='w')
    provider=tk.StringVar(win,value=f'127.0.0.1:{port}')
    ttk.Label(frame,textvariable=provider).pack(anchor='w',pady=4)
    bar=ttk.Frame(frame);bar.pack(fill='x')
    choice=tk.StringVar(win,value='')
    selector=ttk.Combobox(bar,textvariable=choice,state='disabled')
    selector.pack(side='left',fill='x',expand=True)
    digest=tk.StringVar(win,value='')
    ttk.Label(frame,textvariable=digest,wraplength=760).pack(anchor='w')
    ttk.Label(frame,text=t('本次问题（不自动携带历史上下文）','Current question (no automatic conversation context)')).pack(anchor='w',pady=4)
    prompt=tk.Text(frame,height=5,wrap='word')
    prompt.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('本次回复（仅当前窗口）','Current reply (window only)')).pack(anchor='w',pady=4)
    answer=tk.Text(frame,height=7,wrap='word',state='disabled')
    answer.pack(fill='both',expand=True)
    message=tk.StringVar(win,value=t('请先检测本地模型','Detect local models first'))
    ttk.Label(frame,textvariable=message,wraplength=760).pack(anchor='w',pady=5)
    pending=queue.Queue(maxsize=1)
    models={}
    busy=False
    held=False
    def controls():
        probe.configure(state='disabled' if busy else 'normal')
        selector.configure(state='readonly' if models and not busy else 'disabled')
        prompt.configure(state='disabled' if busy else 'normal')
        send.configure(state='normal' if not busy and not held and choice.get() in models else 'disabled')
    def selected(event=None):
        digest.set(models.get(choice.get(),''))
        controls()
    selector.bind('<<ComboboxSelected>>',selected)
    def show_text(text):
        answer.configure(state='normal');answer.delete('1.0','end');answer.insert('1.0',text)
        answer.configure(state='disabled')
    def start(op,*args):
        nonlocal busy
        if busy:
            return
        busy=True
        controls()
        message.set(t('正在处理…','Working…'))
        threading.Thread(target=_worker,args=(pending,op,directory,port,args),daemon=True).start()
        win.after(100,poll)
    def poll():
        nonlocal busy,held,models
        try:
            op,result=pending.get_nowait()
        except queue.Empty:
            win.after(100,poll)
            return
        busy=False
        status=result.get('status')
        if op=='probe':
            models={m['name']:m['digest'] for m in result.get('models',[])}
            selector.configure(values=tuple(models))
            choice.set(next(iter(models),''))
            selected()
            message.set(t('已读取模型声明','Reported models loaded') if status=='reported'
                        else t('本地模型服务不可用','Local model service unavailable'))
        else:
            if status=='completed':
                show_text(result['text'])
                message.set(t('回复完成','Reply completed'))
            else:
                if status in ('outcome-unknown','busy-or-unresolved','request-mismatch'):
                    held=True
                message.set(t('未完成；不会自动重试：','Not completed; no automatic retry: ')+str(status))
        controls()
    def detect():
        if not busy:
            start('probe')
    def transmit():
        if busy or held or choice.get() not in models:
            return
        model=choice.get()
        sha=models[model]
        text=prompt.get('1.0','end-1c')
        try:
            valid=0<len(text.encode('utf-8'))<=8192 and bool(text.strip())
        except UnicodeError:
            valid=False
        if not valid:
            message.set(t('请输入有效问题（最多8192字节）','Enter a valid question (8192 bytes maximum)'))
            return
        if not messagebox.askyesno(win.title(),t('将本次文本发送到所选本机模型？仅保存任务状态和请求摘要。',
                                                'Send this text to the selected local model? Only job status and request digest are retained.'),parent=win):
            return
        show_text('')
        start('send',model,sha,text)
    probe=ttk.Button(bar,text=t('检测模型','Detect models'),command=detect)
    probe.pack(side='left',padx=4)
    send=ttk.Button(frame,text=t('发送本次问题','Send question'),command=transmit)
    send.pack(anchor='e')
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    return win,dict(probe=probe,send=send,choice=choice,digest=digest,prompt=prompt,answer=answer,message=message)
