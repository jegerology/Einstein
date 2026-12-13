"""Pure opt-in login planning; no OS registration or service launch."""
_FIELDS = frozenset(("autostart", "tray", "background", "backup_checks", "update_checks"))


def login_plan(settings, *, safe_mode=False, already_running=False):
    if (type(settings) is not dict or set(settings) != _FIELDS
            or any(type(v) is not bool for v in settings.values())
            or type(safe_mode) is not bool or type(already_running) is not bool):
        raise ValueError("invalid startup policy")
    result = {"core": False, "tray": False, "background": False, "checks": [], "execute_allowed": False}
    if not settings["autostart"] or already_running:
        return result
    result["core"] = True
    result["tray"] = settings["tray"]
    if safe_mode or not settings["background"]:
        return result
    result["background"] = True
    result["checks"] = [name for name in ("backup_checks", "update_checks") if settings[name]]
    return result
