# Einstein
Local-first modular personal work infrastructure. Foundation V4 unified trial candidate, not a licensed or authorized binary release. Host applications own their records. Core does not require AI or optional services.

## Source trial (generated data only)
Python 3.11+ with Tk for the optional UI. Double-click trial.cmd on Windows or run `python einstein_trial.py --choose-workspace` to select an existing empty private scratch directory and explicitly initialize it. The frozen diagnostic opens the picker without arguments. Create a separate empty private scratch directory, then:
- `python einstein_trial.py --directory <scratch> init --confirm-empty-private-directory`
- `python einstein_trial.py --directory <scratch> status`
- `python einstein_trial.py --directory <scratch> desktop`

The seven-page UI includes explicit local model detection (loopback, names/digests only), plaintext SQLite snapshot export and startup preference editing. No automatic service launch, network upload, background execution, or OS startup registration. Do not use real data. Recovery remains independent CLI. See STATUS.md and docs/ARCHITECTURE-V1.md. 

The optional source-trial ZIP is generated from a fixed allowlist. The internal frozen diagnostic uses pinned Windows build dependencies; no public executable is published. Source license selection, actual runtime provenance and distribution review are still required. Historical documents describe their earlier fixed candidates, not the latest unified test results.
