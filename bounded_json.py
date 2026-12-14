"""Independent strict JSON input boundary; no I/O or optional dependencies."""
import json
import math

MAX_BYTES = 131072
MAX_DEPTH = 32
MAX_NODES = 8192


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _integer(token):
    if len(token.lstrip("-")) > 19:
        raise ValueError("integer limit")
    value = int(token)
    if not -2**63 <= value < 2**63:
        raise ValueError("integer limit")
    return value


def _float(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("nonfinite number")
    return value


def _constant(_):
    raise ValueError("nonfinite number")


def parse_request(raw):
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        raise ValueError("rejected input")
    try:
        root = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_unique,
                          parse_int=_integer, parse_float=_float, parse_constant=_constant)
        if type(root) not in (dict, list):
            raise ValueError("invalid root")
        stack, count = [(root, 1)], 0
        while stack:
            node, depth = stack.pop()
            count += 1
            if count > MAX_NODES or depth > MAX_DEPTH:
                raise ValueError("structure limit")
            if type(node) is dict:
                stack.extend((child, depth + 1) for pair in node.items() for child in pair)
            elif type(node) is list:
                stack.extend((child, depth + 1) for child in node)
            elif type(node) is str:
                node.encode("utf-8", errors="strict")
        return root
    except (ValueError, RecursionError, OverflowError):
        raise ValueError("rejected input") from None
