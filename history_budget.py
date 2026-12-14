"""Conservative growth guard for new retained user history.

Reserve 8 MiB below the current 64 MiB snapshot ceiling for other state.
This is a size guard, not a guarantee of backup completion or a global quota.
Call inside the same SQLite write transaction as the proposed history write.
"""
import sqlite_recovery

RESERVE=8*1024*1024


def within_budget(db):
    if not db.in_transaction:
        raise ValueError('history growth check requires active transaction')
    pages=db.execute('PRAGMA page_count').fetchone()[0]
    size=db.execute('PRAGMA page_size').fetchone()[0]
    if type(pages) is not int or type(size) is not int or pages<0 or size<=0:
        raise ValueError('invalid database size')
    return pages*size<=sqlite_recovery._MAX_BYTES-RESERVE


def permit_or_rollback(db):
    if within_budget(db):
        return True
    db.rollback()
    return False
