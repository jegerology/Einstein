"""Pure UTC recurring check planner; never starts a task or grants permission."""
_MAX = 2**63 - 1
_KINDS = frozenset(("backup-check", "update-check"))


def _integer(value):
    return type(value) is int and 0 <= value <= _MAX


def next_check(policy, *, now, last_claimed=None, active=False, safe_mode=False):
    """Fixed UTC seconds since anchor, coalescing missed slots into latest slot.

    last_claimed is an observed durable ledger value, not a lock. Caller must
    atomically claim and reauthorize an intent; this function does neither.
    """
    if (type(policy) is not dict or set(policy) != {"kind", "enabled", "anchor", "interval"}
            or type(policy["kind"]) is not str or policy["kind"] not in _KINDS
            or type(policy["enabled"]) is not bool or not _integer(policy["anchor"])
            or type(policy["interval"]) is not int or not 60 <= policy["interval"] <= 366*86400
            or not _integer(now) or type(active) is not bool or type(safe_mode) is not bool
            or (last_claimed is not None and not _integer(last_claimed))):
        raise ValueError("invalid schedule")
    anchor, interval = policy["anchor"], policy["interval"]
    if last_claimed is not None and (last_claimed < anchor or (last_claimed-anchor) % interval):
        raise ValueError("invalid claimed slot")
    result = {"status": "not-due", "slot": None, "execute_allowed": False}
    if not policy["enabled"] or safe_mode:
        return {**result, "status": "disabled"}
    if active:
        return {**result, "status": "busy"}
    if last_claimed is not None and last_claimed > now:
        return {**result, "status": "clock-regressed"}
    if now < anchor:
        return result
    slot = anchor + ((now-anchor)//interval)*interval
    if last_claimed is not None and slot <= last_claimed:
        return result
    return {**result, "status": "review-required", "slot": slot}
