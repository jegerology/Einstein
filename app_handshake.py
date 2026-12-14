"""Optional application capability negotiation, not authentication or registration."""
import re

_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_CAP = re.compile(r"[a-z][a-z0-9_-]{0,31}\.[a-z][a-z0-9_-]{0,31}")


def negotiate(offer, supported):
    if (type(supported) is not frozenset or not supported
            or any(type(v) is not int or not 1 <= v <= 65535 for v in supported)):
        raise ValueError("invalid local policy")
    result = {"status": "invalid", "protocol": None, "declared_capabilities": [], "execute_allowed": False}
    if (type(offer) is not dict or set(offer) != {"app_id", "protocols", "capabilities"}
            or type(offer["app_id"]) is not str or not _ID.fullmatch(offer["app_id"])):
        return result
    protocols, caps = offer["protocols"], offer["capabilities"]
    if (type(protocols) is not list or not 1 <= len(protocols) <= 32
            or any(type(v) is not int or not 1 <= v <= 65535 for v in protocols)
            or len(set(protocols)) != len(protocols)
            or type(caps) is not list or len(caps) > 128
            or any(type(v) is not str or not _CAP.fullmatch(v) for v in caps)
            or len(set(caps)) != len(caps)):
        return result
    common = supported.intersection(protocols)
    if not common:
        return {**result, "status": "incompatible"}
    return {**result, "status": "review-required", "protocol": max(common), "declared_capabilities": sorted(caps)}
