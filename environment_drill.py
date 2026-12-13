"""Generated-data-only Python environment isolation drill.

No pip, downloads, third-party code, persistent installs or arbitrary execution.
Virtual environments isolate ordinary dependencies, not malicious code.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

_MARKER = 'einstein_fixture_dependency'
_DISCOVER = "import json,sys,sysconfig; print(json.dumps({'prefix':sys.prefix,'purelib':sysconfig.get_path('purelib'),'base':sys.base_prefix}))"
_READ = "import einstein_fixture_dependency as m; print(m.VERSION)"


def _run(executable, args, cwd):
    env = {k: os.environ[k] for k in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','TEMP','TMP','TMPDIR') if k in os.environ}
    try:
        p = subprocess.run([str(executable), '-I', *args], cwd=cwd, env=env,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=45, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError('fixture-process-unavailable') from None
    if p.returncode != 0 or len(p.stdout) > 16384:
        raise ValueError('fixture-process-failed')
    return p.stdout


def _create(root, name, version):
    target = root / name
    _run(sys.executable, ['-m','venv','--without-pip','--copies',str(target)], root)
    interpreter = target / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not interpreter.is_file():
        raise ValueError('fixture-interpreter-missing')
    info = json.loads(_run(interpreter,['-c',_DISCOVER],root))
    prefix = Path(info['prefix']).resolve()
    site = Path(info['purelib']).resolve()
    if prefix != target.resolve() or Path(info['base']).resolve() == prefix or not site.is_relative_to(prefix):
        raise ValueError('fixture-environment-not-isolated')
    with (site / (_MARKER + '.py')).open('xb') as stream:
        stream.write(('VERSION = ' + repr(version) + '\n').encode('ascii'))
    return interpreter


def isolation_drill(*, confirmed=False):
    if confirmed is not True:
        raise ValueError('synthetic-confirmation-required')
    with tempfile.TemporaryDirectory(prefix='einstein-env-drill-') as tmp:
        root = Path(tmp).resolve()
        a = _create(root,'component-a','1.0.0')
        b = _create(root,'component-b','2.0.0')
        observed = [_run(p,['-c',_READ],root).decode('ascii').strip() for p in (a,b,a)]
        if observed != ['1.0.0','2.0.0','1.0.0']:
            raise ValueError('fixture-cross-contamination')
    return {'status':'passed','scope':'generated-venv-dependency-isolation',
            'observed':observed,'persistent_install':False,'security_sandbox':False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-synthetic-drill',action='store_true',required=True)
    a = p.parse_args(argv)
    try:
        print(json.dumps(isolation_drill(confirmed=a.confirm_synthetic_drill),sort_keys=True))
    except (ValueError,OSError,KeyError,TypeError):
        print(json.dumps({'status':'rejected'}))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
