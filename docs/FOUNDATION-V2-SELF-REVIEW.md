# Foundation V2 self-review hardening
Parent: fbd9ec639a2149e90b35ce3be8fdd8a3ff2215e8 (#27). Single developer self-review, not independent audit.
Three fixes: reject duplicate/oversized/non-text persisted settings without replacement and isolate private defaults; explicit unknown-claim reconciliation by exact identity with evidence digest and transactional outcome history; supervised local model discovery with subprocess timeout and validation of bounded fixed worker output. Original raw discovery remains a worker-level API with socket inactivity timeout; use supervised entry for future integration, never call it synchronously from GUI. No actual AI inference, authorization, network other than synthetic loopback, or automatic task execution. The reconciliation caller must verify evidence and reviewer identity and absence of active worker; confirmed is a caller assertion, not authentication. No production UI, process-tree or hard spawn deadline guarantee, or actual provider identity binding.
Cloud Linux Python 3.13.5: 28/28 targeted unittest cases passed (10 new and 18 existing). Original test blob hashes verified against #27. New/modified blobs:
- settings_store.py: 5c2c2136103e4ba9cfdee6319ef12888166da1b5
- task_ledger.py: 1857c8b3d52ce8d9a51cbf3c5ebe39485ab2981f
- model_discovery.py: c8025c02bc2d604b7ea185310ced723900cca291
- tests/test_settings_hardening.py: 15cc2f36204cdef097eae5605d09824478dbdd24
- tests/test_reconciliation.py: ba994146f7f907b6a4d33d54084b2b6ec617fb96
- tests/test_supervised_discovery.py: 295c662606aabdb3334826cee76495b7347831ca
Existing tests: test_settings_store.py 9f05a75695df24967e0d0218d8136e16e1e5e2fb; test_task_ledger.py 75a891a3edd2871cd65457a4b9ec3ea13f58c6f3; test_model_discovery.py 19b0ddcc7b0a1980753e72820a06ed436dc8e745. Full-suite rerun not performed; direct GitHub DNS unavailable. Native Windows, actual restic/NAS/SSH/Ollama and production security not accepted. No main merge or release.
