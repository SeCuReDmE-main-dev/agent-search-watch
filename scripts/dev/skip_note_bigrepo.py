"""Step 3b (Handoff 30): the skip-note hook on real folders, timed. Counts only in the log; folder names go to a
separate file given with --names (keep it outside the repo).

    python3 -I scripts/dev/skip_note_bigrepo.py --names <file> <label>=<folder> [<label>=<folder> ...]

A label starting "planted" gets a copy of its folder with one made-up locked folder (made-up-locked-zq) inside: the
note must name it (known hit). Every other folder is walked as it is, read-only. For each folder: folders in it, the
hook's wall time, note yes/no, folders named, stopped early, and how many named folders git ignores there. A full
walk of its own (stopped at WALK_LIMIT seconds) counts every folder that could not be opened, and how many of them
are hidden (a dot folder on the way), which rg skips by default anyway."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "search-skip-note.py"
PLANT = "made-up-locked-zq"
WALK_LIMIT = 120.0


def full_walk(root: str) -> tuple[int, list, float, bool]:
    denied, n, t = [], 0, time.monotonic()
    for _ in os.walk(root, onerror=lambda e: denied.append(e.filename) if isinstance(e, PermissionError) else None):
        n += 1
        if time.monotonic() - t > WALK_LIMIT:
            return n, denied, time.monotonic() - t, False
    return n, denied, time.monotonic() - t, True


def hidden(path: str, root: str) -> bool:
    return any(part.startswith(".") for part in Path(os.path.relpath(path, root)).parts)


def hook(cwd: str) -> tuple[float, str | None]:
    ev = {"hook_event_name": "PostToolUse", "tool_name": "Grep", "tool_input": {"pattern": "zq-made-up"}, "cwd": cwd,
          "tool_response": {"mode": "files_with_matches", "numFiles": 0, "filenames": []}}
    t = time.monotonic()
    p = subprocess.run([sys.executable, "-I", str(HOOK)], input=json.dumps(ev), capture_output=True, text=True)
    dt = time.monotonic() - t
    return dt, (json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] if p.stdout.strip() else None)


def named(note: str | None, root: str) -> list:
    """The folders the note names (at most 5 shown), in the two formats search-skip-note.py writes."""
    if not note or "did not cover" not in note:
        return []
    many = "folders (permission denied): "
    if many in note:
        part = note.split(many, 1)[1].split("; anything")[0]
        part = part.rsplit(" +", 1)[0] if part.endswith(" more") else part
        return [x for x in part.split(", ") if x.startswith(root)]
    one = note.split("did not cover ", 1)[1].split(" (permission denied)")[0]
    return [one] if one.startswith(root) else []


def ignored(paths: list, root: str) -> int:
    if not paths or not (Path(root) / ".git").exists():
        return 0
    p = subprocess.run(["git", "-C", root, "check-ignore", "--stdin"], input="\n".join(paths), capture_output=True,
                       text=True)
    return len([l for l in p.stdout.splitlines() if l.strip()])


def main(argv: list) -> int:
    names_file = Path(argv[argv.index("--names") + 1])
    pairs = [a.split("=", 1) for a in argv if "=" in a and not a.startswith("--")]
    names_out, ok = [], True
    for label, folder in pairs:
        tmp = None
        root = str(Path(folder).expanduser().resolve())
        if label.startswith("planted"):
            tmp = tempfile.mkdtemp(prefix="bigrepo-")
            root = str(Path(tmp) / "copy")
            shutil.copytree(folder, root, symlinks=True)
            os.makedirs(Path(root) / PLANT)
            os.chmod(Path(root) / PLANT, 0)
            root = str(Path(root).resolve())
        try:
            n_dirs, denied, wt, done = full_walk(root)
            dt, note = hook(root)
            got = named(note, root)
            stopped = bool(note and "stopped early" in note)
            more = note.split("did not cover ", 1)[1].split(" folders")[0] if note and " folders (permission" in note else str(len(got))
            print(f"FOLDER {label} | folders {n_dirs} | hook time {dt:.2f}s | note {'yes' if note else 'no'} | "
                  f"named {more} | stopped early {stopped} | git-ignored among named {ignored(got, root)}")
            print(f"WALK {label} | {'complete' if done else f'stopped at {WALK_LIMIT:.0f}s'} in {wt:.1f}s | "
                  f"could not open {len(denied)} | hidden among them {sum(hidden(d, root) for d in denied)}")
            if label.startswith("planted"):
                hit = any(g.endswith("/" + PLANT) for g in got)
                ok &= hit
                print(f"CHECK {label} known hit | planted locked folder named {hit} | {'pass' if hit else 'FAIL'}")
            names_out += [f"{label}\tnamed\t{g}" for g in got] + [f"{label}\twalk\t{d}" for d in denied]
        finally:
            if tmp:
                os.chmod(Path(tmp) / "copy" / PLANT, 0o700)
                shutil.rmtree(tmp, ignore_errors=True)
    names_file.write_text("\n".join(names_out) + "\n")
    print(f"NAMES {len(names_out)} written outside the repo")
    print(f"checks: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
