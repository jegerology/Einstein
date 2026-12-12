# Einstein
An optional coordination layer for research applications. The host owns its records. This branch supplies an offline contract reference, not a background service or installable release.

## Run
- `python einstein.py capabilities`: machine-readable v1 capabilities.
- `python einstein.py preview`: reads one UTF-8 JSON request on stdin and returns provenance, byte length and digest without echoing selected text. Format: `{"protocol":1,"source":{"library":"lib","item":"ITEM1","attachment":"ATT1","page":1},"text":"Synthetic excerpt"}`. Page is physical and one-based. Digest is an integrity aid, not authentication.
- `python einstein.py update-plan`: compares one installed component against local candidate metadata and locally supplied pinned repository/digest entries. It never downloads, stages, installs or applies anything. See `docs/ecosystem.md`.
- `python -m unittest discover -s tests -v`

The protocol fixture here is authoritative. Clients vendor an exact copy at a reviewed commit. Neither Einstein nor its client writes to the host database, starts an AI backend or calls GitHub in this revision.
