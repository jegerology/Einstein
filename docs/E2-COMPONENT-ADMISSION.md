# E2 — free/open-source component admission and isolation
Policy candidate; no component approved or installed by this document.

## Admission gates
1. Need: prefer existing user-installed application launch or mature open-source implementation over new code. Justify added dependency; no mandatory paid service, account or internet.
2. Identity: exact upstream owner, canonical source, immutable revision, release artifact/platform, version and independently trusted digest/signature. No arbitrary executable, URL or command supplied by AI or an untrusted manifest.
3. Legal: SPDX license where applicable, source/notice and redistribution duties, transitive dependency SBOM, model/data licenses, patent or usage constraints. Review distribution separately from external invocation. No proprietary package redistribution by default.
4. Reproducibility: lock dependencies, verify artifacts, offline installation and uninstall test. Prefer OS-provided trusted utilities when appropriate; no global PATH/interpreter edits. Preserve user-controlled source/lock archive and export.
5. Health: test exact version on supported platform, including actual tool behavior, failures, cancellation, missing dependencies and resource limits. Metadata match is not health. Process/venv isolation is not a security sandbox.
6. Lifecycle: disabled by default until explicit approval. Stage and test separate version, atomically switch, pin running jobs, keep known-good trusted version, support revoke/rollback and independent recovery. Uninstall retains host data. Test core startup with missing, incompatible or crashing optional components.
7. Data: declared read/write/network scopes, least privilege, no private data to source/release channels. Separate backup/sync/archive; no live database copies. Independent authorization for each destination.
8. Exit: interchangeable typed adapter, documented replacement and migration, no dependence of core or unrelated modules on optional component; no silent download or cloud fallback.

## State machine
candidate -> evidence-collected -> independently-reviewed -> approved-for-specific-version/platform/use -> staged -> verified -> enabled.
Hold/reject/revoke independently from installation or health. Manifest claims cannot grant trust. Unknown evidence is HOLD. No broad approval for a project name. Separate install, enable, execution and data permissions. Revalidate after version/digest/scope/platform change.
 
## Initial candidate queue (not license or compatibility determinations)
- restic: backup/restore engine; actual encrypted synthetic restore, wrong key, missing/corrupt object, independent recovery required.
- OpenSSH: optional automation via user-authorized server profile; host identity and fixed reviewed dispatcher required. Existing user-installed terminals/file managers are optional external launchers only.
- uv or Pixi: isolated environment candidates; compare one minimal profile first; never change system runtime.
- SQLite/FTS5: local state/search candidate; host owns transactions; consistent snapshots.
- Ollama or llama.cpp: optional model backend; model weights separate license, local/remote distinction and no mandatory inference.
- rclone/Syncthing: later storage/sync candidates, not sole backup and never sync live host databases.
- TUF: update trust candidate; verify trusted roots, expiry/revocation/rollback policy.
- Slurm: existing scheduler adapter, not a replacement scheduler.

For each, create evidence record: identity, version, platform, license, obligations, SBOM/lock, trusted provenance, smoke/negative tests, permissions, offline/recovery/exit plan, reviewer, decision and limitations. No downloads, paid services or source code imported in this slice. This queue is a design proposal, not verified upstream status.
