"""Canonical registry projection; does not authenticate or execute a capability."""
import json
from pathlib import Path
from app_handshake import negotiate

_CONTRACT = json.loads((Path(__file__).parent / "contracts" / "ecosystem-v0.1.json").read_text(encoding="utf-8"))


def review_offer(offer, supported):
    result = negotiate(offer, supported)
    candidates = []
    if result["status"] == "review-required" and result["protocol"] in _CONTRACT["offer_protocols"]:
        for cap in result["declared_capabilities"]:
            entry = _CONTRACT["capabilities"].get(cap)
            if entry and offer["app_id"] in entry["providers"]:
                candidates.append(cap)
    return {**result, "candidate_capabilities": candidates}
