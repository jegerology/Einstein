"""Native local text-index diagnostic, separate private index and explicit files."""
from pathlib import Path
import queue
import threading
import text_index as index


def _worker(out,action,root,args):
    try:
        if action=='inspect':
            result=index.inspect(root)
        elif action=='initialize':
            result=index.initialize(root,confirmed=True)
        elif action=='rebuild':
            source,files,revision,parser=args
            result=index.rebuild(root,source,files,revision,confirmed=True,pdf_store=parser)
        elif action=='parser':
            from pdf_parser_store import ensure
            parser,online=args
            result=ensure(parser,online=online,confirmed=True)
        elif action=='search':
            result=index.search(root,*args)
        else:
            raise ValueError('unsupported action')
    except Exception:
        result={'status':'unconfirmed'}
    out.put_nowait((action,result))


def build_dialog(parent,workspace,language='zh-CN'):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    def t(zh,en):
        return en if language=='en' else zh
    win=tk.Toplevel(parent)
    win.title(t('本地文本知识库','Local text knowledge base'))
    win.transient(parent)
    win.geometry('940x640')
    frame=ttk.Frame(win,padding=12);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=t('只索引明确选择的 UTF-8 文本、DOCX 正文和 XLSX 存储值（跳过公式单元格及隐藏工作表；可包含隐藏行列）。索引含私人文本且未加密；搜索的是快照，不保证原件最新。',
                          'Index only selected UTF-8 text, DOCX body and XLSX stored values (skip formula cells and hidden sheets; hidden rows/columns may be included). The local index is unencrypted; results are a snapshot, not guaranteed fresh.'),wraplength=850).pack(anchor='w')
    ttk.Label(frame,text=t('PDF 为独立可选模块：仅选择可信 PDF 文本层（非安全沙箱）；不支持 OCR。每次最多4份 PDF，单份最多32页，共享4 MiB索引预算。',
                          'PDF is optional: trusted text-layer PDFs only (not a security sandbox); no OCR. Up to four PDFs per rebuild, 32 pages each, shared 4 MiB index budget.'),wraplength=880).pack(anchor='w',pady=(4,0))
    root=None
    source=None
    parser=None
    parser_ready=False
    files=()
    revision=None
    uninitialized=False
    busy=False
    pending=queue.Queue(maxsize=1)
    root_text=tk.StringVar(win,value='')
    source_text=tk.StringVar(win,value='')
    parser_text=tk.StringVar(win,value='')
    parser_status=tk.StringVar(win,value=t('PDF 模块未检查','PDF parser not checked'))
    file_text=tk.StringVar(win,value=t('未选择文件','No files selected'))
    query=tk.StringVar(win,value='')
    message=tk.StringVar(win,value=t('请选择独立索引目录','Choose a separate index folder'))
    pathbar=ttk.Frame(frame);pathbar.pack(fill='x',pady=4)
    ttk.Entry(pathbar,textvariable=root_text,state='readonly').pack(side='left',fill='x',expand=True)
    srcbar=ttk.Frame(frame);srcbar.pack(fill='x',pady=4)
    ttk.Entry(srcbar,textvariable=source_text,state='readonly').pack(side='left',fill='x',expand=True)
    parserbar=ttk.Frame(frame);parserbar.pack(fill='x',pady=4)
    ttk.Entry(parserbar,textvariable=parser_text,state='readonly').pack(side='left',fill='x',expand=True)
    ttk.Label(frame,textvariable=parser_status,wraplength=880).pack(anchor='w')
    filebar=ttk.Frame(frame);filebar.pack(fill='x',pady=4)
    ttk.Label(filebar,textvariable=file_text).pack(side='left')
    searchbar=ttk.Frame(frame);searchbar.pack(fill='x',pady=4)
    entry=ttk.Entry(searchbar,textvariable=query);entry.pack(side='left',fill='x',expand=True)
    table=ttk.Treeview(frame,columns=('path','size','sha'),show='headings')
    for key,label,width in [('path',t('相对文件路径','Relative file path'),350),('size',t('字节数','Bytes'),80),('sha','SHA-256',440)]:
        table.heading(key,text=label);table.column(key,width=width)
    table.pack(fill='both',expand=True)
    ttk.Label(frame,textvariable=message,wraplength=850).pack(anchor='w',pady=5)
    def pdf_count():
        return sum(Path(name).suffix.lower()=='.pdf' for name in files)
    def parser_scope():
        if parser is None or root is None or source is None:
            return False
        try:
            p=index._folder(parser)
            others=(index._folder(root),index._folder(source),Path(workspace).resolve())
            return not any(p.is_relative_to(q) or q.is_relative_to(p) for q in others)
        except (ValueError,OSError,RuntimeError):
            return False
    def controls():
        for b in (choose_index,choose_source,choose_parser,entry):
            b.configure(state='disabled' if busy else 'normal')
        choose_files.configure(state='normal' if not busy and source is not None else 'disabled')
        reload.configure(state='normal' if not busy and root is not None else 'disabled')
        setup.configure(state='normal' if not busy and uninitialized else 'disabled')
        parser_ok=not busy and parser is not None and root is not None and source is not None
        check_parser.configure(state='normal' if parser_ok else 'disabled')
        deploy_parser.configure(state='normal' if parser_ok else 'disabled')
        rebuild.configure(state='normal' if not busy and revision is not None and files and (not pdf_count() or (pdf_count()<=4 and parser_ready)) else 'disabled')
        run.configure(state='normal' if not busy and revision is not None else 'disabled')
    def start(action,*args):
        nonlocal busy
        if busy or root is None:
            return
        busy=True
        table.delete(*table.get_children())
        message.set(t('正在处理…','Working…'))
        controls()
        threading.Thread(target=_worker,args=(pending,action,root,args),daemon=True).start()
        win.after(80,poll)
    def poll():
        nonlocal busy,revision,uninitialized,parser_ready
        try:
            action,result=pending.get_nowait()
        except queue.Empty:
            win.after(80,poll)
            return
        busy=False
        status=result['status']
        if action=='parser':
            parser_ready=status in ('healthy','activated')
            labels={'healthy':t('PDF 环境完整，可离线使用','PDF environment intact; offline reuse'),
                    'activated':t('PDF 环境已部署','PDF environment deployed'),
                    'offline-unavailable':t('未部署；可明确授权首次安装','Not deployed; authorize first installation'),
                    'damaged-held':t('环境损坏，已停止使用；保留现场','Damaged environment held; retained'),
                    'interrupted-held':t('目录非空或安装中断，已暂停','Nonempty folder or interrupted deployment held')}
            parser_status.set(labels.get(status,t('PDF 环境未确认；请检查目录与网络','PDF environment unconfirmed; check folder and network')))
            message.set(parser_status.get())
        elif status=='uninitialized':
            uninitialized=True
            revision=None
            message.set(t('空目录；需要显式初始化','Empty folder; explicit initialization required'))
        elif status in ('available','initialized','indexed'):
            uninitialized=False
            revision=result['revision']
            if action=='search':
                for r in result['matches']:
                    table.insert('','end',values=(r['relative_path'],r['size_bytes'],r['sha256']))
                message.set(t('快照搜索完成（未检查原件变化）','Snapshot search complete (source freshness not checked)')+f" | {len(result['matches'])}"+('+' if result['more'] else ''))
            else:
                message.set(t('索引就绪','Index ready')+f" | revision {revision} | "+str(result.get('documents',0)))
        else:
            uninitialized=False
            revision=None
            message.set(t('操作未确认；请重新读取索引，不自动重试：','Operation not confirmed; reload index, no automatic retry: ')+str(status))
        controls()
    def select_index():
        nonlocal root,revision,uninitialized,parser_ready
        if busy:
            return
        value=filedialog.askdirectory(parent=win,mustexist=True)
        if not value:
            return
        p=Path(value)
        owner=Path(workspace).resolve()
        try:
            # Keep private full-text index out of workspace snapshot by default.
            if p.resolve()!=p or p.is_relative_to(owner) or owner.is_relative_to(p):
                raise ValueError
        except (ValueError,OSError,RuntimeError):
            message.set(t('请选择与工作区分离的私有目录','Choose a private folder separate from the workspace'))
            return
        root=p
        parser_ready=False;parser_status.set(t('请重新检查 PDF 环境','Recheck PDF environment'))
        revision=None;uninitialized=False
        root_text.set(str(p))
        start('inspect')
    def select_source():
        nonlocal source,files,parser_ready
        if busy:
            return
        value=filedialog.askdirectory(parent=win,mustexist=True)
        if value:
            source=Path(value)
            parser_ready=False;parser_status.set(t('请重新检查 PDF 环境','Recheck PDF environment'))
            files=()
            source_text.set(value)
            file_text.set(t('未选择文件','No files selected'))
            controls()
    def select_parser():
        nonlocal parser,parser_ready
        if busy:
            return
        value=filedialog.askdirectory(parent=win,mustexist=True)
        if value:
            parser=Path(value);parser_ready=False;parser_text.set(value)
            parser_status.set(t('请检查或授权部署 PDF 环境','Check or authorize PDF environment deployment'))
            controls()
    def prepare_parser(online):
        nonlocal parser_ready
        if busy or not parser_scope():
            message.set(t('PDF 环境目录必须与资料、索引、工作区分离','PDF environment must be separate from source, index and workspace'));return
        if online and not messagebox.askyesno(win.title(),t('允许从固定官方来源下载并校验 Python 与 pypdf？仅在独立目录部署；不修改系统 Python。首次部署可能占用数百 MB。',
            'Allow verified downloads of pinned Python and pypdf from official sources? Independent folder only, no system Python changes; first setup may use hundreds of MB.'),parent=win):
            return
        parser_ready=False
        start('parser',parser,online)
    def select_files():
        nonlocal files
        if busy or source is None:
            return
        pattern='*.txt *.md *.csv *.tsv *.docx *.xlsx'+(' *.pdf' if parser_ready else '')
        chosen=filedialog.askopenfilenames(parent=win,initialdir=str(source),filetypes=[('Supported documents',pattern)])
        if not chosen:
            return
        try:
            names=tuple(Path(p).relative_to(source).as_posix() for p in chosen)
            if (not 1<=len(names)<=index.MAX_DOCS or sum(Path(n).suffix.lower()=='.pdf' for n in names)>4
                    or (any(Path(n).suffix.lower()=='.pdf' for n in names) and not parser_ready)):
                raise ValueError
        except ValueError:
            message.set(t('选择范围或数量无效','Invalid selection scope or count'))
            return
        files=names
        file_text.set(t('已选文件：','Selected files: ')+str(len(files)))
        controls()
    def initialize():
        if not busy and uninitialized and messagebox.askyesno(win.title(),t('在空目录建立独立索引？','Create a separate index in the empty folder?'),parent=win):
            start('initialize')
    def reindex():
        if busy or revision is None or not files:
            return
        if pdf_count() and (not parser_ready or not parser_scope() or pdf_count()>4):
            message.set(t('PDF 环境尚未就绪；请先检查','PDF environment is not ready; check it first'));return
        if messagebox.askyesno(win.title(),t('明确授权读取所选文本并替换派生索引？原始文件不会修改。','Authorize reading the selected text and replacing the derived index? Originals are not modified.'),parent=win):
            start('rebuild',source,files,revision,parser if pdf_count() else None)
    def search():
        if not busy and revision is not None:
            start('search',query.get())
    choose_index=ttk.Button(pathbar,text=t('索引目录','Index folder'),command=select_index)
    reload=ttk.Button(pathbar,text=t('读取','Reload'),command=lambda:start('inspect'))
    setup=ttk.Button(pathbar,text=t('初始化','Initialize'),command=initialize)
    choose_source=ttk.Button(srcbar,text=t('资料目录','Source folder'),command=select_source)
    choose_parser=ttk.Button(parserbar,text=t('PDF 环境目录','PDF environment'),command=select_parser)
    check_parser=ttk.Button(parserbar,text=t('离线检查','Offline check'),command=lambda:prepare_parser(False))
    deploy_parser=ttk.Button(parserbar,text=t('授权部署','Authorize setup'),command=lambda:prepare_parser(True))
    choose_files=ttk.Button(filebar,text=t('选择资料文件','Choose documents'),command=select_files)
    rebuild=ttk.Button(filebar,text=t('建立或重建索引','Build/rebuild index'),command=reindex)
    run=ttk.Button(searchbar,text=t('全文搜索','Search text'),command=search)
    for b in (choose_index,reload,setup,choose_source,choose_parser,check_parser,deploy_parser,choose_files,rebuild,run):
        b.pack(side='right',padx=3)
    entry.bind('<Return>',lambda event:search())
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    return win,dict(choose_parser=choose_parser,check_parser=check_parser,deploy_parser=deploy_parser,parser_status=parser_status,choose_index=choose_index,choose_source=choose_source,choose_files=choose_files,setup=setup,rebuild=rebuild,query=query,run=run,table=table,message=message)
