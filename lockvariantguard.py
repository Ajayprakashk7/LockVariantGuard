#!/usr/bin/env python3
"""Offline regression detector for npm v2/v3 optional platform lock entries."""
import argparse
import json
import os
import re
import stat
import sys

MAX_BYTES = 64 * 1024 * 1024
MAX_OUTPUT_BYTES = 16 * 1024 * 1024
MAX_PACKAGES = 200_000
MAX_EDGES = 500_000
MAX_PATH_LENGTH = 4096
MAX_PATH_DEPTH = 128
MAX_FIELD_LENGTH = 8192
MAX_PLATFORM_VALUES = 256
VERSION = "0.2.0"
NAME = re.compile(r"(?:@[^/\\\s]+/)?[^/@\\\s]+\Z")
PLATFORM_KEYS = ("os", "cpu", "libc")


class LockError(ValueError):
    """Unsupported or invalid lockfile input."""


def reject_duplicate_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise LockError("duplicate JSON key")
        result[key] = value
    return result


def reject_nonstandard_constant(value):
    raise LockError("nonstandard JSON constant")


def parse_lock(raw):
    try:
        lock = json.loads(raw, object_pairs_hook=reject_duplicate_keys,
                          parse_constant=reject_nonstandard_constant)
    except LockError:
        raise
    except json.JSONDecodeError as exc:
        raise LockError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from exc
    except (ValueError, RecursionError) as exc:
        raise LockError("invalid JSON") from exc
    if not isinstance(lock, dict) or type(lock.get("lockfileVersion")) is not int or lock["lockfileVersion"] not in (2, 3):
        raise LockError("expected npm lockfileVersion 2 or 3")
    packages = lock.get("packages")
    if not isinstance(packages, dict) or "" not in packages:
        raise LockError("expected packages object with root entry")
    if len(packages) > MAX_PACKAGES:
        raise LockError("package count limit exceeded")
    edge_count = 0
    for path, package in packages.items():
        if len(path) > MAX_PATH_LENGTH or path.count("/") > MAX_PATH_DEPTH:
            raise LockError("package path limit exceeded")
        if not isinstance(package, dict):
            raise LockError("non-object package entry")
        if "version" in package and (not isinstance(package["version"], str)
                                     or len(package["version"]) > MAX_FIELD_LENGTH):
            raise LockError("invalid version field")
        if path and "name" in package and not valid_name(package["name"]):
            raise LockError("invalid package name")
        for flag in ("link", "inBundle"):
            if flag in package and type(package[flag]) is not bool:
                raise LockError(f"invalid {flag} flag")
        edges = package.get("optionalDependencies", {})
        if not isinstance(edges, dict) or any(
            not isinstance(spec, str) or len(spec) > MAX_FIELD_LENGTH or not spec.strip()
            or not valid_name(name)
            for name, spec in edges.items()
        ):
            raise LockError("invalid optionalDependencies")
        edge_count += len(edges)
        if edge_count > MAX_EDGES:
            raise LockError("optional edge count limit exceeded")
        for key in PLATFORM_KEYS:
            if key in package and (not isinstance(package[key], list) or
                                   len(package[key]) > MAX_PLATFORM_VALUES or
                                   any(not isinstance(v, str) or len(v) > MAX_FIELD_LENGTH
                                       or not v.strip() for v in package[key])):
                raise LockError(f"invalid {key} list")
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
        after = os.fstat(handle.fileno())
        if (len(data) != info.st_size or
            (info.st_size, info.st_mtime_ns, info.st_ctime_ns) !=
            (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise LockError("lockfile changed during read; retry with a stable snapshot")
    return parse_lock(data.decode("utf-8-sig"))


def valid_name(name):
    return (isinstance(name, str) and len(name) <= MAX_FIELD_LENGTH and bool(NAME.fullmatch(name))
            and name.split("/")[-1] not in (".", "..", "node_modules")
            and not any(ord(c) < 32 or ord(c) == 127 for c in name))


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
        if not valid_name(name):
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


def package_identity(path, package):
    """npm alias package.name, otherwise the final installed folder name."""
    if "name" in package:
        return package["name"]
    parts = path.split("/")
    return "/".join(parts[-2:]) if len(parts) > 1 and parts[-2].startswith("@") else parts[-1]


def is_versioned(package):
    return bool(package.get("version", "").strip())


def is_special(package):
    return package.get("link") is True or package.get("inBundle") is True


def compare(baseline, candidate):
    findings = []
    # Compact JSON byte count, including separators and the fixed envelope.
    output_bytes = len('{"schema_version":1,"findings":[]}') + 1
    for owner in sorted(baseline):
        if not is_standard_owner(owner) or owner not in candidate:
            continue
        old, new = baseline[owner], candidate[owner]
        if is_special(old) or is_special(new):
            continue
        if owner and (not is_versioned(old) or old.get("version") != new.get("version")
                      or package_identity(owner, old) != package_identity(owner, new)):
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
            elif is_special(candidate[new_path]):
                continue
            elif not is_versioned(candidate[new_path]):
                kind = "versionless"
            elif package_identity(original_path, original) != package_identity(new_path, candidate[new_path]):
                kind = "identity-mismatch"
            else:
                continue
            finding = {
                "kind": kind, "owner_path": owner, "dependency": name,
                "spec": spec, "baseline_path": original_path,
                "baseline_version": original["version"], "platform": restrictions,
                "candidate_path": new_path,
            }
            if kind == "identity-mismatch":
                finding["baseline_name"] = package_identity(original_path, original)
                finding["candidate_name"] = package_identity(new_path, candidate[new_path])
            # Reused metadata can make output far larger than either input.
            # The bound applies before retaining a finding or serializing the whole list.
            for chunk in json.JSONEncoder(ensure_ascii=True, separators=(",", ":")).iterencode(finding):
                output_bytes += len(chunk)
                if output_bytes >= MAX_OUTPUT_BYTES:
                    raise LockError("findings output limit exceeded")
            output_bytes += 1
            findings.append(finding)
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
    except LockError as exc:
        print(f"LockVariantGuard: baseline: {exc}", file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print("LockVariantGuard: baseline: unable to read UTF-8 regular file", file=sys.stderr)
        return 2
    try:
        candidate = load_lock(args.candidate)
    except LockError as exc:
        print(f"LockVariantGuard: candidate: {exc}", file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print("LockVariantGuard: candidate: unable to read UTF-8 regular file", file=sys.stderr)
        return 2
    try:
        findings = compare(baseline, candidate)
    except LockError as exc:
        print(f"LockVariantGuard: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"schema_version": 1, "findings": findings}, ensure_ascii=True,
                         sort_keys=True, separators=(",", ":")))
    elif findings:
        for item in findings:
            owner = item["owner_path"] or "<root>"
            print(f'{item["kind"]}: {ascii(item["dependency"])} for {ascii(owner)}; '
                  f'baseline version {ascii(item["baseline_version"])} '
                  f'platform {json.dumps(item["platform"], sort_keys=True, ensure_ascii=True)}')
            if item["kind"] == "identity-mismatch":
                print(f'  expected {ascii(item["baseline_name"])}; found {ascii(item["candidate_name"])}')
        print(f"{len(findings)} unchanged optional dependency edge(s) lost or replaced a versioned platform variant.")
    else:
        print("No supported optional platform regressions found (not a completeness guarantee).")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
