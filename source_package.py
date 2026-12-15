"""Build and verify a source-only CI trial archive from a fixed allowlist.

Not a standalone EXE, installer or authorized release. Trusted checked-out
source and private scratch paths required. No dependency download or user files.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

FILES=tuple(sorted("""
README.md STATUS.md activation_state.py ai_dispatch.py ai_queue.py app_handshake.py
bounded_json.py check_coordinator.py component_evidence.py component_preflight.py
component_status.py component_store.py contracts/capabilities-v1.json
contracts/ecosystem-v0.1.json desktop_appearance.py desktop_language.py
desktop_smoke.py desktop_view.py ecosystem_contract.py einstein.py einstein_trial.py
environment_drill.py fault_probe.py foundation_cli.py instance_guard.py local_ai.py
migration_plan.py model_discovery.py nas_preflight.py preferences_dialog.py
preferences_smoke.py recovery_cli.py restic_adapter.py schedule_plan.py settings_store.py
snapshot_manifest.py sqlite_recovery.py ssh_profile.py startup_control.py startup_policy.py
task_ledger.py workbench_status.py workspace_admin.py workspace_migration.py
docs/ARCHITECTURE-V1.md docs/ECOSYSTEM-CONTRACT-V0.1.md
docs/RESTIC-LOCAL-ADAPTER.md docs/MIGRATION-ENVIRONMENT.md
TRIAL-WINDOWS.txt trial.cmd
windows_build_evidence.py pdf_parser_store.py pdf_parser_drill.py pdf_text_worker.py docs/PDF-INDEX-UI.md pdf_index_ui_smoke.py docs/PDF-PARSER-DIAGNOSTIC.md docs/PDF-PARSER-STORE.md docs/PDF-INDEX-DIAGNOSTIC.md
knowledge_ai.py knowledge_ai_dialog.py knowledge_ai_ui_smoke.py docs/KNOWLEDGE-AI.md docs/KNOWLEDGE-AI-UI.md
ecosystem_discovery.py ecosystem_discovery_dialog.py ecosystem_discovery_ui_smoke.py docs/ECOSYSTEM-DISCOVERY.md
docs/V7-INTEGRATED.md
xlsx_text.py xlsx_fixture.py docs/XLSX-INDEX.md
docx_text.py docs/DOCX-TEXT.md docs/DOCX-INDEX.md
text_index.py text_index_dialog.py text_index_ui_smoke.py docs/TEXT-INDEX.md docs/TEXT-INDEX-UI.md
local_file_search.py local_search_dialog.py local_search_ui_smoke.py docs/LOCAL-FILE-SEARCH.md
docs/V6-INTEGRATED.md
current_workspace_copy.py workspace_copy_dialog.py workspace_copy_ui_smoke.py docs/CURRENT-WORKSPACE-COPY.md docs/WORKSPACE-COPY-UI.md
history_budget.py docs/HISTORY-BUDGET.md
conversation_history.py conversation_send.py conversation_dialog.py conversation_ui_smoke.py docs/CONVERSATION-HISTORY.md docs/CONVERSATION-UI.md
ai_dialog.py ai_dialog_smoke.py docs/AI-DIALOG.md
personal_tasks.py personal_task_dialog.py personal_task_ui_smoke.py docs/PERSONAL-TASKS.md docs/PERSONAL-TASK-UI.md
maintenance_schedule.py docs/V5-INTEGRATED.md docs/BACKGROUND-CONSENT.md
maintenance_worker.py maintenance_worker_drill.py docs/MAINTENANCE-WORKER.md
runtime_policy.py docs/RUNTIME-POLICY.md docs/RUNTIME-SCHEDULING-UI.md
runtime_dialog.py runtime_ui_smoke.py runtime_bootstrap.py runtime_cache.py installed_runtime.py
 dependency_policy.py managed_fixture_env.py maintenance_contract.py contracts/maintenance-v1-draft.json
 docs/RUNTIME-UI.md docs/RUNTIME-BOOTSTRAP.md docs/RUNTIME-CACHE.md docs/INSTALLED-RUNTIME.md
 docs/MANAGED-DEPENDENCIES.md docs/INDEPENDENT-MAINTENANCE.md workspace_launcher.py workspace_launcher_smoke.py docs/WORKSPACE-LAUNCHER.md
backup_dialog.py backup_smoke.py model_inventory.py model_inventory_smoke.py
startup_dialog.py startup_ui_smoke.py environment_lock.py offline_wheel_drill.py
windows_login.py windows_login_drill.py docs/BACKUP-UI.md docs/MODEL-INVENTORY.md
docs/DESKTOP-NAVIGATION.md docs/WINDOWS-LOGIN.md docs/ENVIRONMENT-LOCK.md docs/OFFLINE-WHEEL-DRILL.md
""".split()))
MANIFEST='SOURCE-MANIFEST.json'
MAX_FILE=1024*1024
MAX_TOTAL=16*1024*1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _read(root,name):
    path=root/name
    if path.resolve()!=path or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('unsafe source path')
    with path.open('rb') as stream:
        data=stream.read(MAX_FILE+1)
    if len(data)>MAX_FILE:
        raise ValueError('file budget exceeded')
    return data


def _info(name):
    info=zipfile.ZipInfo(name,date_time=(2020,1,1,0,0,0))
    info.create_system=3
    info.external_attr=(stat.S_IFREG|0o644)<<16
    info.compress_type=zipfile.ZIP_STORED
    return info


def build(source,output,commit):
    if type(commit) is not str or not re.fullmatch(r'[a-f0-9]{40}',commit):
        raise ValueError('invalid source identity')
    source=Path(source).resolve()
    output=Path(output)
    if not output.parent.is_dir():
        raise ValueError('existing output directory required')
    contents={name:_read(source,name) for name in FILES}
    if sum(map(len,contents.values()))>MAX_TOTAL:
        raise ValueError('archive budget exceeded')
    manifest={'schema':1,'scope':'source-only-trial','commit':commit,
              'files':{k:{'sha256':digest(v),'size':len(v)} for k,v in contents.items()},
              'bundled_runtime':False,'release_authorized':False}
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.trial-build-') as temp:
        staged=Path(temp)/'trial.zip'
        with zipfile.ZipFile(staged,'x') as z:
            for name,data in contents.items():
                z.writestr(_info(name),data)
            z.writestr(_info(MANIFEST),json.dumps(manifest,sort_keys=True,separators=(',',':')).encode('ascii'))
        verify(staged,commit)
        os.link(staged,output)
    return digest(output.read_bytes())


def verify(archive,commit):
    if Path(archive).stat().st_size>MAX_TOTAL+MAX_FILE:
        raise ValueError('archive budget exceeded')
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)!=len(FILES)+1 or set(z.namelist())!=set(FILES)|{MANIFEST}:
            raise ValueError('unexpected archive entries')
        if any(i.file_size>MAX_FILE or i.compress_type!=zipfile.ZIP_STORED
               or stat.S_IFMT(i.external_attr>>16)!=stat.S_IFREG for i in infos):
            raise ValueError('unexpected archive metadata')
        if sum(i.file_size for i in infos)>MAX_TOTAL+MAX_FILE:
            raise ValueError('archive contents budget exceeded')
        m=json.loads(z.read(MANIFEST))
        if (type(m) is not dict or set(m)!={'schema','scope','commit','files','bundled_runtime','release_authorized'}
                or m['schema']!=1 or m['scope']!='source-only-trial' or m['commit']!=commit
                or m['bundled_runtime'] is not False or m['release_authorized'] is not False
                or type(m['files']) is not dict or set(m['files'])!=set(FILES)):
            raise ValueError('manifest mismatch')
        for name in FILES:
            data=z.read(name)
            if m['files'][name]!={'size':len(data),'sha256':digest(data)}:
                raise ValueError('file integrity mismatch')
        return m


def smoke(archive,commit,*,gui=False):
    verify(archive,commit)
    with tempfile.TemporaryDirectory(prefix='einstein-archive-smoke-') as tmp:
        base=Path(tmp).resolve()
        extracted=base/'source with spaces'
        extracted.mkdir()
        with zipfile.ZipFile(archive) as z:
            for name in (*FILES,MANIFEST):
                dest=extracted/name
                dest.parent.mkdir(parents=True,exist_ok=True)
                with dest.open('xb') as out:
                    out.write(z.read(name))
        workspace=base/'workspace with spaces'
        workspace.mkdir()
        def call(script,*args):
            p=subprocess.run([sys.executable,str(extracted/script),*args],cwd=base,
                             stdin=subprocess.DEVNULL,capture_output=True,timeout=45)
            if p.returncode:
                raise RuntimeError('extracted trial execution failed')
            return json.loads(p.stdout)
        args=('--directory',str(workspace))
        if call('einstein_trial.py',*args,'status')['workspace']['settings']['status']!='unavailable':
            raise RuntimeError('initial status mismatch')
        if list(workspace.iterdir()):
            raise RuntimeError('implicit initialization')
        if call('einstein_trial.py',*args,'init','--confirm-empty-private-directory')['status']!='initialized':
            raise RuntimeError('initialization failed')
        if call('einstein_trial.py',*args,'status')['workspace']['settings']['status']!='available':
            raise RuntimeError('trial status mismatch')
        if gui:
            for script in ('desktop_smoke.py','preferences_smoke.py','model_inventory_smoke.py','backup_smoke.py','startup_ui_smoke.py','workspace_launcher_smoke.py','runtime_ui_smoke.py','personal_task_ui_smoke.py','ai_dialog_smoke.py','conversation_ui_smoke.py','local_search_ui_smoke.py','text_index_ui_smoke.py','workspace_copy_ui_smoke.py','knowledge_ai_ui_smoke.py','ecosystem_discovery_ui_smoke.py','pdf_index_ui_smoke.py'):
                if call(script,'--confirm-synthetic-smoke')['status']!='passed':
                    raise RuntimeError('extracted GUI failed')
    return {'status':'passed','scope':'extracted-source-trial','native_gui':gui}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True)
    p.add_argument('--output',required=True)
    p.add_argument('--commit',required=True)
    p.add_argument('--gui',action='store_true')
    p.add_argument('--confirm-generated-trial',required=True,action='store_true')
    a=p.parse_args()
    sha=build(a.source,a.output,a.commit)
    result=smoke(a.output,a.commit,gui=a.gui)
    print(json.dumps(result|{'archive_sha256':sha,'commit':a.commit},sort_keys=True))


if __name__=='__main__':
    main()
