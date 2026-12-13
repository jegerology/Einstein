# Einstein
Local-first modular personal work infrastructure. Foundation V3 source-trial candidate, not an installable release. Core works independently of AI, networking, external tools and optional components. Host applications own their records.

## Explicit source trial (generated data only)
Python 3.11+ standard-library reference; desktop requires Tk. From this source directory, create a new empty private scratch directory, then:
- `python einstein_trial.py --directory <scratch> init --confirm-empty-private-directory`
- `python einstein_trial.py --directory <scratch> status`
- `python einstein_trial.py --directory <scratch> desktop` (optional Tk)
- `python foundation_cli.py doctor` (independent smoke probes)
- `python -m unittest discover -s tests -v`

No implicit initialization or migration. For older candidate state use the explicitly confirmed copy-only migration, not an in-place upgrade. See STATUS.md. Optional reviewed component registry can be supplied to desktop via --registry. No component launches or model calls occur at startup. The legacy protocol commands remain `python einstein.py capabilities`, `preview`, `update-plan`. Canonical optional ecosystem contract: contracts/ecosystem-v0.1.json.

This is not a portable EXE, installer, production service, security certification or permission to use real data. No background service, arbitrary plugin installation, cloud fallback or real host connection. See docs/ARCHITECTURE-V1.md.
