"""Optional native Tk workbench. Status reads only; explicit preferences edits.

Run only against an explicitly selected local private workspace.
The UI performs status reads off the main thread, one at a time.
"""
import argparse
import queue
import threading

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


def view_rows(report):
    """Convert the trusted local status contract to a small Chinese view."""
    def label(status):
        return _LABELS.get(status,'未知状态')
    foundation=report['foundation']
    workspace=report['workspace']
    components=report['components']
    settings=workspace['settings']
    tasks=workspace['tasks']
    rows=[('核心',label(foundation['core']),'基础状态，不代表生产验收'),
          ('设置',label(settings['status']),''),
          ('任务历史',label(tasks['status']),''),
          ('组件',label(components['state']),'')]
    if settings['status']=='available':
        v=settings['values']
        rows.append(('界面偏好',str(v['theme']),f"{v['language']} / {v['scale']}%"))
    if tasks['status']=='available':
        for t in tasks['recent'][:20]:
            rows.append(('任务 / '+t['job'],label(t['state']),f"记录槽位 {t['slot']}"))
    for c in components['components'][:128]:
        rows.append(('组件 / '+c['id'],label(c['status']),''))
    return rows


def read_view(directory, registry=None):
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
    return view_rows(overview(directory, registry_raw=raw))


def load_into(output,directory,registry):
    try:
        output.put_nowait(('ok',read_view(directory,registry)))
    except Exception:
        output.put_nowait(('error',[]))


def build_window(directory,registry=None):
    import tkinter as tk
    from tkinter import ttk
    root=tk.Tk()
    root.title('Einstein | 本地管理中心')
    root.geometry('820x520')
    root.minsize(520,320)
    frame=ttk.Frame(root,padding=16)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Einstein 管理中心',font=('TkDefaultFont',18,'bold')).pack(anchor='w')
    ttk.Label(frame,text='本地状态 · 偏好可编辑 · 不自动启动组件').pack(anchor='w',pady=(4,12))
    bar=ttk.Frame(frame)
    bar.pack(fill='x')
    notice=tk.StringVar(value='未读取')
    ttk.Label(bar,textvariable=notice).pack(side='left')
    table=ttk.Treeview(frame,columns=('item','state','details'),show='headings',height=14)
    for key,title,width in (('item','项目',220),('state','状态',250),('details','说明',280)):
        table.heading(key,text=title)
        table.column(key,width=width,minwidth=90)
    # Table and scrollbar use the same parent (frame).
    scroll=ttk.Scrollbar(frame,orient='vertical',command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y',pady=8)
    table.pack(side='left',fill='both',expand=True,pady=8)
    pending=queue.Queue(maxsize=1)
    busy=False
    def poll():
        nonlocal busy
        try:
            state,rows=pending.get_nowait()
        except queue.Empty:
            root.after(100,poll)
            return
        children=table.get_children()
        if children:
            table.delete(*children)
        for row in rows:
            table.insert('','end',values=row)
        notice.set('读取完成（仅状态）' if state=='ok' else '读取失败，请手动刷新')
        busy=False
        refresh.configure(state='normal')
    def start():
        nonlocal busy
        if busy:
            return
        busy=True
        refresh.configure(state='disabled')
        notice.set('正在读取本地状态…')
        threading.Thread(target=load_into,args=(pending,directory,registry),daemon=True).start()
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
        dialog,*_=build_dialog(root,directory,on_saved=start)
    ttk.Button(bar,text='界面偏好',command=edit_preferences).pack(side='right',padx=6)
    root.after(0,start)
    return root,table,refresh,notice


def launch(directory,registry=None):
    root,_,_,_=build_window(directory,registry)
    root.mainloop()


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
