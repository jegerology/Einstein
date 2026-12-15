"""Explicit local UTF-8 text index, separate from originals and workspace.

Trusted private local folders, no hostile concurrent filesystem replacement.
No automatic crawling, external parsers, network, AI access or file execution.
Index contains private text; keep it local and protect it like original files.
"""
from contextlib import closing
import hashlib
import docx_text
import xlsx_text
import os
from pathlib import Path,PurePosixPath
import sqlite3
import stat
import unicodedata

DB='text-index.sqlite'
APP_ID=0x45495458
MAX_DOCS=128
MAX_FILE=128*1024
MAX_TOTAL=4*1024*1024
MAX_PATH=512
EXTENSIONS={'.txt','.md','.csv','.tsv','.docx','.xlsx'}


def _folder(value):
    p=Path(value)
    if (not p.is_absolute() or p!=p.resolve() or not p.is_dir()
            or p.is_symlink() or getattr(p,'is_junction',lambda:False)()
            or p.parent==p or str(p).startswith('\\\\')):
        raise ValueError('canonical private folder required')
    return p


def _fold(value):
    return unicodedata.normalize('NFC',value).casefold()


def initialize(directory,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    root=_folder(directory)
    if any(root.iterdir()):
        raise ValueError('empty index folder required')
    # Exclusive file creation; never replace an existing database.
    p=root/DB
    with p.open('xb'):
        pass
    if os.name=='posix':
        p.chmod(0o600)
    with closing(sqlite3.connect(p)) as db,db:
        db.execute(f'PRAGMA application_id={APP_ID}')
        db.execute('PRAGMA user_version=1')
        db.execute('CREATE TABLE state (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, source TEXT)')
        db.execute('INSERT INTO state VALUES (1,0,NULL)')
        db.execute('CREATE TABLE documents (relative_path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, folded_text TEXT NOT NULL, size_bytes INTEGER NOT NULL)')
    return {'status':'initialized','revision':0}


def _connect(root,write=False):
    p=root/DB
    if (p.resolve()!=p or not p.is_file() or p.is_symlink()
            or p.stat().st_nlink!=1):
        raise ValueError('index unavailable')
    for suffix in ('-journal','-wal','-shm'):
        side=Path(str(p)+suffix)
        if side.is_symlink() or getattr(side,'is_junction',lambda:False)():
            raise ValueError('unsafe index sidecar')
    db=sqlite3.connect(p.as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True,timeout=1)
    try:
        db.execute('PRAGMA trusted_schema=OFF')
        if not write:
            db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA application_id').fetchone()!=(APP_ID,) or db.execute('PRAGMA user_version').fetchone()!=(1,):
            raise ValueError('unknown index schema')
        return db
    except BaseException:
        db.close()
        raise


def _revision(db):
    r=db.execute('SELECT revision FROM state WHERE id=1').fetchone()
    if r is None or type(r[0]) is not int or not 0<=r[0]<2**63-1:
        raise ValueError('invalid revision')
    return r[0]


def _load(root,relative,*,pdf_store=None):
    if (type(relative) is not str or not relative or len(relative)>MAX_PATH
            or '\\' in relative or ':' in relative or any(ord(c)<32 for c in relative)):
        raise ValueError('invalid relative path')
    parts=relative.split('/')
    if any(not part or part.startswith('.') or part.endswith((' ','.')) for part in parts):
        raise ValueError('hidden or invalid relative path')
    p=root
    dev=root.stat().st_dev
    for i,part in enumerate(parts):
        p=p/part
        info=p.lstat()
        attrs=getattr(info,'st_file_attributes',0)
        if (p.resolve()!=p or info.st_dev!=dev or stat.S_ISLNK(info.st_mode)
                or attrs & (getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024)
                            |getattr(stat,'FILE_ATTRIBUTE_HIDDEN',2)
                            |getattr(stat,'FILE_ATTRIBUTE_SYSTEM',4))
                or (i<len(parts)-1 and not stat.S_ISDIR(info.st_mode))):
            raise ValueError('unsafe source member')
    is_pdf=p.suffix.lower()=='.pdf' and pdf_store is not None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or (p.suffix.lower() not in EXTENSIONS and not is_pdf)
            or info.st_size>(MAX_TOTAL if is_pdf else docx_text.MAX_ARCHIVE if p.suffix.lower()=='.docx' else xlsx_text.MAX_ARCHIVE if p.suffix.lower()=='.xlsx' else MAX_FILE)):
        raise ValueError('unsupported file')
    if is_pdf:
        from pdf_parser_store import extract_selected
        result=extract_selected(pdf_store,p,confirmed=True)
        if result['status']!='extracted' or result['size_bytes']!=info.st_size or p.stat().st_mtime_ns!=info.st_mtime_ns:
            raise ValueError('PDF unavailable or changed; retain previous index')
        folded=_fold('\n'.join(item['text'] for item in result['pages']))
        if len(folded.encode('utf-8'))>MAX_FILE*4:
            raise ValueError('normalized PDF text budget')
        return (relative,result['source_sha256'],folded,info.st_size)
    if p.suffix.lower()=='.xlsx':
        result=xlsx_text.extract(p,confirmed=True)
        if result['status']!='extracted' or result['size_bytes']!=info.st_size or p.stat().st_mtime_ns!=info.st_mtime_ns:
            raise ValueError('XLSX unavailable or changed; retain previous index')
        folded=_fold(result['text'])
        if len(folded.encode('utf-8'))>MAX_FILE*4:
            raise ValueError('normalized XLSX text budget')
        return (relative,result['source_sha256'],folded,info.st_size)
    if p.suffix.lower()=='.docx':
        result=docx_text.extract(p,confirmed=True)
        if p.stat().st_mtime_ns!=info.st_mtime_ns or p.stat().st_size!=info.st_size:
            raise ValueError('source changed')
        folded=_fold(result['text'])
        if '\x00' in folded or len(folded.encode('utf-8'))>MAX_FILE*4:
            raise ValueError('normalized text budget')
        return (relative,result['source_sha256'],folded,info.st_size)
    with p.open('rb') as f:
        data=f.read(MAX_FILE+1)
    if len(data)!=info.st_size or len(data)>MAX_FILE or p.stat().st_mtime_ns!=info.st_mtime_ns:
        raise ValueError('source changed or exceeded budget')
    text=data.decode('utf-8-sig',errors='strict')
    if '\x00' in text:
        raise ValueError('binary content')
    folded=_fold(text)
    if len(folded.encode('utf-8'))>MAX_FILE*4:
        raise ValueError('normalized text budget')
    return (relative,hashlib.sha256(data).hexdigest(),folded,len(data))


def rebuild(directory,source,files,revision,*,confirmed=False,pdf_store=None):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    if (type(files) is not tuple or not 1<=len(files)<=MAX_DOCS
            or any(type(x) is not str for x in files) or len(set(map(_fold,files)))!=len(files)
            or type(revision) is not int or not 0<=revision<2**63-2):
        raise ValueError('explicit bounded file list and revision required')
    root=_folder(directory)
    src=_folder(source)
    if root.is_relative_to(src) or src.is_relative_to(root):
        raise ValueError('separate source and index folders required')
    if pdf_store is not None:
        if sum(Path(name).suffix.lower()=='.pdf' for name in files)>4:
            raise ValueError('PDF document count budget')
        pdf_store=_folder(pdf_store)
        if any(pdf_store.is_relative_to(p) or p.is_relative_to(pdf_store) for p in (root,src)):
            raise ValueError('separate PDF parser store required')
    # Validate all requested documents before replacing anything.
    records=[]
    total=0
    for name in files:
        row=_load(src,name,pdf_store=pdf_store)
        total+=len(row[2].encode('utf-8'))+row[3]
        if total>MAX_TOTAL:
            raise ValueError('index budget exceeded')
        records.append(row)
    with closing(_connect(root,True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        if _revision(db)!=revision:
            return {'status':'stale'}
        db.execute('DELETE FROM documents')
        db.executemany('INSERT INTO documents VALUES (?,?,?,?)',records)
        db.execute('UPDATE state SET revision=?,source=? WHERE id=1',(revision+1,str(src)))
    return {'status':'indexed','revision':revision+1,'documents':len(records),'source_modified':False,'network_used':False}


def search(directory,query,*,limit=50):
    if (type(query) is not str or not query.strip() or len(query)>200
            or any(ord(c)<32 for c in query) or type(limit) is not int or not 1<=limit<=100):
        raise ValueError('invalid query')
    with closing(_connect(_folder(directory))) as db:
        db.execute('BEGIN')
        rev=_revision(db)
        rows=db.execute('SELECT relative_path,sha256,size_bytes FROM documents WHERE instr(folded_text,?)>0 ORDER BY relative_path LIMIT ?',(_fold(query.strip()),limit+1)).fetchall()
    return {'status':'available','revision':rev,'matches':[dict(relative_path=r[0],sha256=r[1],size_bytes=r[2]) for r in rows[:limit]],
            'more':len(rows)>limit,'snapshot_only':True,'source_freshness_checked':False,'network_used':False}


def inspect(directory):
    root=_folder(directory)
    if not any(root.iterdir()):
        return {'status':'uninitialized'}
    with closing(_connect(root)) as db:
        db.execute('BEGIN')
        rev=_revision(db)
        count=db.execute('SELECT COUNT(*) FROM documents').fetchone()[0]
        if not 0<=count<=MAX_DOCS:
            raise ValueError('index count invalid')
    return {'status':'available','revision':rev,'documents':count}
