#!/usr/bin/env python3
"""Find exact byte fragments in a regular disk image; never opens a device."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import stat
import sys
import tempfile
import uuid

SCHEMA = 1
SAMPLE_BYTES = 65536
MAX_HITS = 100000


class ScanError(Exception):
    pass


def reject_symlinks(path):
    path = Path(path)
    if not path.is_absolute():
        path = Path.cwd() / path
    for part in (path, *path.parents):
        if part.is_symlink():
            raise ScanError("Symbolic links are not accepted")
        try:
            metadata = part.lstat()
        except FileNotFoundError:
            continue
        if getattr(metadata, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
            raise ScanError("Windows reparse points and junctions are not accepted")
    return path


def load_patterns(path):
    path = reject_symlinks(path)
    if not path.is_file():
        raise ScanError("Patterns must be a regular JSON file")
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, list) or not 1 <= len(values) <= 32:
        raise ScanError("Patterns must contain 1 to 32 entries")
    result = []
    ids = set()
    for value in values:
        if not isinstance(value, dict) or set(value) != {"id", "hex"}:
            raise ScanError("Each pattern must have exactly id and hex")
        identifier, encoded = value["id"], value["hex"]
        if not isinstance(identifier, str) or not identifier or len(identifier) > 128:
            raise ScanError("Pattern IDs must contain 1 to 128 characters")
        if identifier in ids:
            raise ScanError("Pattern IDs must be unique")
        if not isinstance(encoded, str) or not re.fullmatch(r"[0-9a-fA-F]{32,8192}", encoded) or len(encoded) % 2:
            raise ScanError("Patterns must contain 16 to 4096 bytes of hexadecimal")
        ids.add(identifier)
        result.append({"id": identifier, "hex": encoded.lower()})
    return result


def fingerprint(handle):
    before = os.fstat(handle.fileno())
    if not stat.S_ISREG(before.st_mode):
        raise ScanError("Only regular image files are accepted")
    position = handle.tell()
    handle.seek(0)
    first = handle.read(min(SAMPLE_BYTES, before.st_size))
    handle.seek(max(0, before.st_size - SAMPLE_BYTES))
    last = handle.read(min(SAMPLE_BYTES, before.st_size))
    handle.seek(position)
    after = os.fstat(handle.fileno())
    keys = ("st_dev", "st_ino", "st_size", "st_mtime_ns")
    if any(getattr(before, key) != getattr(after, key) for key in keys):
        raise ScanError("Input changed during identity check")
    if len(first) != min(SAMPLE_BYTES, before.st_size) or len(last) != min(SAMPLE_BYTES, before.st_size):
        raise ScanError("Short read during identity check")
    return {
        "size": before.st_size, "mtime_ns": before.st_mtime_ns,
        "inode": before.st_ino, "device": before.st_dev,
        "sample_bytes": SAMPLE_BYTES,
        "first_sample_sha256": hashlib.sha256(first).hexdigest(),
        "last_sample_sha256": hashlib.sha256(last).hexdigest(),
        "identity_note": "Metadata and endpoint samples; not a full-image hash",
    }


def check_unchanged(path, handle, identity):
    reject_symlinks(path)
    descriptor, current = os.fstat(handle.fileno()), path.stat()
    for item in (descriptor, current):
        if not stat.S_ISREG(item.st_mode) or (
            item.st_size, item.st_mtime_ns, item.st_ino, item.st_dev
        ) != (identity["size"], identity["mtime_ns"], identity["inode"], identity["device"]):
            raise ScanError("Input changed; this scan cannot be resumed")


def save_state(output, state):
    reject_symlinks(output)
    destination = reject_symlinks(output / "scan.json")
    fd, name = tempfile.mkstemp(prefix=".scan-", suffix=".tmp", dir=output)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()


def load_state(output, identity, patterns):
    path = reject_symlinks(output / "scan.json")
    if not path.is_file():
        raise ScanError("Resume requires an existing regular scan.json")
    state = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(state, dict) or state.get("schema") != SCHEMA:
        raise ScanError("Unrecognized scan manifest")
    if state.get("input_identity") != identity:
        state.update(complete=False, status="input_changed", error="Input identity no longer matches; create a new scan")
        save_state(output, state)
        raise ScanError("Input identity no longer matches; create a new scan")
    if state.get("patterns") != patterns:
        raise ScanError("Resume patterns differ from the saved patterns")
    if state.get("status") == "input_changed":
        raise ScanError("A changed input requires a new scan")
    covered = state.get("covered")
    if not isinstance(covered, list) or len(covered) != 2 or covered[0] != 0 or type(covered[1]) is not int or not 0 <= covered[1] <= identity["size"]:
        raise ScanError("Invalid covered interval")
    hits = state.get("hits")
    if not isinstance(hits, list) or len(hits) > MAX_HITS:
        raise ScanError("Invalid hit list")
    lengths = {item["id"]: len(bytes.fromhex(item["hex"])) for item in patterns}
    seen = set()
    for hit in hits:
        if not isinstance(hit, dict) or set(hit) != {"id", "offset"}:
            raise ScanError("Invalid hit entry")
        identifier, offset = hit["id"], hit["offset"]
        if not isinstance(identifier, str) or identifier not in lengths or type(offset) is not int or not 0 <= offset <= covered[1] - lengths[identifier]:
            raise ScanError("Hit lies outside the covered bytes")
        if (identifier, offset) in seen:
            raise ScanError("Duplicate saved hit")
        seen.add((identifier, offset))
    if state.get("complete") and covered[1] != identity["size"]:
        raise ScanError("Completion does not match coverage")
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--patterns", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--chunk-mib", type=int, default=8)
    parser.add_argument("--max-bytes", type=int, help="Maximum new bytes this invocation may scan")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.chunk_mib <= 256 or (args.max_bytes is not None and args.max_bytes < 1):
        parser.error("chunk-mib must be 1..256; max-bytes must be positive")
    state = None
    run_record = None
    output = None
    try:
        image = reject_symlinks(args.image)
        output = reject_symlinks(args.output)
        patterns = load_patterns(args.patterns)
        if not stat.S_ISREG(image.stat().st_mode):
            raise ScanError("Only regular image files are accepted")
        if args.resume:
            if not output.is_dir():
                raise ScanError("Resume requires an existing output directory")
        elif output.exists():
            raise ScanError("Output must be a new directory; use --resume explicitly")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(image, flags), "rb") as handle:
            identity = fingerprint(handle)
            check_unchanged(image, handle, identity)
            if args.resume:
                state = load_state(output, identity, patterns)
            else:
                output.mkdir()
                state = {"schema": SCHEMA, "input_identity": identity, "patterns": patterns,
                         "covered": [0, 0], "hits": [], "complete": False, "status": "running",
                         "max_hits": MAX_HITS, "error": None, "runs": []}
            if not isinstance(state.get("runs", []), list):
                raise ScanError("Invalid run history")
            state.update(complete=False, status="running", error=None)
            decoded = [(item["id"], bytes.fromhex(item["hex"])) for item in patterns]
            overlap = max(len(pattern) for _, pattern in decoded) - 1
            scanned = state["covered"][1]
            start = max(0, scanned - overlap)
            run_record = {"run_id": uuid.uuid4().hex, "python": platform.python_version(),
                          "platform": platform.system(), "chunk_bytes": args.chunk_mib * 1024 * 1024,
                          "previous_scanned_to": scanned, "read_start": start,
                          "covered": [scanned, scanned], "status": "running"}
            state.setdefault("runs", []).append(run_record)
            save_state(output, state)
            handle.seek(start)
            tail = handle.read(scanned - start)
            if len(tail) != scanned - start:
                raise ScanError("Short read of resume overlap")
            limit = identity["size"] if args.max_bytes is None else min(identity["size"], scanned + args.max_bytes)
            seen = {(hit["id"], hit["offset"]) for hit in state["hits"]}
            while scanned < limit:
                check_unchanged(image, handle, identity)
                count = min(args.chunk_mib * 1024 * 1024, limit - scanned)
                data = handle.read(count)
                if len(data) != count:
                    raise ScanError("Short read; coverage stops before the failed chunk")
                merged = tail + data
                base = scanned - len(tail)
                pending = []
                for identifier, pattern in decoded:
                    position = 0
                    while True:
                        position = merged.find(pattern, position)
                        if position < 0:
                            break
                        offset = base + position
                        position += 1
                        if (identifier, offset) in seen:
                            continue
                        if len(seen) + len(pending) >= MAX_HITS:
                            raise ScanError("Hit limit reached; use more selective patterns; incomplete chunk discarded")
                        pending.append({"id": identifier, "offset": offset})
                check_unchanged(image, handle, identity)
                state["hits"].extend(pending)
                seen.update((hit["id"], hit["offset"]) for hit in pending)
                scanned += len(data)
                state["covered"][1] = scanned
                run_record["covered"][1] = scanned
                tail = merged[-overlap:]
                save_state(output, state)
            check_unchanged(image, handle, identity)
            if fingerprint(handle) != identity:
                raise ScanError("Input changed; this scan cannot be resumed")
            state.update(complete=scanned == identity["size"], status="complete" if scanned == identity["size"] else "paused")
            run_record["status"] = state["status"]
            save_state(output, state)
            print(json.dumps({"status": state["status"], "complete": state["complete"], "covered": state["covered"], "hits": len(state["hits"])}))
            return 0
    except (ScanError, OSError, ValueError) as error:
        message = str(error) if isinstance(error, ScanError) else ("Filesystem I/O failure (errno %s)" % error.errno if isinstance(error, OSError) else "Invalid JSON or value")
        if state is not None:
            state.update(complete=False, status="input_changed" if "Input changed" in message else "incomplete", error=message)
            if run_record is not None:
                run_record["status"] = state["status"]
            save_state(output, state)
        print(message, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
