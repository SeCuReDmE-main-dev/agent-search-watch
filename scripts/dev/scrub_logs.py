#!/usr/bin/env python3
"""Make public copies of private run logs: home and temp paths, the user name, session and request ids go;
every other character and every line number stays, so a receipt like "log :255" points at the same line.

Usage: scrub_logs.py [--user <name>] --out <dir> <log> [<log> ...]   (--user defaults to $USER, so a
logged command line never carries the name)
Writes <dir>/<log name> for each log and <dir>/MANIFEST.tsv (name, lines, sha256 of the private original,
sha256 of the copy, replacements). Fails loud on a missing file, a changed line count, or anything private left.
"""
import argparse
import hashlib
import os
import re
import sys
from pathlib import Path


def rules(user):
    u = re.escape(user)
    return [
        (r"/private/tmp/claude-\d+/[^/\s\"']+/[0-9a-f-]{36}", "<tmp>"),        # a session scratchpad
        (r"(?:/private)?/var/folders/[^/\s\"']+/[^/\s\"']+/T", "<tmp>"),         # macOS temp folder
        (r"-private-var-folders-[A-Za-z0-9_]+-[A-Za-z0-9_]+-T-", "-<tmp>-"),     # the same as a project slug
        (r"/tmp/cc-socks/\d+\.sock", "<sock>"),
        (r"/private/tmp/", "<tmp>/"),
        (r"/Users/[^/\s\"']+", "~"),
        (r"-Users-[A-Za-z0-9]+-", "-~-"),
        (r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "<uuid>"),
        (r"\b(?:req|msg)_[0-9A-Za-z]{10,}", "<api-id>"),
        (r"sk-ant-[\w-]+", "<key>"),
        (rf"(?i){u}", "<user>"),
    ]


def residue_rules(user):
    return {
        "home": r"/Users/|-Users-",
        "tmp": r"/var/folders|/private/tmp|-private-var-folders|cc-socks",
        "user": rf"(?i){re.escape(user)}",
        "uuid": r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
        "reqid": r"\b(?:req|msg)_[0-9A-Za-z]{10,}",
        "key": r"sk-ant-",
    }


def scrub_line(line, user):
    for pat, new in rules(user):
        line = re.sub(pat, new, line)
    return line


def residue(text, user):
    found = {}
    for k, p in residue_rules(user).items():
        n = len(re.findall(p, text))
        if n:
            found[k] = n
    return found


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=os.environ.get("USER", ""))
    ap.add_argument("--out", required=True)
    ap.add_argument("logs", nargs="+")
    a = ap.parse_args(argv)
    if not a.user:
        sys.exit("ERROR: no --user and no $USER")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in a.logs:
        src = Path(name)
        if not src.is_file():
            sys.exit(f"ERROR: no such file: {src.name}")
        raw = src.read_bytes()
        text = raw.decode("utf-8", errors="surrogateescape")
        lines = text.splitlines(keepends=True)
        new_lines = [scrub_line(x, a.user) for x in lines]
        new = "".join(new_lines)
        if len(new.splitlines()) != len(text.splitlines()):
            sys.exit(f"ERROR: line count changed in {src.name}")
        left = residue(new, a.user)
        if left:
            sys.exit(f"ERROR: private strings left in {src.name}: {left}")
        changed = sum(1 for x, y in zip(lines, new_lines) if x != y)
        data = new.encode("utf-8", errors="surrogateescape")
        (out / src.name).write_bytes(data)
        rows.append(f"{src.name}\t{len(lines)}\t{hashlib.sha256(raw).hexdigest()}\t"
                    f"{hashlib.sha256(data).hexdigest()}\t{changed}")
        print(f"{src.name} | lines {len(lines)} | lines changed {changed}")
    (out / "MANIFEST.tsv").write_text("name\tlines\tsha256_private_original\tsha256_public_copy\tlines_changed\n"
                                      + "\n".join(rows) + "\n")
    print(f"done: {len(rows)} logs, line counts kept, private strings left 0 (checked: {', '.join(residue_rules('x'))})")


if __name__ == "__main__":
    main(sys.argv[1:])
