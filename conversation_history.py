"""Explicitly retained local conversation text and bounded context preview.

No model calls, tools, document access or automatic history transmission.
Private workspace SQLite contains unencrypted user text when explicitly saved.
"""
from contextlib import closing
from datetime import datetime,timezone
import json
import re
import uuid
import workspace_admin
import history_budget
import local_ai

ID=re.compile(r'[a-f0-9]{32}')
MAX_SESSIONS=1000
MAX_TURNS=10000
MAX_CONTEXT=8192


def _id(value):
    if type(value) is not str or not ID.fullmatch(value):
        raise ValueError('invalid conversation ID')
    return value


def _text(value,limit):
    if type(value) is not str or not value.strip() or '\x00' in value or len(value.encode('utf-8'))>limit:
        raise ValueError('invalid text')
    return value


def initialize(directory,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    with closing(workspace_admin._connect(directory,write=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY,title TEXT NOT NULL, revision INTEGER NOT NULL,archived INTEGER NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS conversation_turns (conversation TEXT NOT NULL,revision INTEGER NOT NULL,question TEXT NOT NULL,answer TEXT NOT NULL,model TEXT NOT NULL,digest TEXT NOT NULL,utc TEXT NOT NULL, PRIMARY KEY(conversation,revision)) WITHOUT ROWID')
        if not history_budget.permit_or_rollback(db):
            return {'status':'backup-capacity-hold'}
    return {'status':'available'}


def create(directory,title,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    _text(title,256)
    with closing(workspace_admin._connect(directory,write=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT COUNT(*) FROM conversations').fetchone()[0]>=MAX_SESSIONS:
            return {'status':'capacity-hold'}
        key=uuid.uuid4().hex
        db.execute('INSERT INTO conversations VALUES (?,?,0,0)',(key,title))
        if not history_budget.permit_or_rollback(db):
            return {'status':'backup-capacity-hold'}
    return {'status':'created','id':key,'revision':0}


def _session(db,key):
    row=db.execute('SELECT title,revision,archived FROM conversations WHERE id=?',(_id(key),)).fetchone()
    if row is None:
        raise ValueError('conversation missing')
    title,rev,archived=row
    _text(title,256)
    if type(rev) is not int or not 0<=rev<2**63-1 or archived not in (0,1):
        raise ValueError('invalid conversation record')
    return {'id':key,'title':title,'revision':rev,'archived':bool(archived)}


def append(directory,key,revision,*,question,answer,model,digest,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    _text(question,8192);_text(answer,16384)
    if not local_ai._matches(local_ai._MODEL,model) or not local_ai._matches(local_ai._SHA,digest):
        raise ValueError('invalid model identity')
    if type(revision) is not int or not 0<=revision<2**63-2:
        raise ValueError('invalid revision')
    with closing(workspace_admin._connect(directory,write=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        session=_session(db,key)
        if session['revision']!=revision or session['archived']:
            return {'status':'stale-or-archived'}
        if db.execute('SELECT COUNT(*) FROM conversation_turns').fetchone()[0]>=MAX_TURNS:
            return {'status':'capacity-hold'}
        rev=revision+1
        db.execute('INSERT INTO conversation_turns VALUES (?,?,?,?,?,?,?)',
            (key,rev,question,answer,model,digest,datetime.now(timezone.utc).isoformat(timespec='seconds')))
        db.execute('UPDATE conversations SET revision=? WHERE id=?',(rev,key))
        if not history_budget.permit_or_rollback(db):
            return {'status':'backup-capacity-hold'}
    return {'status':'recorded','revision':rev}


def archive(directory,key,revision,*,archived=True,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    if type(archived) is not bool or type(revision) is not int or not 0<=revision<2**63-2:
        raise ValueError('invalid revision or archive flag')
    with closing(workspace_admin._connect(directory,write=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        s=_session(db,key)
        if s['revision']!=revision:
            return {'status':'stale'}
        if s['archived']==archived:
            return {'status':'unchanged','revision':revision}
        db.execute('UPDATE conversations SET revision=?,archived=? WHERE id=?',(revision+1,int(archived),key))
    return {'status':'recorded','revision':revision+1}


def listing(directory,*,limit=100,offset=0):
    if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or not 0<=offset<=MAX_SESSIONS:
        raise ValueError('invalid page')
    with closing(workspace_admin._connect(directory)) as db:
        db.execute('BEGIN')
        rows=db.execute('SELECT id FROM conversations ORDER BY id LIMIT ? OFFSET ?',(limit+1,offset)).fetchall()
        return {'status':'available','sessions':[_session(db,r[0]) for r in rows[:limit]],'more':len(rows)>limit}


def _turn(row):
    rev,question,answer,model,digest,utc=row
    _text(question,8192);_text(answer,16384)
    if (type(rev) is not int or not 1<=rev<2**63-1 or not local_ai._matches(local_ai._MODEL,model)
            or not local_ai._matches(local_ai._SHA,digest) or type(utc) is not str or len(utc)>40):
        raise ValueError('invalid turn')
    return dict(revision=rev,question=question,answer=answer,model=model,digest=digest,utc=utc)


def history(directory,key,*,before=None,limit=20):
    if type(limit) is not int or not 1<=limit<=100 or (before is not None and (type(before) is not int or not 1<=before<2**63-1)):
        raise ValueError('invalid history page')
    with closing(workspace_admin._connect(directory)) as db:
        db.execute('BEGIN')
        session=_session(db,key)
        rows=db.execute('SELECT revision,question,answer,model,digest,utc FROM conversation_turns WHERE conversation=? AND revision<? ORDER BY revision DESC LIMIT ?',
                        (key,2**63-1 if before is None else before,limit+1)).fetchall()
        return {'status':'available','session':session,'turns':[_turn(r) for r in rows[:limit]],
                'next_before':rows[limit-1][0] if len(rows)>limit else None}


def preview(directory,key,question,*,include_history=False,max_turns=4):
    """Return exact proposed payload for human review, never transmit it."""
    _text(question,MAX_CONTEXT)
    if type(include_history) is not bool or type(max_turns) is not int or not 0<=max_turns<=8:
        raise ValueError('invalid context policy')
    h=history(directory,key,limit=max(1,max_turns))
    if h['session']['archived']:
        return {'status':'archived','transmission_allowed':False}
    def serialize(turns):
        # JSON separates role fields from text; it is not a prompt-injection defense.
        return json.dumps({'prior_turns':[{'user':r['question'],'assistant':r['answer']} for r in turns],
                           'current_question':question},ensure_ascii=False,separators=(',',':'))
    if not include_history or max_turns==0:
        return {'status':'review-required','prompt':question,'turns_included':0,'revision':h['session']['revision'],'transmission_allowed':False}
    selected=[]
    for r in h['turns'][:max_turns]:
        proposal=[r]+selected
        if len(serialize(proposal).encode('utf-8'))>MAX_CONTEXT:
            break
        selected=proposal
    payload=serialize(selected) if selected else question
    return {'status':'review-required','prompt':payload,'turns_included':len(selected),
            'revision':h['session']['revision'],'transmission_allowed':False}
