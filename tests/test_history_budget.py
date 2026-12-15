"""Retained history must not silently grow beyond snapshot budget."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import conversation_history as chat
import history_budget
import personal_tasks as tasks
import workspace_admin as admin
from backup_dialog import export_snapshot


class HistoryBudgetTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.workspace=root/'workspace';self.workspace.mkdir()
        self.dest=root/'backup';self.dest.mkdir()
        admin.initialize(self.workspace)
        tasks.initialize(self.workspace,confirmed=True)
        chat.initialize(self.workspace,confirmed=True)
        self.task=tasks.create(self.workspace,title='fixture',confirmed=True)['task']
        self.session=chat.create(self.workspace,'fixture',confirmed=True)['id']

    def test_growth_rejected_preserves_old_records(self):
        with closing(admin._connect(self.workspace)) as db:
            current=db.execute('PRAGMA page_count').fetchone()[0]*db.execute('PRAGMA page_size').fetchone()[0]
        with patch('history_budget.sqlite_recovery._MAX_BYTES',current+history_budget.RESERVE):
            result=tasks.change(self.workspace,self.task['task_id'],0,title='fixture',
                                notes='中'*4000,due_date=None,state='done',confirmed=True)
            self.assertEqual(result['status'],'backup-capacity-hold')
            result=chat.append(self.workspace,self.session,0,question='q',answer='x'*16000,
                               model='fixture',digest='a'*64,confirmed=True)
            self.assertEqual(result['status'],'backup-capacity-hold')
        self.assertEqual(len(tasks.history(self.workspace,self.task['task_id'])['revisions']),1)
        self.assertEqual(chat.history(self.workspace,self.session)['turns'],[])
        self.assertEqual(chat.history(self.workspace,self.session)['session']['revision'],0)

    def test_snapshot_contains_both_history_tables(self):
        r=chat.append(self.workspace,self.session,0,question='synthetic question',
                      answer='synthetic answer',model='fixture',digest='a'*64,confirmed=True)
        self.assertEqual(r['status'],'recorded')
        dest=self.dest/'snapshot.sqlite'
        self.assertEqual(export_snapshot(self.workspace,dest,confirmed=True)['status'],'exported')
        with closing(sqlite3.connect(dest)) as db:
            self.assertEqual(db.execute('SELECT title FROM personal_task_revisions').fetchall(),[('fixture',)])
            self.assertEqual(db.execute('SELECT question,answer FROM conversation_turns').fetchall(),
                             [('synthetic question','synthetic answer')])
