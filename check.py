"""Offline checks for a small team-agent configuration."""

import json
import os
import re
import stat
import sys

MAX_BYTES = 1_048_576
MAX_ERRORS = 20
NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")
SENSITIVE = re.compile(r"password|passwd|secret|token|apikey|privatekey|credential")
LITERAL = re.compile(
    r"bearer\s+\S|-----begin [a-z ]{0,30}private key-----|"
    r"(?:password|passwd|secret|token|api[-_ ]?key)\s*[:=_-]\s*\S|"
    r"[a-f0-9]{24}|[a-z0-9_+/=-]{40}", re.ASCII | re.IGNORECASE
)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def reject_constant(_):
    raise ValueError


def inspect_tree(value, depth=0):
    """Scan even unrecognized branches. Check Unicode throughout the tree."""
    if depth > 32:
        raise ValueError
    suspect = False
    if isinstance(value, dict):
        for key, item in value.items():
            key.encode("utf-8")
            normalized = re.sub("[^a-z]", "", key.lower())
            suspect |= bool(SENSITIVE.search(normalized) or LITERAL.search(key))
            suspect |= inspect_tree(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            suspect |= inspect_tree(item, depth + 1)
    elif isinstance(value, str):
        suspect = bool(LITERAL.search(value))
        value.encode("utf-8")
    return suspect


def validate(data):
    errors = []

    def report(code, location):
        if len(errors) < MAX_ERRORS:
            errors.append(f"{code} {location}")
        elif len(errors) == MAX_ERRORS:
            errors.append("MORE_ERRORS")

    def fields(obj, location, required):
        if not isinstance(obj, dict):
            report("EXPECTED_OBJECT", location)
            return {}
        if any(key not in required for key in obj):
            report("UNKNOWN_FIELD", location)
        for key in required:
            if key not in obj:
                report("MISSING", f"{location}.{key}")
        return obj

    if inspect_tree(data):
        report("POSSIBLE_SECRET", "$")
    root = fields(data, "$", ("defaults", "departments", "agents"))
    if "defaults" in root:
        keys = ("read_only", "require_approval")
        defaults = fields(root["defaults"], "$.defaults", keys)
        for key in keys:
            if key in defaults and defaults[key] is not True:
                code = "UNSAFE_DEFAULT" if defaults[key] is False else "EXPECTED_BOOLEAN"
                report(code, f"$.defaults.{key}")

    departments = set()
    chats = set()
    for group, other in (("departments", "chat"), ("agents", "department")):
        if group not in root:
            continue
        rows = root[group]
        if not isinstance(rows, list) or not rows:
            report("EXPECTED_NONEMPTY_ARRAY", f"$.{group}")
            continue
        ids = departments if group == "departments" else set()
        for index, row in enumerate(rows):
            location = f"$.{group}[{index}]"
            row = fields(row, location, ("id", other))
            for key in ("id", other):
                if key not in row:
                    continue
                value = row[key]
                path = f"{location}.{key}"
                if not isinstance(value, str):
                    report("EXPECTED_STRING", path)
                elif key == "chat":
                    if not value.startswith("#") or not NAME.fullmatch(value[1:]):
                        report("INVALID_CHAT", path)
                    elif value in chats:
                        report("DUPLICATE_CHAT", path)
                    else:
                        chats.add(value)
                elif not NAME.fullmatch(value):
                    report("INVALID_ID", path)
                elif key == "id":
                    if value in ids:
                        report("DUPLICATE_ID", path)
                    ids.add(value)
                elif value not in departments:
                    report("UNKNOWN_DEPARTMENT", path)
    return errors


def read_file(path):
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise OSError
    # Nonblocking open keeps a named pipe from waiting for a writer on POSIX.
    flags = getattr(os, "O_NONBLOCK", 0)
    with open(path, "rb", opener=lambda name, mode: os.open(name, mode | flags)) as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError
        return f.read(MAX_BYTES + 1)


def main(args):
    if len(args) != 1 or args[0].startswith("-"):
        print("Usage: python3 check.py FILE", file=sys.stderr)
        return 2
    try:
        raw = read_file(args[0])
    except (OSError, ValueError, OverflowError):
        print("FILE_ERROR", file=sys.stderr)
        return 2
    if len(raw) > MAX_BYTES:
        print("TOO_LARGE", file=sys.stderr)
        return 1
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
        errors = validate(data)
    except (ValueError, RecursionError, OverflowError):
        print("INVALID_JSON", file=sys.stderr)
        return 1
    if errors:
        print(*errors, sep="\n", file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
