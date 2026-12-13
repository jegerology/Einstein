"""Minimal independent foundation CLI; no optional imports or automatic actions."""
import argparse
import json


PROBES = {
    "python": "import json; assert json.loads('{\"v\":1}') == {'v':1}",
    "sqlite": "import sqlite3; db=sqlite3.connect(':memory:'); assert db.execute('SELECT 1').fetchone()==(1,); db.close()",
}


def status():
    return {"schema": 1, "stage": "foundation-reference", "core": "available",
            "automatic_actions": False, "production_ready": False}


def doctor():
    import subprocess
    import sys
    results = {}
    for name, code in PROBES.items():
        try:
            run = subprocess.run([sys.executable, "-I", "-S", "-c", code],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, timeout=5, check=False)
            results[name] = "passed" if run.returncode == 0 else "failed"
        except subprocess.TimeoutExpired:
            results[name] = "timed-out"
        except OSError:
            results[name] = "unavailable"
    return {**status(), "probes": results, "scope": "stdlib-smoke-only"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("status", "doctor"))
    args = parser.parse_args(argv)
    result = status() if args.operation == "status" else doctor()
    print(json.dumps(result, sort_keys=True))
    return 0 if all(v == "passed" for v in result.get("probes", {}).values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
