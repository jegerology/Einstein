# Ecosystem boundaries and update sequence

| Owner | Responsibility | On failure |
| --- | --- | --- |
| WJ / Zotero / calculation host | Own data, permissions, native lifecycle and accepted writes | Continues without Einstein |
| Einstein | Versioned exchange and optional coordination; no host database ownership | Fail closed; retain only host-owned work |
| Zotero extension | An explicit user-selected excerpt and source provenance | Original items and notes stay unchanged |

## Local preview
v1 uses a standalone stdin/stdout fixture to exercise Python and JS together. The client records host identifiers and physical page, not local paths or credentials. No network, raw-content logging, or implicit transfer. This fixture is not authenticated IPC. A future transport must use an authenticated local channel, approved per-object action, size budgets, replay protection and revocation; only then can preview and explicit submission be wired to a host.

## Component-by-component updates
1. Discovery (future): explicitly configured release owner/repo and channel; GitHub is for source, releases and review, never a destination for a work directory, models, logs containing content, or private attachments. Verify provenance from a separately trusted source; a checksum in the same release as a ZIP is not authentication.
2. Plan (implemented, metadata only): stdin fields are `installed`, `candidates`, `pins`. The installed object's fields are `id/version/host_api/platform`; candidates add `repository/sha256`. The trusted local pins map `id/platform/version` to `{repository, sha256}`. Exact stable-version policy, pin, host API and platform must match. Prereleases are intentionally out of scope for this initial planner. Planning has no effect on an active component.
3. Apply (not implemented): after explicit authorization, stage a single compatible component in an isolated directory, verify signed/expiring metadata and the artifact against trusted roots, run its real self-test, then atomically activate. Preserve old version and keep in-flight work pinned; roll back activation without erasing research outputs. Never upgrade the system interpreter, inject code into an existing host or silently migrate a workspace. Revoke compromised versions; enforce rollback policy independently of version preference.
4. Management (not implemented): manual and AI-assisted actions use the same typed, audited API. AI may summarize incompatibilities and propose a plan, never approve privileges, invoke a shell, request credentials, upload data, push/merge or apply an update. A future GitHub connector for repository maintenance should be logically separate from the local runtime, propose isolated branches/PRs, and use least-privilege authorization.

Still needs native host smoke tests, package verification, crash-safe rollback, plugin isolation, signing/attestation and a threat review before enabling any action.
