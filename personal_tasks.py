"""Local personal tasks, append-only revision history, no automatic deletion.

Separate from automation execution history. No AI, notifications, network or
task dispatch. Stored in Einstein's existing private SQLite workspace so the
existing SQLite snapshot includes it. Explicit additive initialization.
"""
from contextlib import closing
from datetime import date,datetime,timezone
import re
import uuid

import workspace_admin
import history_budget

_ID=re.compile(r'[a-f0-9]{32}')
_STATES=('open','done','cancelled','archived')
_TRANSITIONS={'open':('open','done','cancelled'),'done':('done','open','archived'),
              'cancelled':('cancelled','open','archived'),'archived':('archived','open')}
_MAX_TASKS=10000
_MAX_REVISIONS=50000
_MAX_REV=2**63-1


def _text(value,limit,required=False):
    if (type(value) is not str or len(value)>limit or '\x00' in value
            or (required and not value.strip())):
        raise ValueError('invalid task text')
    value.encode('utf-8',errors='strict')
    return value


def _due(value):
    if value is None:
        return None
    if type(value) is not str or len(value)!=10 or date.fromisoformat(value).isoformat()!=value:
        raise ValueError('invalid local calendar date')
    return value


def _values(title,notes,due,state):
    if state not in _STATES:
        raise ValueError('invalid task status')
    return _text(title,200,True),_text(notes,4000),_due(due),state


def _timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def initialize(directory,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    with closing(workspace_admin._connect(directory,write=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS personal_task_revisions ('
                   'task_id TEXT NOT NULL, revision INTEGER NOT NULL, title TEXT NOT NULL,'
                   'notes TEXT NOT NULL, due_date TEXT, state TEXT NOT NULL, changed_utc TEXT NOT NULL,'
                   'PRIMARY KEY(task_id,revision)) WITHOUT ROWID')
        if not history_budget.permit_or_rollback(db):
            return {'status':'backup-capacity-hold'}
    return {'status':'available'}


def _exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_task_revisions'").fetchone() is not None


def _id(value):
    if type(value) is not str or not _ID.fullmatch(value):
        raise ValueError('invalid task id')
    return value


def _record(row):
    task_id,rev,title,notes,due,state,changed=row
    _id(task_id)
    if type(rev) is not int or not 0<=rev<_MAX_REV:
        raise ValueError('invalid revision')
    _values(title,notes,due,state)
    if type(changed) is not str or len(changed)>40:
        raise ValueError('invalid timestamp')
    return dict(task_id=task_id,revision=rev,title=title,notes=notes,due_date=due,state=state,changed_utc=changed)


def _latest(db,task_id):
    row=db.execute('SELECT * FROM personal_task_revisions WHERE task_id=? ORDER BY revision DESC LIMIT 1',(task_id,)).fetchone()
    return _record(row) if row else None


def _capacity(db,*,new=False):
    if db.execute('SELECT COUNT(*) FROM personal_task_revisions').fetchone()[0]>=_MAX_REVISIONS:
        return False
    return not new or db.execute('SELECT COUNT(*) FROM personal_task_revisions WHERE revision=0').fetchone()[0]<_MAX_TASKS


def create(directory,*,title,notes='',due_date=None,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    values=_values(title,notes,due_date,'open')
    with closing(workspace_admin._connect(directory,write=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        if not _exists(db):
            return {'status':'not-initialized'}
        if not _capacity(db,new=True):
            return {'status':'capacity-hold'}
        task_id=uuid.uuid4().hex
        db.execute('INSERT INTO personal_task_revisions VALUES (?,?,?,?,?,?,?)',(task_id,0,*values,_timestamp()))
        if not history_budget.permit_or_rollback(db):
            return {'status':'backup-capacity-hold'}
        return {'status':'created','task':_latest(db,task_id)}


def change(directory,task_id,revision,*,title,notes,due_date,state,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    _id(task_id)
    if type(revision) is not int or not 0<=revision<_MAX_REV-1:
        raise ValueError('invalid revision')
    values=_values(title,notes,due_date,state)
    with closing(workspace_admin._connect(directory,write=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        if not _exists(db):
            return {'status':'not-initialized'}
        current=_latest(db,task_id)
        if current is None or current['revision']!=revision:
            return {'status':'stale'}
        if state not in _TRANSITIONS[current['state']]:
            return {'status':'transition-rejected'}
        if values==tuple(current[k] for k in ('title','notes','due_date','state')):
            return {'status':'unchanged','task':current}
        if not _capacity(db):
            return {'status':'capacity-hold'}
        db.execute('INSERT INTO personal_task_revisions VALUES (?,?,?,?,?,?,?)',
                   (task_id,revision+1,*values,_timestamp()))
        if not history_budget.permit_or_rollback(db):
            return {'status':'backup-capacity-hold'}
        return {'status':'recorded','task':_latest(db,task_id)}


def listing(directory,*,state=None,day=None,limit=100,offset=0):
    if state is not None and state not in _STATES:
        raise ValueError('invalid state filter')
    _due(day)
    if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or not 0<=offset<=_MAX_TASKS:
        raise ValueError('invalid page')
    with closing(workspace_admin._connect(directory)) as db:
        if not _exists(db):
            return {'status':'not-initialized','tasks':[]}
        rows=db.execute('SELECT r.* FROM personal_task_revisions r JOIN '
            '(SELECT task_id,MAX(revision) AS revision FROM personal_task_revisions GROUP BY task_id) latest '
            'ON r.task_id=latest.task_id AND r.revision=latest.revision '
            'WHERE (? IS NULL OR r.state=?) AND (? IS NULL OR r.due_date=?) '
            'ORDER BY r.due_date IS NULL,r.due_date,r.task_id LIMIT ? OFFSET ?',
            (state,state,day,day,limit+1,offset)).fetchall()
        return {'status':'available','tasks':[_record(row) for row in rows[:limit]],
                'more':len(rows)>limit,'next_offset':offset+limit if len(rows)>limit else None}


def history(directory,task_id,*,before=None,limit=100):
    _id(task_id)
    if type(limit) is not int or not 1<=limit<=100 or (before is not None and
            (type(before) is not int or not 0<=before<_MAX_REV)):
        raise ValueError('invalid history page')
    with closing(workspace_admin._connect(directory)) as db:
        if not _exists(db):
            return {'status':'not-initialized','revisions':[]}
        rows=db.execute('SELECT * FROM personal_task_revisions WHERE task_id=? AND revision<? '
            'ORDER BY revision DESC LIMIT ?', (task_id,_MAX_REV if before is None else before,limit+1)).fetchall()
        return {'status':'available','revisions':[_record(r) for r in rows[:limit]],
                'next_before':rows[limit-1][1] if len(rows)>limit else None}
