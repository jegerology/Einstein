"""Native local task editor, calendar date filter and retained history."""
import calendar
from datetime import date
import queue
import threading

import personal_tasks as tasks


def _worker(out,op,directory,args,kwargs):
    try:
        result=getattr(tasks,op)(directory,*args,**kwargs)
    except Exception:
        result={'status':'unconfirmed'}
    out.put_nowait((op,result))


def month_days(year,month):
    if type(year) is not int or not 1<=year<=9999 or type(month) is not int or not 1<=month<=12:
        raise ValueError('invalid calendar month')
    return calendar.Calendar(firstweekday=0).monthdayscalendar(year,month)


def build_dialog(parent,directory,language='zh-CN'):
    import tkinter as tk
    from tkinter import ttk,messagebox
    en=language=='en'
    def t(zh,eng):
        return eng if en else zh
    win=tk.Toplevel(parent)
    win.title(t('个人待办与日历','Tasks and calendar'))
    win.transient(parent)
    win.geometry('860x640')
    frame=ttk.Frame(win,padding=12)
    frame.pack(fill='both',expand=True)
    today=date.today()
    month=[today.year,today.month]
    day=tk.StringVar(win,value='')
    state_filter=tk.StringVar(win,value='all')
    title=tk.StringVar(win,value='')
    notes=tk.StringVar(win,value='')
    due=tk.StringVar(win,value='')
    state=tk.StringVar(win,value='open')
    message=tk.StringVar(win,value='')
    selected=None
    rows={}
    initialized=False
    busy=False
    offset=0
    next_offset=None
    history_before=None
    history_task=None
    pending=queue.Queue(maxsize=1)
    bar=ttk.Frame(frame);bar.pack(fill='x')
    ttk.Label(bar,text=t('日期筛选 (YYYY-MM-DD)','Date filter (YYYY-MM-DD)')).pack(side='left')
    day_entry=ttk.Entry(bar,textvariable=day,width=12);day_entry.pack(side='left',padx=4)
    filter_box=ttk.Combobox(bar,textvariable=state_filter,values=('all','open','done','cancelled','archived'),state='readonly',width=12)
    filter_box.pack(side='left',padx=4)
    cal=ttk.Frame(frame);cal.pack(anchor='w',pady=4)
    table=ttk.Treeview(frame,columns=('title','due','state','revision'),show='headings',height=7,selectmode='browse')
    for key,label,width in [('title',t('任务','Task'),350),('due',t('日期','Date'),115),('state',t('状态','State'),90),('revision',t('版本','Revision'),65)]:
        table.heading(key,text=label);table.column(key,width=width)
    table.pack(fill='both',expand=True)
    edit=ttk.Frame(frame);edit.pack(fill='x',pady=5)
    ttk.Label(edit,text=t('任务名称','Title')).grid(row=0,column=0,sticky='w')
    title_entry=ttk.Entry(edit,textvariable=title);title_entry.grid(row=0,column=1,sticky='ew')
    ttk.Label(edit,text=t('备注','Notes')).grid(row=1,column=0,sticky='w')
    notes_entry=ttk.Entry(edit,textvariable=notes);notes_entry.grid(row=1,column=1,sticky='ew')
    ttk.Label(edit,text=t('截止日期','Due date')).grid(row=2,column=0,sticky='w')
    due_entry=ttk.Entry(edit,textvariable=due);due_entry.grid(row=2,column=1,sticky='ew')
    ttk.Label(edit,text=t('状态','State')).grid(row=3,column=0,sticky='w')
    state_box=ttk.Combobox(edit,textvariable=state,values=('open','done','cancelled','archived'),state='readonly')
    state_box.grid(row=3,column=1,sticky='ew')
    edit.columnconfigure(1,weight=1)
    actions=ttk.Frame(frame);actions.pack(fill='x')
    hist=ttk.Treeview(frame,columns=('rev','state','title','notes','due','utc'),show='headings',height=4)
    for key,label,width in [('rev',t('版本','Rev'),45),('state',t('状态','State'),80),('title',t('原任务','Title'),155),('notes',t('原备注','Notes'),200),('due',t('原日期','Date'),100),('utc','UTC',180)]:
        hist.heading(key,text=label);hist.column(key,width=width)
    hist.pack(fill='both',expand=True,pady=4)
    ttk.Label(frame,textvariable=message,wraplength=800).pack(anchor='w')
    calendar_buttons=[]
    def controls():
        normal='disabled' if busy else 'normal'
        for w in (reload,day_entry):
            w.configure(state=normal)
        filter_box.configure(state='disabled' if busy else 'readonly')
        for w in calendar_buttons:
            w.configure(state=normal)
        setup.configure(state='normal' if not busy and not initialized else 'disabled')
        for w in (new,save,title_entry,notes_entry,due_entry):
            w.configure(state='normal' if initialized and not busy else 'disabled')
        state_box.configure(state='readonly' if initialized and not busy and selected is not None else 'disabled')
        history_button.configure(state='normal' if selected is not None and not busy else 'disabled')
        more.configure(state='normal' if next_offset is not None and not busy else 'disabled')
        older.configure(state='normal' if history_before is not None and history_task is not None and not busy else 'disabled')
    def start(op,*args,**kwargs):
        nonlocal busy
        if busy:
            return
        busy=True
        controls()
        message.set(t('正在处理…','Working…'))
        threading.Thread(target=_worker,args=(pending,op,directory,args,kwargs),daemon=True).start()
        win.after(80,poll)
    def clear_editor():
        nonlocal selected,history_before,history_task
        selected=None
        history_before=None
        history_task=None
        for v in (title,notes,due):
            v.set('')
        state.set('open')
        table.selection_remove(*table.selection())
        hist.delete(*hist.get_children())
    def show_listing(reset=True):
        nonlocal offset
        if busy:
            return
        if reset:
            offset=0
        clear_editor()
        start('listing',state=None if state_filter.get()=='all' else state_filter.get(),
              day=day.get() or None,offset=offset)
    def next_page():
        nonlocal offset
        if next_offset is not None:
            offset=next_offset
            show_listing(False)
    def poll():
        nonlocal busy,initialized,selected,rows,next_offset,history_before,history_task
        try:
            op,result=pending.get_nowait()
        except queue.Empty:
            win.after(80,poll)
            return
        busy=False
        status=result.get('status')
        if op=='listing':
            initialized=status=='available'
            rows={}
            table.delete(*table.get_children())
            for record in result.get('tasks',[]):
                key=record['task_id']
                rows[key]=record
                table.insert('','end',iid=key,values=(record['title'],record['due_date'] or '',record['state'],record['revision']))
            next_offset=result.get('next_offset')
            message.set(t('已读取','Loaded') if initialized else t('未初始化或读取失败','Not initialized or read failed'))
        elif op=='initialize' and status=='available':
            initialized=True
            show_listing()
            return
        elif op in ('create','change') and status in ('created','recorded','unchanged'):
            show_listing()
            return
        elif op=='history' and status=='available':
            for r in result['revisions']:
                hist.insert('','end',values=(r['revision'],r['state'],r['title'],r['notes'],r['due_date'] or '',r['changed_utc']))
            history_before=result['next_before']
            message.set(t('历史记录已读取','History loaded'))
        else:
            message.set(t('操作未完成；请刷新后核对：','Operation not completed; reload to reconcile: ')+str(status))
            if op in ('create','change'):
                clear_editor()
                initialized=False
        controls()
    def choose_record(event=None):
        nonlocal selected,history_before,history_task
        if busy:
            return
        keys=table.selection()
        if not keys or keys[0] not in rows:
            return
        selected=rows[keys[0]]
        title.set(selected['title']);notes.set(selected['notes']);due.set(selected['due_date'] or '');state.set(selected['state'])
        history_task=None;history_before=None
        hist.delete(*hist.get_children())
        controls()
    table.bind('<<TreeviewSelect>>',choose_record)
    def setup_task():
        if messagebox.askyesno(win.title(),t('初始化本地待办表？','Initialize the local task table?'),parent=win):
            start('initialize',confirmed=True)
    def save_task():
        if busy or not initialized:
            return
        vals=dict(title=title.get(),notes=notes.get(),due_date=due.get() or None,confirmed=True)
        if selected is None:
            start('create',**vals)
        else:
            start('change',selected['task_id'],selected['revision'],state=state.get(),**vals)
    def show_history():
        nonlocal history_task,history_before
        if selected is None or busy:
            return
        history_task=selected['task_id'];history_before=None
        hist.delete(*hist.get_children())
        start('history',history_task)
    def older_history():
        if history_task is not None and history_before is not None:
            start('history',history_task,before=history_before)
    def new_task():
        clear_editor()
        controls()
    def pick_day(value):
        day.set(value)
        show_listing()
    def draw_calendar():
        for w in cal.winfo_children():
            w.destroy()
        calendar_buttons.clear()
        def button(text,cmd,row,col):
            b=ttk.Button(cal,text=text,command=cmd,width=4)
            b.grid(row=row,column=col)
            calendar_buttons.append(b)
        def shift(delta):
            y,m=month
            n=(y-1)*12+m-1+delta
            if 0<=n<9999*12:
                month[:]=[n//12+1,n%12+1]
                draw_calendar();controls()
        button('‹',lambda:shift(-1),0,0)
        ttk.Label(cal,text=f'{month[0]:04d}-{month[1]:02d}').grid(row=0,column=1,columnspan=5)
        button('›',lambda:shift(1),0,6)
        for i,label in enumerate(('一','二','三','四','五','六','日') if not en else ('M','T','W','T','F','S','S')):
            ttk.Label(cal,text=label).grid(row=1,column=i)
        for j,week in enumerate(month_days(*month),2):
            for i,d in enumerate(week):
                if d:
                    button(str(d),lambda d=d:pick_day(f'{month[0]:04d}-{month[1]:02d}-{d:02d}'),j,i)
        button(t('全部','All'),lambda:pick_day(''),8,0)
    reload=ttk.Button(bar,text=t('刷新','Reload'),command=show_listing);reload.pack(side='left')
    more=ttk.Button(bar,text=t('下一页','Next'),command=next_page);more.pack(side='left')
    setup=ttk.Button(actions,text=t('初始化','Initialize'),command=setup_task)
    new=ttk.Button(actions,text=t('新建','New'),command=new_task)
    save=ttk.Button(actions,text=t('保存','Save'),command=save_task)
    history_button=ttk.Button(actions,text=t('历史','History'),command=show_history)
    older=ttk.Button(actions,text=t('更早版本','Older'),command=older_history)
    for b in (setup,new,save,history_button,older):
        b.pack(side='left',padx=3)
    draw_calendar()
    controls()
    win._einstein_busy=lambda:busy
    win.protocol('WM_DELETE_WINDOW',lambda:None if busy else win.destroy())
    win.after(0,show_listing)
    return win,dict(table=table,history=hist,setup=setup,new=new,save=save,title=title,notes=notes,due=due,state=state,day=day,reload=reload,history_button=history_button,message=message,filter=state_filter)
