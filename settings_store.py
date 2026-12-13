"""Reference per-user settings store, no OS registration or automatic actions."""
import json

DEFAULTS = {'theme':'system','language':'system','scale':100,'autostart':False,'background':False}


def validate(settings):
    if (type(settings) is not dict or set(settings) != set(DEFAULTS)
        or type(settings['theme']) is not str or settings['theme'] not in ('system','light','dark')
        or type(settings['language']) is not str or settings['language'] not in ('system','zh-CN','en')
        or type(settings['scale']) is not int or not 75 <= settings['scale'] <= 200
        or any(type(settings[k]) is not bool for k in ('autostart','background'))):
        raise ValueError('invalid settings')
    return dict(settings)


def initialize(db):
    if db.in_transaction: raise ValueError('caller transaction active')
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('CREATE TABLE IF NOT EXISTS user_settings (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, payload TEXT NOT NULL)')
        db.execute('INSERT OR IGNORE INTO user_settings VALUES (1,0,?)',(json.dumps(DEFAULTS,sort_keys=True),))
        db.commit()
    except BaseException:
        db.rollback(); raise


def read(db):
    row = db.execute('SELECT revision,payload FROM user_settings WHERE id=1').fetchone()
    if row is None or type(row[0]) is not int or not 0 <= row[0] < 2**63:
        raise ValueError('invalid stored revision')
    try:
        return row[0], validate(json.loads(row[1]))
    except (ValueError,TypeError,RecursionError):
        raise ValueError('invalid stored settings') from None


def save(db, revision, settings):
    validated = validate(settings)
    if type(revision) is not int or not 0 <= revision < 2**63-1 or db.in_transaction:
        raise ValueError('invalid revision or active transaction')
    db.execute('BEGIN IMMEDIATE')
    try:
        current, old = read(db)
        if revision != current: result='stale'
        elif old == validated: result='unchanged'
        else:
            db.execute('UPDATE user_settings SET revision=?, payload=? WHERE id=1',(revision+1,json.dumps(validated,sort_keys=True)))
            result='recorded'
        db.commit(); return result
    except BaseException:
        db.rollback(); raise


def portable_preferences(settings):
    s=validate(settings)
    return {k:s[k] for k in ('theme','language')}
