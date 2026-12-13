# Foundation V4 — unified candidate
Parents and independently verified source:
- #55 (3c0ea69b5722005d66e8502f323a0efae5752a72), run 49088863324: Linux 256/256, Windows 248 passed +8 skipped; actual native navigation, appearance, settings, model inventory, SQLite export, startup preferences, isolated HKCU drill. Actual Windows Run key untouched.
- #56 (3592e14903de60ddc282c71ddf4c03b902672753), run 49088793783: Linux 252/252, Windows 244 passed +8 skipped. Real Windows frozen onedir build, 947 files / 27,056,468 bytes, extracted directory init/status and native navigation/preferences passed. Evidence only retained. No distributed EXE.
- #47 (31abedd6aef2314fecc9edad8d9d55a7214f2992), run 49076872010: Linux 249/249, Windows 241 passed +8 skipped; actual hash-locked offline installs and tamper rejection in generated independent venvs.
- #44 canonical ecosystem registry unchanged. Linux real local restic drills passed; Linux native Tk was skipped.

This branch combines the above, adds fixed frozen model-inventory worker route (read-only, no inference or arbitrary command), actual diagnostic ZIP extraction and per-file verification, expanded frozen native smokes and updated source archive allowlist. New integrated CI required before any acceptance claim.

## Remaining gates
Source license choice and third-party notice obligations, Python/Tcl/Tk/native DLL provenance and advisory review, durable controlled retention of the actual binary, independent review, actual user's OS login, authenticated ecosystem IPC, actual model inference, full backup/NAS, plugin lifecycle and sandbox, real-world data, Linux GUI. No automatic installation, cloud fallback, production service, paid runner or main merge. The current source trial and binary diagnostic are generated-data-only.
