"""Restricted frozen diagnostic entry; no arbitrary worker execution."""
import json
import re
import sys


def main():
    args=sys.argv[1:]
    if args and args[0]=='--internal-model-inventory':
        if len(args)!=2 or not re.fullmatch(r'[0-9]{1,5}',args[1]) or not 1<=int(args[1])<=65535:
            return 2
        from model_inventory import _probe
        print(json.dumps(_probe(int(args[1])),sort_keys=True))
        return 0
    if args and args[0]=='--internal-local-inference':
        from local_ai import worker_main
        return worker_main(args[1:])
    if getattr(sys,'frozen',False):
        sys._einstein_inventory_worker=True
        sys._einstein_inference_worker=True
    if args and args[0]=='--internal-maintenance-worker':
        from maintenance_worker import main as worker
        return worker(args[1:])
    if not args:
        from workspace_launcher import choose_workspace
        return choose_workspace()
    if len(args)==2 and args[0]=='--confirm-generated-native-smoke':
        from desktop_smoke import smoke
        from preferences_smoke import smoke as preferences
        from model_inventory_smoke import smoke as models
        from backup_smoke import smoke as backup
        from startup_ui_smoke import smoke as startup
        from workspace_launcher_smoke import smoke as picker
        from runtime_ui_smoke import smoke as runtime
        from maintenance_worker_drill import drill as worker_drill
        from personal_task_ui_smoke import smoke as personal
        from ai_dialog_smoke import smoke as ai
        from conversation_ui_smoke import smoke as conversation
        from local_search_ui_smoke import smoke as search
        from text_index_ui_smoke import smoke as text_index
        from workspace_copy_ui_smoke import smoke as copy
        from knowledge_ai_ui_smoke import smoke as knowledge
        from ecosystem_discovery_ui_smoke import smoke as ecosystem
        from pdf_index_ui_smoke import real_smoke as pdf_index
        checks={'pdf_index':pdf_index,'knowledge':knowledge,'ecosystem':ecosystem,'copy':copy,'search':search,'text_index':text_index,'conversation':conversation,'ai':ai,'personal':personal,'worker':worker_drill,'runtime':runtime,'picker':picker,'desktop':smoke,'preferences':preferences,
                'models':models,'backup':backup,'startup':startup}
        if args[1] not in checks:
            return 2
        print(json.dumps(checks[args[1]](confirmed=True),sort_keys=True))
        return 0
    from einstein_trial import main as trial
    return trial(args)


if __name__=='__main__':
    raise SystemExit(main())
