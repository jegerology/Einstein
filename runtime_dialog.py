"""Explicit diagnostic runtime management in a separate private scratch store.

Not a production dependency installer. No automatic startup/download, app
environment binding or modification of system Python. Worker code has no Tk
references. Trusted local directory and fixed reviewed diagnostic pins only.
"""
from pathlib import Path
import queue
import threading
import time


def operate(workspace,directory,operation,*,confirmed=False,online=False):
    from installed_runtime import DB,initialize,inspect
    import runtime_policy as policy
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
    policy.initialize(root,confirmed=True)
    result=policy.manual_tick(root,now=int(time.time()),online=online,confirmed=True)
    return result['maintenance'] if result['status']=='completed' else result

 
def policy_action(workspace,directory,action,*,revision=None,mode=None,interval=None,confirmed=False):
    from installed_runtime import DB,initialize
    import runtime_policy as policy
    root=Path(directory)
    owner=Path(workspace).resolve()
    if (not root.is_absolute() or root!=root.resolve() or not root.is_dir()
            or root.is_symlink() or getattr(root,'is_junction',lambda:False)()
            or root.is_relative_to(owner) or owner.is_relative_to(root)):
        return {'status':'directory-rejected'}
    if action=='setup':
        if confirmed is not True:
            return {'status':'confirmation-required'}
        if not any(root.iterdir()):
            initialize(root,confirmed=True)
        elif not (root/DB).is_file() or (root/DB).is_symlink():
            return {'status':'directory-rejected'}
        return {'status':'policy-loaded','policy':policy.initialize(root,confirmed=True)}
    if not (root/DB).is_file() or (root/DB).is_symlink():
        return {'status':'store-uninitialized'}
    if action=='save':
        if confirmed is not True:
            return {'status':'confirmation-required'}
        return policy.configure(root,revision,mode=mode,interval=interval,confirmed=True)
    if action=='background-read':
        return policy.background_status(root)
    if action in ('background-enable','background-disable'):
        return policy.configure_background(root,revision,enabled=action=='background-enable',confirmed=confirmed)
    if action=='tick':
        return policy.tick(root,now=int(time.time()))
    raise ValueError('unknown policy action')


def _policy_worker(output,args,kwargs):
    try:
        result=policy_action(*args,**kwargs)
    except Exception:
        result={'status':'unconfirmed'}
    output.put_nowait(result)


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
    revision=None
    session=False
    timer=None
    operation=None
    mode=tk.StringVar(win,value='manual')
    hours=tk.StringVar(win,value='24')
    session_text=tk.StringVar(win,value='')
    background_text=tk.StringVar(win,value='后台授权未读取 / Background permission not loaded')
    labels={'store-uninitialized':'测试目录尚未初始化','missing':'尚未部署',
            'healthy':'环境健康，可复用','damaged':'环境损坏','held':'策略阻止',
            'activated':'已部署或修复','offline-unavailable':'离线缓存不可用',
            'directory-rejected':'目录不符合要求','cache-held':'缓存需要检查',
            'generation-budget-hold':'环境保留数量已达上限','revoked':'版本已撤销',
            'stage-failed':'部署测试失败，未启用新环境','stale':'状态已变化，请重新检测',
            'unconfirmed':'结果未确认，请重新检测；不会自动重试。',
            'reconcile-required':'存在未确认任务，暂停维护','consent-required':'运行时版本已变化，请重新授权',
            'clock-regressed':'系统时间异常，暂停维护','policy-loaded':'维护策略已读取',
            'recorded':'维护策略已保存','unchanged':'维护策略未变化','disabled':'自动维护已关闭',
            'not-due':'尚未到维护时间','revision-budget-hold':'策略版本达到上限'}
    def controls():
        choose.configure(state='disabled' if busy else 'normal')
        state='normal' if selected is not None and not busy and not session else 'disabled'
        for b in (check,offline,online,setup):
            b.configure(state=state)
        ready=revision is not None and not busy and not session
        mode_box.configure(state='readonly' if ready else 'disabled')
        hours_box.configure(state='normal' if ready else 'disabled')
        save.configure(state='normal' if ready else 'disabled')
        background_read.configure(state=state)
        background_enable.configure(state='normal' if ready else 'disabled')
        background_disable.configure(state='normal' if ready else 'disabled')
        run.configure(state='normal' if session or (revision is not None and not busy) else 'disabled')
        choose.configure(state='disabled' if busy or session else 'normal')
        setup.configure(state='disabled' if busy or session or selected is None else 'normal')
    def poll():
        nonlocal busy,revision,session
        try:
            result=pending.get_nowait()
        except queue.Empty:
            win.after(100,poll)
            return
        busy=False
        if 'policy' in result:
            p=result['policy']
            revision=p['revision']
            mode.set(p['mode'])
            hours.set(str(p['interval']//3600))
        elif operation in ('setup','save','background-enable','background-disable','background-read'):
            revision=None
        if result.get('status')=='completed':
            result=result['maintenance']
        if result.get('status') in ('unconfirmed','reconcile-required','consent-required','clock-regressed','revision-budget-hold','disabled'):
            session=False
            revision=None
        # Every claim changes the durable revision; refresh explicitly before editing.
        if operation in ('tick','ensure'):
            revision=None
        if 'background_authorized' in result:
            background_text.set(('后台离线授权已开启 / Offline background permission enabled' if result['background_authorized'] else '后台授权关闭 / Background permission disabled')+'；未注册系统任务 / No OS task registered')
        elif operation in ('setup','save','background-enable','background-disable','background-read'):
            background_text.set('后台授权需重新读取 / Reload background permission')
        message.set(t(labels.get(result.get('status'),'未知状态')) if result.get('status') not in ('available','policy-hold') else ('已读取 / Loaded' if result['status']=='available' else '策略不允许 / Policy held'))
        generation=result.get('generation')
        details.set(('Generation: '+generation) if isinstance(generation,str) else '')
        session_text.set(t('本窗口自动维护已开启' if session else '本窗口自动维护已停止'))
        run.configure(text=t('停止本窗口自动维护' if session else '开始本窗口自动维护'))
        controls()
    def select():
        nonlocal selected,revision
        if busy:
            return
        value=filedialog.askdirectory(parent=win,title=t('请选择目录'),mustexist=True)
        if value:
            selected=value
            background_text.set('后台授权未读取 / Background permission not loaded')
            revision=None
            path.set(value)
            details.set('')
            message.set(t('目录已选择，尚未检测'))
            controls()
    def begin(op,network=False):
        nonlocal busy,operation
        if busy or session or selected is None:
            return
        prompt=('允许从固定官方来源下载约 22–31 MB 的 Python 测试运行时并部署？'
                if network else '确认在所选独立测试目录执行检测或离线维护？')
        if not messagebox.askyesno(t('运行环境诊断'),t(prompt),parent=win) or busy or session:
            return
        busy=True
        operation=op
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
    def start_policy(action,**kwargs):
        nonlocal busy,operation
        if busy or selected is None:
            return
        busy=True
        operation=action
        controls()
        message.set(t('正在检测或维护…'))
        threading.Thread(target=_policy_worker,args=(pending,(workspace,selected,action),kwargs),daemon=True).start()
        win.after(100,poll)
    def setup_policy():
        if messagebox.askyesno(t('运行环境诊断'),t('确认初始化或读取测试目录的维护策略？'),parent=win):
            start_policy('setup',confirmed=True)
    def save_policy():
        if revision is None or session:
            return
        try:
            interval=int(hours.get())*3600
            if not 3600<=interval<=30*86400:
                raise ValueError
        except ValueError:
            message.set(t('请输入 1–720 的整数小时。'))
            return
        if messagebox.askyesno(t('运行环境诊断'),t('保存固定版本的自动维护授权？联网模式允许下载；关闭窗口即停止本次会话调度。'),parent=win):
            start_policy('save',revision=revision,mode=mode.get(),interval=interval,confirmed=True)
    def session_tick():
        if session and not busy:
            start_policy('tick')
    def on_timer():
        nonlocal timer
        timer=None
        session_tick()
        timer=win.after(60000,on_timer)
    def toggle():
        nonlocal session
        if session:
            session=False
        elif not busy and revision is not None:
            session=True
            start_policy('tick')
        session_text.set(t('本窗口自动维护已开启' if session else '本窗口自动维护已停止'))
        run.configure(text=t('停止本窗口自动维护' if session else '开始本窗口自动维护'))
        controls()
    settings=ttk.LabelFrame(frame,text=t('自动维护策略'),padding=8)
    settings.pack(fill='x',pady=8)
    ttk.Label(settings,text=t('维护模式（manual/offline/online）')).pack(anchor='w')
    mode_box=ttk.Combobox(settings,textvariable=mode,values=('manual','offline','online'),state='disabled')
    mode_box.pack(fill='x')
    ttk.Label(settings,text=t('维护周期（小时）')).pack(anchor='w')
    hours_box=ttk.Entry(settings,textvariable=hours,state='disabled')
    hours_box.pack(fill='x')
    policy_bar=ttk.Frame(settings)
    policy_bar.pack(fill='x',pady=4)
    setup=ttk.Button(policy_bar,text=t('读取或初始化策略'),command=setup_policy)
    save=ttk.Button(policy_bar,text=t('保存策略'),command=save_policy)
    run=ttk.Button(policy_bar,text=t('开始本窗口自动维护'),command=toggle)
    for b in (setup,save,run):
        b.pack(side='left',padx=3)
    ttk.Label(settings,textvariable=session_text).pack(anchor='w')
    def set_background(enabled):
        if revision is None or busy or session:
            return
        prompt=('明确授权未来独立后台进程按当前离线策略运行？不下载、不注册系统任务。'
                if enabled else '撤销后台授权？已领取的工作不会被强制中断。')
        if messagebox.askyesno(t('运行环境诊断'),prompt if language!='en' else
                ('Authorize future independent offline worker? No download or OS task registration.' if enabled else
                 'Revoke background consent? An already claimed operation is not forcibly interrupted.'),parent=win):
            start_policy('background-enable' if enabled else 'background-disable',revision=revision,confirmed=True)
    background_bar=ttk.Frame(settings)
    background_bar.pack(fill='x',pady=4)
    background_read=ttk.Button(background_bar,text='后台状态 / Status',command=lambda:start_policy('background-read'))
    background_enable=ttk.Button(background_bar,text='授权 / Enable',command=lambda:set_background(True))
    background_disable=ttk.Button(background_bar,text='撤销 / Revoke',command=lambda:set_background(False))
    for b in (background_read,background_enable,background_disable):
        b.pack(side='left',padx=3)
    ttk.Label(settings,textvariable=background_text,wraplength=500).pack(anchor='w')
    win._einstein_background=(background_read,background_enable,background_disable,background_text)
    win._einstein_policy=(setup,save,run,mode,hours,session_text)
    win._einstein_tick=session_tick
    timer=win.after(60000,on_timer)
    def cancel_timer(event):
        if event.widget==win and timer is not None:
            win.after_cancel(timer)
    win.bind('<Destroy>',cancel_timer,add='+')
    controls()
    def close():
        if not busy:
            win.destroy()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',close)
    return win,choose,check,offline,online,message
