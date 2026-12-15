"""Bounded read-only XLSX cell-text subset, not a spreadsheet calculation engine.

Supports ordinary visible worksheets and stored shared/inline strings, numeric
and boolean values. Never evaluates formulas or follows external relationships.
No Excel installation or optional runtime required. Trusted local inputs only.
"""
from pathlib import Path
import hashlib
import io
import re
import stat
import xml.etree.ElementTree as ET
import zipfile

MAX_ARCHIVE=8*1024*1024
MAX_EXPANDED=32*1024*1024
MAX_MEMBERS=1024
MAX_XML=2*1024*1024
MAX_READ_XML=8*1024*1024
MAX_SHEETS=32
MAX_CELLS=20000
MAX_TEXT=128*1024
S='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
P='{http://schemas.openxmlformats.org/package/2006/relationships}'
SHEET=re.compile(r'xl/worksheets/sheet[1-9][0-9]{0,5}\.xml')
CELL=re.compile(r'[A-Z]{1,3}[1-9][0-9]{0,6}')
NUMBER=re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?')


def _strings(node):
    # Rich text runs only; omit phonetic annotations and extensions.
    out=[]
    for child in node:
        if child.tag==S+'t':
            out.append(child.text or '')
        elif child.tag==S+'r':
            text=child.find(S+'t')
            if text is not None:
                out.append(text.text or '')
    return ''.join(out)


def extract(source,*,confirmed=False):
    if confirmed is not True:
        return {'status':'confirmation-required'}
    path=Path(source)
    if (not path.is_absolute() or path.resolve()!=path or path.suffix.lower()!='.xlsx'
            or path.is_symlink() or not path.is_file()):
        raise ValueError('canonical local XLSX required')
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=MAX_ARCHIVE:
        raise ValueError('workbook size or identity budget')
    with path.open('rb') as f:
        data=f.read(MAX_ARCHIVE+1)
    if len(data)!=info.st_size or path.stat().st_mtime_ns!=info.st_mtime_ns:
        raise ValueError('workbook changed')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members=z.infolist()
            if (len(members)>MAX_MEMBERS or sum(m.file_size for m in members)>MAX_EXPANDED
                    or len({m.filename.casefold() for m in members})!=len(members)):
                raise ValueError('archive budget or duplicate members')
            for m in members:
                name=m.filename
                if (not name or name.startswith('/') or '\\' in name or ':' in name
                        or any(not x or x in ('.','..') for x in name.rstrip('/').split('/'))
                        or m.flag_bits&1 or m.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                        or stat.S_ISLNK(m.external_attr>>16)
                        or name.lower().endswith(('vbaproject.bin','.exe','.dll'))):
                    raise ValueError('unsupported archive member')
            if '[Content_Types].xml' not in z.namelist():
                raise ValueError('missing content types')
            xml_bytes=0
            def parse(name):
                nonlocal xml_bytes
                m=z.getinfo(name)
                xml_bytes+=m.file_size
                if not 0<m.file_size<=MAX_XML or xml_bytes>MAX_READ_XML:
                    raise ValueError('XML budget')
                with z.open(m) as f:
                    raw=f.read(MAX_XML+1)
                if len(raw)!=m.file_size:
                    raise ValueError('XML size mismatch')
                text=raw.decode('utf-8-sig',errors='strict')
                if '\x00' in text or '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():
                    raise ValueError('unsupported XML declarations')
                root=ET.fromstring(text)
                if sum(1 for _ in root.iter())>100000:
                    raise ValueError('XML node budget')
                return root
            book=parse('xl/workbook.xml')
            rels=parse('xl/_rels/workbook.xml.rels')
            if book.tag!=S+'workbook' or rels.tag!=P+'Relationships':
                raise ValueError('unsupported workbook')
            mapping={}
            shared=None
            seen_ids=set()
            for rel in rels:
                if rel.tag!=P+'Relationship':
                    raise ValueError('unsupported relationship')
                rid=rel.get('Id')
                if not rid or rid in seen_ids:
                    raise ValueError('duplicate or missing relationship ID')
                seen_ids.add(rid)
                kind=rel.get('Type','')
                if kind not in (R[1:-1]+'/worksheet',R[1:-1]+'/sharedStrings'):
                    continue
                if rel.get('TargetMode','Internal')!='Internal':
                    raise ValueError('external worksheet or string table')
                target=rel.get('Target','')
                target=target[1:] if target.startswith('/') else 'xl/'+target
                if kind.endswith('/worksheet'):
                    if not SHEET.fullmatch(target):
                        raise ValueError('unsupported worksheet target')
                    mapping[rid]=target
                else:
                    if shared is not None or target!='xl/sharedStrings.xml':
                        raise ValueError('unsupported shared string target')
                    shared=target
            strings=[]
            if shared:
                table=parse(shared)
                if table.tag!=S+'sst':
                    raise ValueError('invalid shared string table')
                strings=[_strings(n) for n in table if n.tag==S+'si']
                if len(strings)>MAX_CELLS or sum(len(x.encode('utf-8')) for x in strings)>MAX_READ_XML:
                    raise ValueError('shared string budget')
            sheets=book.find(S+'sheets')
            if sheets is None or not 1<=len(sheets)<=MAX_SHEETS:
                raise ValueError('worksheet budget')
            lines=[]
            names=[]
            total=0
            cells=0
            formulas=0
            hidden=0
            used=set()
            for sheet in sheets:
                if sheet.tag!=S+'sheet':
                    raise ValueError('unsupported sheet declaration')
                name=sheet.get('name','')
                rid=sheet.get(R+'id')
                state=sheet.get('state','visible')
                if (not name or len(name)>31 or any(ord(c)<32 for c in name)
                        or rid not in mapping or mapping[rid] in used
                        or state not in ('visible','hidden','veryHidden')):
                    raise ValueError('unsupported sheet')
                used.add(mapping[rid])
                if state!='visible':
                    hidden+=1
                    continue
                root=parse(mapping[rid])
                if root.tag!=S+'worksheet':
                    raise ValueError('invalid worksheet')
                names.append(name)
                sheetdata=root.find(S+'sheetData')
                if sheetdata is None:
                    continue
                coordinates=set()
                for row in sheetdata:
                    if row.tag!=S+'row':
                        raise ValueError('invalid worksheet row')
                    for cell in row:
                        if cell.tag!=S+'c':
                            continue
                        cells+=1
                        ref=cell.get('r','')
                        if cells>MAX_CELLS or not CELL.fullmatch(ref) or ref in coordinates:
                            raise ValueError('cell budget or invalid reference')
                        coordinates.add(ref)
                        if cell.find(S+'f') is not None:
                            formulas+=1
                            continue
                        kind=cell.get('t','n')
                        v=cell.findtext(S+'v',default='')
                        if kind=='inlineStr':
                            node=cell.find(S+'is')
                            value=_strings(node) if node is not None else ''
                        elif not v:
                            continue
                        elif kind=='s':
                            if not re.fullmatch(r'[0-9]{1,6}',v) or int(v)>=len(strings):
                                raise ValueError('invalid shared string index')
                            value=strings[int(v)]
                        elif kind in ('str','d','e'):
                            value=v
                        elif kind=='b' and v in ('0','1'):
                            value='TRUE' if v=='1' else 'FALSE'
                        elif kind=='n' and len(v)<=128 and NUMBER.fullmatch(v):
                            value=v
                        else:
                            raise ValueError('unsupported stored cell')
                        if '\x00' in value:
                            raise ValueError('invalid cell text')
                        if not value.strip():
                            continue
                        line=f'{name}!{ref}: {value}'
                        total+=len(line.encode('utf-8'))+1
                        if total>MAX_TEXT:
                            raise ValueError('extracted text budget')
                        lines.append(line)
    except (zipfile.BadZipFile,KeyError,ET.ParseError,RuntimeError,NotImplementedError) as exc:
        raise ValueError('unsupported XLSX archive') from exc
    return {'status':'extracted' if lines else 'no-text','text':'\n'.join(lines),
            'source_sha256':hashlib.sha256(data).hexdigest(),'size_bytes':len(data),
            'visible_sheets':names,'hidden_sheets_skipped':hidden,'formula_cells_skipped':formulas,
            'cells_examined':cells,'source_modified':False,'network_used':False}
