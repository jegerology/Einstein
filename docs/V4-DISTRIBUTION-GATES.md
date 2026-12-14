# V4 distribution acceptance gates
This is a checklist, not an approval. A green synthetic diagnostic is not release authorization.

1. Owner confirms Einstein source license and intended distribution; collect complete third-party notices and review obligations for Python, Tcl/Tk, PyInstaller bootloader, MSVC runtime and every bundled dependency. Record provenance and security status for native DLLs and interpreter, including embedded versions.
2. Build exact reviewed commit and toolchain in free runner; retain archive hash, member manifest, actual executable archive in approved controlled storage. Do not publish unreviewed binary in public CI. Independent byte-for-byte audit of that retained artifact, not just the manifest.
3. Test fresh Windows system without Python installed, normal double-click/explicit workspace selection, no unexpected network activity, safe error logs, no administrator requirement, rollback/recovery, appearance/navigation and fault isolation. Current CI removes Python from PATH; that is not a clean-machine proof.
4. Review actual login registration and removal separately; isolated HKCU drill is not sign-in proof. Frozen launcher supports only explicit inventory worker, no generic Python interpreter or inference subprocess.
5. Owner accepts generated-data preview scope and notices, then approve publication; no actual user data, credentials or paid runners. No main merge or release claimed by this candidate.
