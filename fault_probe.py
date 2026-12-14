"""Fixed synthetic worker probes only; not a general executor or sandbox."""
import subprocess
import sys

_FIXTURES = {"ok": "pass", "crash": "raise SystemExit(7)",
             "hang": "import time; time.sleep(60)",
             "noisy": "import sys; sys.stdout.write('x' * 1000000)"}


def probe(case, timeout=2.0):
    if type(case) is not str or case not in _FIXTURES:
        raise ValueError("unknown fixture")
    if type(timeout) not in (int, float) or not 0 < timeout <= 10:
        raise ValueError("invalid timeout")
    try:
        result = subprocess.run([sys.executable, "-I", "-S", "-c", _FIXTURES[case]],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return "timed-out"
    except OSError:
        return "unavailable"
    return "ok" if result.returncode == 0 else "failed"
