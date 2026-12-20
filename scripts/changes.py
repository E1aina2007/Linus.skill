"""Read Git or explicitly selected files without checking out another revision."""

import os
import stat
import subprocess
from pathlib import Path

DIFF = [
    "--raw",
    "--numstat",
    "-z",
    "--find-renames",
    "--no-relative",
    "--no-ext-diff",
    "--no-textconv",
    "--no-color",
    "--ignore-submodules=none",
]
MEASURE_LIMIT = 2 * 1024 * 1024


def git(root, *args):
    result = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip()
        raise ValueError(reason or f"git {args[0]} failed ({result.returncode})")
    return result.stdout


def commit_id(root, ref):
    return (
        git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip().decode("ascii")
    )


def diff_entries(raw, source):
    """Git emits all raw records, then all numstat records in the same order."""
    fields = iter(raw.split(b"\0"))
    records = []
    token = next(fields)
    while token.startswith(b":"):
        status = token.split()[-1][:1].decode("ascii")
        path = os.fsdecode(next(fields))
        entry = {"source": source, "status": status, "path": path}
        if status in ("R", "C"):
            entry["old_path"] = path
            entry["path"] = os.fsdecode(next(fields))
        records.append(entry)
        token = next(fields)

    for entry in records:
        added, removed, name = token.split(b"\t", 2)
        if not name:  # Rename/copy names follow as two separate NUL-terminated fields.
            next(fields)
            name = next(fields)
        if os.fsdecode(name) != entry["path"]:
            raise ValueError("Git raw and numstat paths differ")
        if added == b"-":
            entry["binary"] = True
        elif entry["status"] != "U":
            entry.update(added=int(added), removed=int(removed))
        token = next(fields)
    if token or next(fields, None) is not None:
        raise ValueError("Unexpected Git diff output")
    return records


def local_file(root, name, source):
    supplied = source == "file"
    file = root / name
    entry = {"source": source, "status": "F" if supplied else "?", "path": name}
    info = file.lstat()
    if not stat.S_ISREG(info.st_mode):
        if supplied:
            raise ValueError(f"Expected a regular file: {name}")
        entry["unmeasured"] = "special"
        return entry
    if info.st_size > MEASURE_LIMIT:
        entry["unmeasured"] = "size"
        return entry
    with file.open("rb") as stream:
        data = stream.read(MEASURE_LIMIT + 1)
    if len(data) > MEASURE_LIMIT:
        entry["unmeasured"] = "size"
    elif b"\0" in data[:8192]:
        entry["binary"] = True
    else:
        lines = data.count(b"\n") + int(bool(data) and not data.endswith(b"\n"))
        if supplied:
            entry["lines"] = lines
        else:
            entry.update(added=lines, removed=0)
    return entry


def snapshot(root, files):
    names = {}
    for filename in files:
        file = root / filename
        if file.is_symlink():
            raise ValueError(f"Expected a regular file: {filename}")
        name = file.resolve(strict=True).relative_to(root).as_posix()
        names[name] = None
    return [local_file(root, name, "file") for name in names]


def pending(root, scope):
    entries = []
    if scope != "unstaged":
        entries += diff_entries(git(root, "diff", "--cached", *DIFF, "--"), "staged")
    if scope != "staged":
        entries += diff_entries(git(root, "diff", *DIFF, "--"), "unstaged")
        paths = git(root, "ls-files", "--others", "--exclude-standard", "-z")
        entries += [local_file(root, os.fsdecode(p), "untracked") for p in paths.split(b"\0") if p]

    # Git can report U twice, plus a misleading M for the same unresolved path.
    conflicts = {e["path"] for e in entries if e["status"] == "U"}
    clean = [e for e in entries if e["path"] not in conflicts]
    return [{"path": path, "source": "conflict", "status": "U"} for path in sorted(conflicts)] + clean


def collect(args):
    root = Path(args.root).resolve(strict=True)
    if args.files:
        return root, {"scope": "files"}, snapshot(root, args.files)

    root = Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").rstrip(b"\n")))
    if args.base is not None:
        head = commit_id(root, "HEAD")
        base = commit_id(root, args.base)
        start = git(root, "merge-base", base, head).strip().decode("ascii")
        raw = git(root, "diff", *DIFF, start, head, "--")
        return root, {"scope": "branch", "from": start, "to": head}, diff_entries(raw, "branch")

    if args.commit is not None:
        head = commit_id(root, args.commit)
        headers = git(root, "cat-file", "commit", head).split(b"\n\n", 1)[0]
        parent = next(
            (h[7:].decode("ascii") for h in headers.splitlines() if h.startswith(b"parent ")), None
        )
        if parent:
            raw = git(root, "diff", *DIFF, parent, head, "--")
        else:
            raw = git(root, "diff-tree", "--root", "--no-commit-id", "-r", *DIFF, head, "--")
        return root, {"scope": "commit", "from": parent, "to": head}, diff_entries(raw, "commit")

    scope = "staged" if args.staged else "unstaged" if args.unstaged else "local"
    return root, {"scope": scope}, pending(root, scope)
