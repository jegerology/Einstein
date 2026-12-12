# E1E backup engine candidate: restic
Status: HOLD for executable integration; upstream documentation and top-level license reviewed, no binary installed in the current cloud test environment (command -v restic returned no path). No actual restic encryption, backup, restore or NAS exercise performed.

## Public evidence
- Official project: https://github.com/restic/restic
- Top-level BSD-2-Clause license: https://github.com/restic/restic/blob/master/LICENSE (preserve notices/disclaimer when distributing).
- Release artifacts: https://github.com/restic/restic/releases
- Stable CLI manual: https://restic.readthedocs.io/en/stable/manual_rest.html
- Repository preparation, local and SFTP: https://restic.readthedocs.io/en/latest/030_preparing_a_new_repo.html
The upstream project documents encrypted, deduplicated backups. Local and SFTP backends are relevant. A mounted SMB/NFS share is a candidate local-backend deployment, not a proven compatible network filesystem. No claim that any specific version/platform/transport or transitive license has passed admission. No paid service required for local or user-owned storage, excluding user's hardware/network costs.

## Acceptance sequence
1. Select and pin a specific stable artifact per platform. Independently verify provenance, release signatures/digest and public trust roots; review dependency/license/SBOM and retain notices. Avoid unreviewed auto-download. Record exact binary hash.
2. Cloud scratch only: approved binary and generated synthetic tree, private temp repository/password, distinct restore directory. Verify init, backup, second incremental snapshot, check with full data read, explicit snapshot restore and byte comparison. Verify wrong password, corruption, missing snapshot, denied target, interruption and no overwrite. Never log or export password. No pruning or deletion of user data.
3. Native Windows/Linux test with long/Unicode filenames and controlled NAS fixture: bind actual mount/server and repository identity, fail closed on offline/unmounted/identity mismatch, enforce exclusive destination and no fallback to local directory. Do not auto-init a repository after disconnect; use scoped credentials, read/append-only roles where supported, separate retention authorization.
4. Independent recovery without Einstein: verified engine, separately stored recovery credentials, portable repository inventory and restore guide. Compare recovered files and application consistency. Actual restore, not successful upload, is the acceptance gate.
5. Integrate adapter as optional process with bounded output, timeouts, status receipts, authorization and backup job locks. No mandatory engine in core startup. Schedule only after #13 consent and destination authorization.

Refs #4, #12, #14. No package, license change, real destination, network credential or paid service introduced.
