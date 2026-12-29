#!/usr/bin/env python3
"""Offline regression detector for npm v2/v3 optional platform lock entries."""
import argparse
import json
import os
import re
import stat
import sys

MAX_BYTES = 64 * 1024 * 1024
VERSION = "0.1.0"
NAME = re.compile(r"(?:@[^/\\\s]+/)?[^/@\\\s]+\Z")
PLATFORM_KEYS = ("os", "cpu", "libc")


class LockError(ValueError):
    """Unsupported or invalid lockfile input."""


def reject_duplicate_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise LockError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def reject_nonstandard_constant(value):
    raise LockError(f"nonstandard JSON constant: {value}")


def parse_lock(raw):
    try:
        lock = json.loads(raw, object_pairs_hook=reject_duplicate_keys,
                          parse_constant=reject_nonstandard_constant)
    except (ValueError, RecursionError) as exc:
        raise LockError(f"invalid JSON: {exc}") from exc
    if not isinstance(lock, dict) or type(lock.get("lockfileVersion")) is not int or lock["lockfileVersion"] not in (2, 3):
        raise LockError("expected npm lockfileVersion 2 or 3")
    packages = lock.get("packages")
    if not isinstance(packages, dict) or "" not in packages:
        raise LockError("expected packages object with root entry")
    for path, package in packages.items():
        if not isinstance(package, dict):
            raise LockError(f"non-object package at {path!r}")
        if "version" in package and not isinstance(package["version"], str):
            raise LockError(f"non-string version at {path!r}")
        edges = package.get("optionalDependencies", {})
        if not isinstance(edges, dict) or any(
            not isinstance(spec, str) or not spec.strip() or not NAME.fullmatch(name)
            or name in (".", "..", "node_modules") or name.split("/")[-1] in (".", "..", "node_modules")
            for name, spec in edges.items()
        ):
            raise LockError(f"invalid optionalDependencies at {path!r}")
        for key in PLATFORM_KEYS:
            if key in package and (not isinstance(package[key], list) or
                                   any(not isinstance(v, str) or not v.strip() for v in package[key])):
                raise LockError(f"invalid {key} list at {path!r}")
    return packages


def load_lock(path):
    """Require a bounded regular file; don't block reading pipes or devices."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise LockError("expected regular file")
        if info.st_size > MAX_BYTES:
            raise LockError("lockfile exceeds 64 MiB limit")
        data = handle.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise LockError("lockfile exceeds 64 MiB limit")
    return parse_lock(data.decode("utf-8-sig"))


def is_standard_owner(path):
    """Conservative physical npm node_modules paths, not workspace/link owners."""
    if not path:
        return True
    parts = path.split("/")
    i = 0
    while i < len(parts):
        if parts[i] != "node_modules" or i + 1 >= len(parts):
            return False
        i += 1
        if parts[i].startswith("@"):
            if i + 1 >= len(parts):
                return False
            name = "/".join(parts[i:i + 2])
            i += 2
        else:
            name = parts[i]
            i += 1
        if (not NAME.fullmatch(name) or name.split("/")[-1] in
                (".", "..", "node_modules")):
            return False
    return True


def resolve(packages, owner, name):
    """Nearest physical optional package; don't fall through a shadowing entry."""
    current = owner
    while True:
        candidate = (current + "/" if current else "") + "node_modules/" + name
        if candidate in packages:
            return candidate
        if not current:
            return None
        marker = current.rfind("/node_modules/")
        current = current[:marker] if marker != -1 else ""


def is_versioned(package):
    return bool(package.get("version", "").strip())


def is_special(package):
    return package.get("link") is True or package.get("inBundle") is True


def compare(baseline, candidate):
    findings = []
    for owner in sorted(baseline):
        if not is_standard_owner(owner) or owner not in candidate:
            continue
        old, new = baseline[owner], candidate[owner]
        if is_special(old) or is_special(new):
            continue
        if owner and (not is_versioned(old) or old.get("version") != new.get("version")):
            continue
        for name, spec in sorted(old.get("optionalDependencies", {}).items()):
            if new.get("optionalDependencies", {}).get(name) != spec:
                continue
            original_path = resolve(baseline, owner, name)
            if original_path is None:
                continue
            original = baseline[original_path]
            restrictions = {key: original[key] for key in PLATFORM_KEYS if original.get(key)}
            if not restrictions or not is_versioned(original) or is_special(original):
                continue
            new_path = resolve(candidate, owner, name)
            if new_path is None:
                kind = "missing"
            elif is_versioned(candidate[new_path]) or is_special(candidate[new_path]):
                continue
            else:
                kind = "versionless"
            findings.append({
                "kind": kind, "owner_path": owner, "dependency": name,
                "spec": spec, "baseline_path": original_path,
                "baseline_version": original["version"], "platform": restrictions,
                "candidate_path": new_path,
            })
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", help="Known-good npm lockfile")
    parser.add_argument("candidate", help="Proposed npm lockfile")
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    try:
        baseline = load_lock(args.baseline)
        candidate = load_lock(args.candidate)
    except (LockError, OSError, UnicodeError) as exc:
        print(f"LockVariantGuard: {exc}", file=sys.stderr)
        return 2
    findings = compare(baseline, candidate)
    if args.json:
        print(json.dumps({"schema_version": 1, "findings": findings}, ensure_ascii=True,
                         sort_keys=True, indent=2))
    elif findings:
        for item in findings:
            owner = item["owner_path"] or "<root>"
            print(f'{item["kind"]}: {ascii(item["dependency"])} for {ascii(owner)}; '
                  f'baseline version {ascii(item["baseline_version"])} '
                  f'platform {json.dumps(item["platform"], sort_keys=True, ensure_ascii=True)}')
        print(f"{len(findings)} unchanged optional dependency edge(s) lost a versioned platform variant.")
    else:
        print("No supported optional platform regressions found (not a completeness guarantee).")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
