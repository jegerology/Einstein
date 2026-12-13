# Foundation V2 — integrated candidate
Parent #33 fixed commit 1465dd32a9fc706a763e73e0ba1743ad31a4a43b: [run 49071683631](https://github.com/jegerology/Einstein/actions/runs/49071683631) Linux 172/172, Windows 164 passed + 8 Linux-only skips. Linux real restic and adapter generated-data drills passed. Those results refer to the parent, not this new candidate. New full regression pending.

## Scope
- Core smoke, input/protocol boundaries, explicit settings and durable task history, startup/check planning.
- Host-owned snapshots, manifest validation, independent SQLite recovery, NAS destination and migration planning; optional local Linux restic reference adapter.
- Component metadata, evidence gates, content-addressed fixture store, CAS activation, fixture rollback, read-only component diagnostics.
- Optional app/SSH contract references, local Ollama discovery reference; no production service.
- Unified read-only workbench view. Newly initialized candidate workspace includes activation metadata. Existing candidate databases lacking that table are reported unavailable; no automatic migration. Registry is an explicitly supplied reviewed policy snapshot, not a trust authority. No implicit component enumeration, execution, setup or repair.
- Previous drafts #1–#33 preserved as provenance. Integrated branch is proposed directly against main, not a claim of release or independent reviewer approval.

## Still held
Production security and OS isolation, arbitrary plugins/dependency installation, authenticated IPC, real NAS/Windows restic, actual OS autostart, production local AI, GUI, packaged install, safe schema migration, distribution/license review. No user data. No paid runners. No main merge until review.
