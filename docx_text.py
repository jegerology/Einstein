"""Bounded, read-only DOCX main-body extraction for explicit local diagnostics.

No rendering, external relationships, macro execution, ZIP extraction to disk,
or automatic indexing. Trusted private local input; no hostile filesystem races.
Strict UTF-8 XML subset, not a general Office parser.
"""
import hashlib
import io
from pathlib import Path
import stat
import xml.etree.ElementTree as ET
import zipfile

MAX_ARCHIVE=8*1024*1024
MAX_XML=2*1024*1024
MAX_EXPANDED=32*1024*1024
MAX_MEMBERS=1024
MAX_TEXT=128*1024
MAX_NODES=60000
W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def extract(source,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required','text':None}
    p=Path(source)
    if (not p.is_absolute() or p!=p.resolve() or p.suffix.lower()!='.docx'
            or not p.is_file() or p.is_symlink() or getattr(p,'is_junction',lambda:False)()):
        raise ValueError('explicit canonical DOCX path required')
    info=p.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=MAX_ARCHIVE:
        raise ValueError('invalid archive size or file type')
    with p.open('rb') as f:
        data=f.read(MAX_ARCHIVE+1)
    if len(data)!=info.st_size or p.stat().st_mtime_ns!=info.st_mtime_ns:
        raise ValueError('source changed')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members=z.infolist()
            if (len(members)>MAX_MEMBERS or sum(m.file_size for m in members)>MAX_EXPANDED
                    or len({m.filename.casefold() for m in members})!=len(members)):
                raise ValueError('archive budget or duplicate member')
            for m in members:
                name=m.filename
                parts=name.rstrip('/').split('/')
                if (not name or name.startswith('/') or '\\' in name or ':' in name
                        or any(not part or part in ('.','..') for part in parts)
                        or m.flag_bits&1 or m.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                        or stat.S_ISLNK(m.external_attr>>16) or name.lower().endswith(('vbaproject.bin','.exe','.dll'))):
                    raise ValueError('unsupported archive member')
            if '[Content_Types].xml' not in z.namelist() or 'word/document.xml' not in z.namelist():
                raise ValueError('missing DOCX parts')
            m=z.getinfo('word/document.xml')
            if not 0<m.file_size<=MAX_XML:
                raise ValueError('document XML budget')
            with z.open(m) as f:
                xml=f.read(MAX_XML+1)
            if len(xml)!=m.file_size:
                raise ValueError('XML size mismatch')
    except (zipfile.BadZipFile,NotImplementedError,RuntimeError) as exc:
        raise ValueError('invalid DOCX archive') from exc
    # Decode before checking declarations to prevent alternate encoding bypass.
    xml=xml.decode('utf-8-sig',errors='strict')
    if '\x00' in xml or '<!DOCTYPE' in xml.upper() or '<!ENTITY' in xml.upper():
        raise ValueError('unsupported XML declaration')
    try:
        tree=ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError('invalid document XML') from exc
    if tree.tag!=W+'document':
        raise ValueError('unsupported document root')
    body=tree.find(W+'body')
    if body is None:
        raise ValueError('missing main body')
    if sum(1 for _ in tree.iter())>MAX_NODES:
        raise ValueError('XML node budget')
    # Include ordinary paragraph and table-cell text; omit drawing text,
    # field instructions, deleted text, embedded objects and external content.
    paragraphs=[]
    total=0
    pending=[(body,False)]
    paragraph=None
    while pending:
        node,ending=pending.pop()
        if ending:
            if paragraph is not None:
                value=''.join(paragraph)
                total+=len(value.encode('utf-8'))+1
                if total>MAX_TEXT:
                    raise ValueError('extracted text budget')
                paragraphs.append(value)
                paragraph=None
            continue
        if node.tag in {W+'del',W+'drawing',W+'object',W+'pict',W+'altChunk',W+'instrText',W+'txbxContent'}:
            continue
        if node.tag==W+'p':
            if paragraph is not None:
                raise ValueError('unsupported nested paragraph')
            paragraph=[]
            pending.append((node,True))
        elif paragraph is not None and node.tag==W+'t':
            paragraph.append(node.text or '')
        elif paragraph is not None and node.tag in (W+'tab',W+'br',W+'cr'):
            paragraph.append('\t' if node.tag==W+'tab' else '\n')
        pending.extend((child,False) for child in reversed(list(node)))
    return {'status':'extracted','text':'\n'.join(paragraphs),
            'source_sha256':hashlib.sha256(data).hexdigest(),
            'paragraphs':len(paragraphs),'scope':'main-body-text-only',
            'source_modified':False,'network_used':False,'index_written':False}
