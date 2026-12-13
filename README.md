# Einstein
Local-first modular personal work infrastructure. Foundation V2 integrated candidate; not an installable release. Core is independent of AI, networking, external tools and optional components. Host applications own their records.

## Try on generated data only
Python 3.11+ standard-library reference (tested runner versions in Actions logs).
- `python foundation_cli.py status` or `python foundation_cli.py doctor`: independent core status and bounded smoke probes.
- Create a new empty private scratch directory, then `python workspace_admin.py --directory <scratch> init --confirm-private-directory`.
- `python workbench_status.py --directory <scratch>`: read-only settings and recent task overview; optionally pass a reviewed component registry JSON via stdin with `--components`.
- `python workspace_admin.py --directory <scratch> set-preferences --revision 0 --theme dark`: explicit revision-guarded settings edit.
- `python -m unittest discover -s tests -v`: synthetic regression suite.
- Existing protocol commands: `python einstein.py capabilities`, `preview`, `update-plan`. See docs/ecosystem.md.
- Independent recovery: see docs/FOUNDATION-V2-ASSEMBLY.md and recovery_cli.py --help.

No background service, automatic execution, arbitrary plugin installation, cloud fallback or real host connection. See STATUS.md for acceptance boundaries and docs/ARCHITECTURE-V1.md for architectural constraints.
