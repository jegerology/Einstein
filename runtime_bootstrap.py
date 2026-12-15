"""Pinned standalone CPython bootstrap diagnostic, not a production installer.

Only two official release assets; trusted exclusive generated scratch directory.
No system installation, PATH modification, arbitrary URL, or distribution.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit,quote

VERSION='3.12.16'
TAG='20261211'
BASE='https://github.com/astral-sh/python-build-standalone/releases/download/'+TAG+'/'
PINS={
 'win32':('x86_64-pc-windows-msvc','7e10570ab4d0c7b21560f86ddf8b2214f4192a9ec4428c57b8250adab68755cd'),
 'linux':('x86_64-unknown-linux-gnu','cd332a11067f6b347839bc5f88a350b0bc00437a1e1db7629d66e03a7d4fba56'),
}
MAX_ARCHIVE=80*1024*1024
MAX_EXPANDED=512*1024*1024
MAX_MEMBERS=30000
_HOSTS={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}


def candidate():
    if platform.machine().lower() not in ('amd64','x86_64') or sys.platform not in PINS or sys.maxsize<=2**32:
        raise ValueError('unsupported runtime platform')
    if sys.platform=='linux' and platform.libc_ver()[0]!='glibc':
        raise ValueError('glibc runner required')
    target,sha=PINS[sys.platform]
    name=f'cpython-{VERSION}+{TAG}-{target}-install_only_stripped.tar.gz'
    return {'version':VERSION,'filename':name,'sha256':sha,'url':BASE+quote(name,safe='')}


def _url_ok(url):
    p=urlsplit(url)
    return p.scheme=='https' and p.hostname in _HOSTS and p.username is None and p.password is None and p.port in (None,443)


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not _url_ok(newurl):
            raise ValueError('unapproved redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def obtain(root):
    row=candidate()
    path=root/row['filename']
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),Redirect())
    h=hashlib.sha256()
    size=0
    deadline=time.monotonic()+180
    with opener.open(row['url'],timeout=20) as response, path.open('xb') as stream:
        if not _url_ok(response.geturl()):
            raise ValueError('unapproved download endpoint')
        while chunk:=response.read(1024*1024):
            size+=len(chunk)
            if size>MAX_ARCHIVE or time.monotonic()>deadline:
                raise ValueError('download budget exceeded')
            h.update(chunk)
            stream.write(chunk)
    if h.hexdigest()!=row['sha256']:
        raise ValueError('runtime archive digest mismatch')
    return path,row|{'archive_bytes':size}


def _name(raw):
    if type(raw) is not str or not raw or len(raw)>512 or '\\' in raw or ':' in raw or raw.startswith('/'):
        raise ValueError('unsafe archive name')
    parts=raw.rstrip('/').split('/')
    if not parts or parts[0]!='python' or len(parts)>32:
        raise ValueError('unexpected archive root')
    for part in parts:
        if (not part or part in ('.','..') or part.endswith((' ','.')) or
                any(ord(c)<32 or c in '<>"|?*' for c in part) or
                re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])',part.split('.')[0])):
            raise ValueError('unsafe archive member')
    return '/'.join(parts)


def _link(name,target,hard):
    if type(target) is not str or not target or target.startswith('/') or '\\' in target or ':' in target:
        raise ValueError('unsafe link')
    parts=[] if hard else name.split('/')[:-1]
    for p in target.split('/'):
        if p in ('','.'):
            continue
        if p=='..':
            if len(parts)<=1:
                raise ValueError('escaping link')
            parts.pop()
        else:
            parts.append(p)
    return _name('/'.join(parts))


def extract(archive,destination):
    """Trusted hash-verified archive only. No tar.extractall, no external links."""
    dest=Path(destination)
    if not dest.is_absolute() or dest!=dest.resolve() or not dest.is_dir() or any(dest.iterdir()):
        raise ValueError('empty canonical destination required')
    seen={}
    folded=set()
    links={}
    total=0
    with tarfile.open(archive,'r:gz') as tar:
        for member in tar:
            name=_name(member.name)
            key=name.casefold() if os.name=='nt' else name
            if key in folded or len(seen)>=MAX_MEMBERS:
                raise ValueError('duplicate or excessive members')
            folded.add(key)
            seen[name]='dir' if member.isdir() else 'file' if member.isfile() else 'link'
            path=dest/name
            # Deferred links are never traversed while extracting regular data.
            if member.isdir():
                path.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                total+=member.size
                if member.size<0 or total>MAX_EXPANDED:
                    raise ValueError('expanded size budget')
                path.parent.mkdir(parents=True,exist_ok=True)
                with tar.extractfile(member) as inp,path.open('xb') as out:
                    shutil.copyfileobj(inp,out,1024*1024)
                if os.name!='nt':
                    path.chmod(0o755 if member.mode&0o111 else 0o644)
            elif member.issym() or member.islnk():
                links[name]=_link(name,member.linkname,member.islnk())
            else:
                raise ValueError('unsupported archive member type')
    for name,target in links.items():
        chain={name}
        while target in links:
            if target in chain:
                raise ValueError('cyclic link')
            chain.add(target)
            target=links[target]
        if seen.get(target)!='file':
            raise ValueError('non-file link target')
        path=dest/name
        path.parent.mkdir(parents=True,exist_ok=True)
        source=dest/target
        total+=source.stat().st_size
        if total>MAX_EXPANDED:
            raise ValueError('expanded link budget')
        with source.open('rb') as inp,path.open('xb') as out:
            shutil.copyfileobj(inp,out,1024*1024)
        if os.name!='nt':
            path.chmod(source.stat().st_mode&0o777)
    return {'members':len(seen),'expanded_bytes':total,'materialized_links':len(links)}


def _run(exe,args,root):
    env={k:os.environ[k] for k in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','TEMP','TMP','TMPDIR') if k in os.environ}
    env['PATH']=str(Path(env['SYSTEMROOT'])/'System32') if os.name=='nt' else '/usr/bin:/bin'
    env['PIP_CONFIG_FILE']=os.devnull
    env['PIP_NO_INDEX']='1'
    env['PIP_DISABLE_PIP_VERSION_CHECK']='1'
    p=subprocess.run([str(exe),'-I',*args],cwd=root,env=env,stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
    if p.returncode:
        print(p.stderr.decode('utf-8','replace')[-3000:],file=sys.stderr)
        raise ValueError('runtime subprocess failed')
    return p.stdout


def drill(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit internal generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-runtime-') as tmp:
        root=Path(tmp).resolve()
        archive,row=obtain(root)
        dest=root/'private runtime'
        dest.mkdir()
        info=extract(archive,dest)
        exe=dest/'python'/('python.exe' if os.name=='nt' else 'bin/python3.12')
        if not exe.is_file():
            raise ValueError('expected runtime executable absent')
        probe=json.loads(_run(exe,['-S','-c',"import sys,json,ssl,sqlite3,venv; print(json.dumps(dict(version=sys.version.split()[0],prefix=sys.prefix,sqlite=sqlite3.sqlite_version,ssl=ssl.OPENSSL_VERSION)))"],root))
        if probe['version']!=VERSION or Path(probe['prefix']).resolve()!=dest/'python':
            raise ValueError('standalone runtime identity mismatch')
        # Fixed generated fixture only; real venv from downloaded Python, offline pip.
        from offline_wheel_drill import fixture_wheel,NAME,MODULE
        wheelhouse=root/'wheelhouse'
        wheelhouse.mkdir()
        name,data=fixture_wheel('1.0.0')
        (wheelhouse/name).write_bytes(data)
        req=root/'requirements.txt'
        req.write_text(f'{NAME}==1.0.0 --hash=sha256:{hashlib.sha256(data).hexdigest()}\n',encoding='ascii')
        env=root/'component env'
        _run(exe,['-m','venv','--copies',str(env)],root)
        child=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        _run(child,['-m','pip','--isolated','--disable-pip-version-check','--no-input','install',
                    '--no-index','--no-deps','--no-cache-dir','--only-binary=:all:',
                    '--require-hashes','--find-links',str(wheelhouse),'-r',str(req)],root)
        observed=json.loads(_run(child,['-c',f'import sys,json,{MODULE} as m; print(json.dumps(dict(version=m.VERSION,prefix=sys.prefix,base=sys.base_prefix)))'],root))
        if (observed['version']!='1.0.0' or Path(observed['prefix']).resolve()!=env
                or Path(observed['base']).resolve()!=dest/'python'):
            raise ValueError('component runtime binding failed')
        return {'status':'passed','scope':'pinned-standalone-python-generated-drill',
                'runtime':row,'extraction':info,'python':probe['version'],'sqlite':probe['sqlite'],
                'ssl':probe['ssl'],'component_install':True,'system_python_used_for_component':False,
                'system_path_modified':False,'production_install':False,'release_allowed':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-internal-generated-diagnostic',required=True,action='store_true')
    a=p.parse_args()
    print(json.dumps(drill(a.confirm_internal_generated_diagnostic),sort_keys=True))
