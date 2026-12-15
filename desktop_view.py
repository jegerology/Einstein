"""Optional native Tk workbench. Status reads only; explicit preferences edits.

Run only against an explicitly selected local private workspace.
The UI performs status reads off the main thread, one at a time.
"""
import argparse
import queue
import threading
from desktop_language import tr,effective_language

_LABELS = {
    'available':'可用','unavailable':'不可用','partial':'部分异常',
    'not-requested':'未请求','registry-invalid':'清单无效',
    'bytes-verified-not-health':'文件已校验，运行健康未验证',
    'inactive':'未激活','policy-hold':'策略阻止','policy-invalid':'策略无效',
    'state-invalid':'状态无效','state-unavailable':'状态不可用',
    'artifact-invalid':'文件损坏','artifact-missing':'文件缺失',
    'artifact-unavailable':'文件不可用','claimed':'已领取',
    'unknown':'结果未知','succeeded':'成功','failed':'失败',
}


PAGES=(('overview','系统总览'),('tasks','任务中心'),('components','组件中心'),
       ('ai','AI 中心'),('ecosystem','生态应用'),('backup','备份迁移'),('settings','系统设置'))


def view_rows(report,language='zh-CN',page='overview',model_report=None):
    """Convert the trusted local status contract to a small Chinese view."""
    def label(status):
        return tr(_LABELS.get(status,'未知状态'),language)
    def t(text):
        return tr(text,language)
    foundation=report['foundation']
    workspace=report['workspace']
    components=report['components']
    settings=workspace['settings']
    tasks=workspace['tasks']
    if page not in dict(PAGES):
        raise ValueError('unknown page')
    if page=='ai' and model_report is not None:
        state={'reported':'已报告','unavailable':'不可用','timed-out':'探测超时',
               'invalid-response':'响应无效','worker-unavailable':'探测进程不可用',
               'probing':'正在探测','not-requested':'未探测'}.get(model_report['status'],'未知状态')
        rows=[(t('本地模型'),t(state),t('模型信息由服务声明，未经身份验证')),
              (t('AI 调度'),t('未连接'),t('执行入口尚未接入界面'))]
        rows.extend((m['name'],t('摘要已报告'),m['digest']) for m in model_report['models'])
        return rows
    if page in ('ai','ecosystem','backup'):
        notices={
            'ai': [('本地模型','未探测','当前界面不发起推理'),('AI 调度','未连接','执行入口尚未接入界面')],
            'ecosystem': [('统一协议 V0.1','已纳入候选','兼容性不代表授权'),('应用连接','未连接','当前界面不建立应用通信')],
            'backup': [('备份与恢复','未执行','可显式导出未加密 SQLite 快照'),('NAS','未探测','实际 NAS 验收尚未完成')],
        }
        return [tuple(t(v) for v in row) for row in notices[page]]
    rows=[]
    if page=='overview':
        rows.append((t('核心'),label(foundation['core']),t('基础状态，不代表生产验收')))
    if page in ('overview','settings'):
        rows.append((t('设置'),label(settings['status']),''))
    if page in ('overview','tasks'):
        rows.append((t('任务历史'),label(tasks['status']),''))
    if page in ('overview','components'):
        rows.append((t('组件'),label(components['state']),''))
    if page in ('overview','settings') and settings['status']=='available':
        v=settings['values']
        rows.append((t('界面偏好'),str(v['theme']),f"{v['language']} / {v['scale']}%"))
    if page in ('overview','tasks') and tasks['status']=='available':
        for task in tasks['recent'][:20]:
            rows.append((t('任务 / ')+task['job'],label(task['state']),tr('记录槽位 ',language)+str(task['slot'])))
    if page in ('overview','components'):
        for c in components['components'][:128]:
            rows.append((t('组件 / ')+c['id'],label(c['status']),''))
    return rows


def read_report(directory, registry=None):
    from workbench_status import overview
    from bounded_json import MAX_BYTES
    if registry is None:
        raw=None
    else:
        # Registry is explicit, local, reviewed input. Reject rather than read
        # an unbounded file. No auto-discovery of paths.
        from pathlib import Path
        try:
            p=Path(registry)
            if not p.is_file() or p.is_symlink():
                raise OSError('registry unavailable')
            with p.open('rb') as stream:
                raw=stream.read(MAX_BYTES+1)
        except OSError:
            raw=b''
    return overview(directory, registry_raw=raw)


def read_view(directory, registry=None):
    return view_rows(read_report(directory, registry))


def load_into(output,directory,registry):
    try:
        output.put_nowait(('ok',read_view(directory,registry)))
    except Exception:
        output.put_nowait(('error',[]))


def load_window_into(output,directory,registry):
    try:
        report=read_report(directory,registry)
        settings=report['workspace']['settings']
        values=settings.get('values')
        output.put_nowait(('ok',report,values))
    except Exception:
        output.put_nowait(('error',None,None))


def build_window(directory,registry=None,*,model_port=11434):
    import tkinter as tk
    from tkinter import ttk,font
    from desktop_appearance import Appearance
    root=tk.Tk()
    root.title('Einstein | 本地管理中心')
    root.geometry('1040x640')
    root.minsize(720,400)
    frame=ttk.Frame(root,padding=16)
    frame.pack(fill='both',expand=True)
    root._einstein_title_font=font.nametofont('TkDefaultFont',root=root).copy()
    root._einstein_title_font.configure(size=18,weight='bold')
    title_label=ttk.Label(frame,text='Einstein 管理中心',font=root._einstein_title_font)
    title_label.pack(anchor='w')
    try:
        appearance=Appearance(root)
    except Exception:
        appearance=None
    subtitle=ttk.Label(frame,text='本地状态 · 偏好可编辑 · 不自动启动组件')
    subtitle.pack(anchor='w',pady=(4,12))
    bar=ttk.Frame(frame)
    bar.pack(fill='x')
    notice=tk.StringVar(value='未读取')
    ttk.Label(bar,textvariable=notice).pack(side='left')
    content=ttk.Frame(frame)
    content.pack(fill='both',expand=True,pady=(10,0))
    nav=ttk.Frame(content,padding=(0,0,12,0))
    nav.pack(side='left',fill='y')
    panel=ttk.Frame(content)
    panel.pack(side='left',fill='both',expand=True)
    page_title=ttk.Label(panel,text='系统总览',font=root._einstein_title_font)
    page_title.pack(anchor='w',pady=(0,8))
    actions=ttk.Frame(panel)
    actions.pack(fill='x')
    table_frame=ttk.Frame(panel)
    table_frame.pack(fill='both',expand=True)
    table=ttk.Treeview(table_frame,columns=('item','state','details'),show='headings',height=14)
    for key,title,width in (('item','项目',220),('state','状态',250),('details','说明',280)):
        table.heading(key,text=title)
        table.column(key,width=width,minwidth=90)
    # Table and scrollbar use the same parent (frame).
    scroll=ttk.Scrollbar(table_frame,orient='vertical',command=table.yview)
    hscroll=ttk.Scrollbar(table_frame,orient='horizontal',command=table.xview)
    table.configure(yscrollcommand=scroll.set,xscrollcommand=hscroll.set)
    hscroll.pack(side='bottom',fill='x')
    scroll.pack(side='right',fill='y',pady=8)
    table.pack(side='left',fill='both',expand=True,pady=8)
    pending=queue.Queue(maxsize=1)
    busy=False
    refresh_again=False
    language='zh-CN'
    current_page='overview'
    last_report=None
    nav_buttons={}
    model_report=None
    model_busy=False
    model_pending=queue.Queue(maxsize=1)
    def render_page():
        page_title.configure(text=tr(dict(PAGES)[current_page],language))
        children=table.get_children()
        if children:
            table.delete(*children)
        if last_report is not None:
            for row in view_rows(last_report,language,current_page,model_report):
                table.insert('','end',values=row)
        if current_page=='ai':
            probe_button.pack(side='left',pady=(0,6))
            ai_button.pack(side='left',pady=(0,6))
            conversation_button.pack(side='left',pady=(0,6))
            knowledge_button.pack(side='left',pady=(0,6))
        else:
            probe_button.pack_forget()
            ai_button.pack_forget()
            conversation_button.pack_forget()
            knowledge_button.pack_forget()
        if current_page=='ecosystem':
            discovery_button.pack(side='left',pady=(0,6))
        else:
            discovery_button.pack_forget()
        if current_page=='backup':
            backup_button.pack(side='left',pady=(0,6))
            copy_button.pack(side='left',pady=(0,6))
        else:
            backup_button.pack_forget()
            copy_button.pack_forget()
        if current_page=='settings':
            startup_button.pack(side='left',pady=(0,6))
        else:
            startup_button.pack_forget()
        if current_page=='components':
            runtime_button.pack(side='left',pady=(0,6))
        else:
            runtime_button.pack_forget()
        if current_page in ('overview','tasks'):
            personal_button.pack(side='left',pady=(0,6))
        else:
            personal_button.pack_forget()
        probe_button.configure(state='disabled' if model_busy else 'normal')
        for key,button in nav_buttons.items():
            button.configure(state='disabled' if key==current_page else 'normal')
    def select_page(key):
        nonlocal current_page
        current_page=key
        render_page()
    for key,label in PAGES:
        button=ttk.Button(nav,text=label,command=lambda k=key:select_page(k),width=16)
        button.pack(fill='x',pady=(0,6))
        nav_buttons[key]=button
    root._einstein_nav=nav_buttons
    def model_worker():
        try:
            from model_inventory import inventory
            result=inventory(confirmed=True,port=model_port)
        except Exception:
            result={'status':'worker-unavailable','models':[],'inference_allowed':False}
        model_pending.put_nowait(result)
    def model_poll():
        nonlocal model_busy,model_report
        try:
            model_report=model_pending.get_nowait()
        except queue.Empty:
            root.after(100,model_poll)
            return
        model_busy=False
        render_page()
    def probe_models():
        nonlocal model_busy,model_report
        if current_page!='ai' or model_busy:
            return
        model_busy=True
        model_report={'status':'probing','models':[],'inference_allowed':False}
        render_page()
        threading.Thread(target=model_worker,daemon=True).start()
        root.after(100,model_poll)
    probe_button=ttk.Button(actions,text='检测本地模型',command=probe_models)
    root._einstein_probe=probe_button
    backup_dialog=None
    def open_backup():
        nonlocal backup_dialog
        if backup_dialog is not None and backup_dialog.winfo_exists():
            backup_dialog.lift()
            return
        from backup_dialog import build_dialog as build_backup
        backup_dialog,*_=build_backup(root,directory,language)
    backup_button=ttk.Button(actions,text='导出本地快照',command=open_backup)
    root._einstein_backup=backup_button
    startup_dialog=None
    def open_startup():
        nonlocal startup_dialog
        if startup_dialog is not None and startup_dialog.winfo_exists():
            startup_dialog.lift()
            return
        from startup_dialog import build_dialog as build_startup
        startup_dialog,*_=build_startup(root,directory,language,on_saved=start)
    startup_button=ttk.Button(actions,text='启动管理',command=open_startup)
    root._einstein_startup=startup_button
    runtime_dialog=None
    def open_runtime():
        nonlocal runtime_dialog
        if runtime_dialog is not None and runtime_dialog.winfo_exists():
            runtime_dialog.lift()
            return
        from runtime_dialog import build_dialog as build_runtime
        runtime_dialog,*_=build_runtime(root,directory,language)
    runtime_button=ttk.Button(actions,text='运行环境诊断',command=open_runtime)
    root._einstein_runtime=runtime_button
    personal_window=None
    def open_personal():
        nonlocal personal_window
        if personal_window is not None and personal_window.winfo_exists():
            personal_window.lift()
            return
        from personal_task_dialog import build_dialog as build_personal
        personal_window,_=build_personal(root,directory,language)
    personal_button=ttk.Button(actions,text='个人待办与日历',command=open_personal)
    root._einstein_personal_tasks=personal_button
    ai_window=None
    def open_ai():
        nonlocal ai_window
        if ai_window is not None and ai_window.winfo_exists():
            ai_window.lift()
            return
        from ai_dialog import build_dialog as build_ai
        ai_window,_=build_ai(root,directory,language,port=model_port)
    ai_button=ttk.Button(actions,text='本地 AI 对话诊断',command=open_ai)
    root._einstein_ai_dialog=ai_button
    conversation_window=None
    def open_conversation():
        nonlocal conversation_window
        if conversation_window is not None and conversation_window.winfo_exists():
            conversation_window.lift()
            return
        from conversation_dialog import build_dialog as build_conversation
        conversation_window,_=build_conversation(root,directory,language,port=model_port)
    conversation_button=ttk.Button(actions,text='AI 会话与历史',command=open_conversation)
    root._einstein_conversation=conversation_button
    search_window=None
    def open_search():
        nonlocal search_window
        if search_window is not None and search_window.winfo_exists():
            search_window.lift()
            return
        from local_search_dialog import build_dialog as build_search
        search_window,_=build_search(root,language)
    text_window=None
    def open_text_index():
        nonlocal text_window
        if text_window is not None and text_window.winfo_exists():
            text_window.lift()
            return
        from text_index_dialog import build_dialog as build_text_index
        text_window,_=build_text_index(root,directory,language)
    search_button=ttk.Button(bar,text='本地文件搜索',command=open_search)
    search_button.pack(side='right',padx=6)
    root._einstein_search=search_button
    text_button=ttk.Button(bar,text='文本知识库',command=open_text_index)
    text_button.pack(side='right',padx=6)
    root._einstein_text_index=text_button
    copy_window=None
    def open_copy():
        nonlocal copy_window
        if copy_window is not None and copy_window.winfo_exists():
            copy_window.lift()
            return
        from workspace_copy_dialog import build_dialog as build_copy
        copy_window,_=build_copy(root,directory,language)
    copy_button=ttk.Button(actions,text='复制已关闭工作区',command=open_copy)
    root._einstein_workspace_copy=copy_button
    knowledge_window=None
    def open_knowledge():
        nonlocal knowledge_window
        if knowledge_window is not None and knowledge_window.winfo_exists():
            knowledge_window.lift()
            return
        from knowledge_ai_dialog import build_dialog as build_knowledge
        knowledge_window,_=build_knowledge(root,directory,language,port=model_port)
    knowledge_button=ttk.Button(actions,text='知识库问答',command=open_knowledge)
    root._einstein_knowledge_ai=knowledge_button
    discovery_window=None
    def open_discovery():
        nonlocal discovery_window
        if discovery_window is not None and discovery_window.winfo_exists():
            discovery_window.lift()
            return
        from ecosystem_discovery_dialog import build_dialog as build_discovery
        discovery_window,_=build_discovery(root,language)
    discovery_button=ttk.Button(actions,text='识别生态应用',command=open_discovery)
    root._einstein_ecosystem_discovery=discovery_button
    def translate_chrome():
        root.title(tr('Einstein | 本地管理中心',language))
        title_label.configure(text=tr('Einstein 管理中心',language))
        subtitle.configure(text=tr('本地状态 · 偏好可编辑 · 不自动启动组件',language))
        for key,text in (('item','项目'),('state','状态'),('details','说明')):
            table.heading(key,text=tr(text,language))
        refresh.configure(text=tr('刷新',language))
        edit_button.configure(text=tr('界面偏好',language))
        probe_button.configure(text=tr('检测本地模型',language))
        backup_button.configure(text=tr('导出本地快照',language))
        copy_button.configure(text='Copy closed workspace' if language=='en' else '复制已关闭工作区')
        startup_button.configure(text=tr('启动管理',language))
        runtime_button.configure(text=tr('运行环境诊断',language))
        ai_button.configure(text='Local AI diagnostic' if language=='en' else '本地 AI 对话诊断')
        conversation_button.configure(text='AI conversations' if language=='en' else 'AI 会话与历史')
        knowledge_button.configure(text='Knowledge Q&A' if language=='en' else '知识库问答')
        discovery_button.configure(text='Discover ecosystem apps' if language=='en' else '识别生态应用')
        search_button.configure(text='Local file search' if language=='en' else '本地文件搜索')
        text_button.configure(text='Text knowledge base' if language=='en' else '文本知识库')
        personal_button.configure(text='Tasks and calendar' if language=='en' else '个人待办与日历')
        for key,label in PAGES:
            nav_buttons[key].configure(text=tr(label,language))
    def poll():
        nonlocal busy,refresh_again,language,last_report
        try:
            state,report,values=pending.get_nowait()
        except queue.Empty:
            root.after(100,poll)
            return
        last_report=report
        message='读取完成（仅状态）' if state=='ok' else '读取失败，请手动刷新'
        if values is not None:
            language=effective_language(values['language'])
            translate_chrome()
            try:
                if appearance is None:
                    raise ValueError('appearance unavailable')
                appearance.apply(values['theme'],values['scale'])
            except (ValueError,tk.TclError):
                message='状态已读取，外观应用失败'
        render_page()
        notice.set(tr(message,language))
        busy=False
        refresh.configure(state='normal')
        if refresh_again:
            refresh_again=False
            root.after(0,start)
    def start():
        nonlocal busy,refresh_again
        if busy:
            refresh_again=True
            return
        busy=True
        refresh.configure(state='disabled')
        notice.set(tr('正在读取本地状态…',language))
        threading.Thread(target=load_window_into,args=(pending,directory,registry),daemon=True).start()
        root.after(100,poll)
    refresh=ttk.Button(bar,text='刷新',command=start)
    refresh.pack(side='right')
    dialog=None
    def edit_preferences():
        nonlocal dialog
        if dialog is not None and dialog.winfo_exists():
            dialog.lift()
            return
        from preferences_dialog import build_dialog
        dialog,*_=build_dialog(root,directory,on_saved=start,ui_language=language)
    edit_button=ttk.Button(bar,text='界面偏好',command=edit_preferences)
    edit_button.pack(side='right',padx=6)
    def request_close():
        # WM close must not interrupt an outstanding write or Tk worker result.
        if busy or model_busy or any(getattr(child,'_einstein_busy',lambda:False)()
                                    for child in root.winfo_children()):
            return False
        root.destroy()
        return True
    root._einstein_request_close=request_close
    root.protocol('WM_DELETE_WINDOW',request_close)
    root.after(0,start)
    return root,table,refresh,notice


def launch(directory,registry=None):
    from contextlib import nullcontext
    from pathlib import Path
    from instance_guard import workspace_instance
    from workspace_admin import DB_NAME
    # An uninitialized workspace remains a read-only diagnostic view. Do not
    # create a lock file that would prevent later explicit initialization.
    guard=workspace_instance(directory) if (Path(directory)/DB_NAME).is_file() else nullcontext()
    with guard:
        root,_,_,_=build_window(directory,registry)
        try:
            root.mainloop()
        finally:
            try:
                root.destroy()
            except Exception:
                pass


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',required=True)
    p.add_argument('--registry')
    a=p.parse_args(argv)
    try:
        launch(a.directory,a.registry)
    except ImportError:
        print('Optional Tk UI unavailable; use workbench_status.py.')
        return 1
    except Exception:
        print('Desktop unavailable; use workbench_status.py.')
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
