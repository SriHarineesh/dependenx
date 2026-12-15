"""Unified diff / `git diff --name-status` parsing."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FileChange:
    path: str
    status: str  # added | modified | deleted | renamed
    old_path: Optional[str] = None
    additions: int = 0
    deletions: int = 0
    binary: bool = False
    hunks: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"path": self.path, "status": self.status, "old_path": self.old_path,
                "additions": self.additions, "deletions": self.deletions, "binary": self.binary}


_DIFF_GIT = re.compile(r"^diff --git a/(.+?) b/(.+)$")


def _clean(p: str) -> str:
    p = p.strip()
    if p.startswith('"') and p.endswith('"'):
        p = p[1:-1]
    for prefix in ("a/", "b/"):
        if p.startswith(prefix):
            return p[2:]
    return p


def parse_unified_diff(text: str) -> list[FileChange]:
    """Parse `git diff` / `diff -u` output into per-file changes."""
    files: list[FileChange] = []
    cur: Optional[FileChange] = None
    old_name: Optional[str] = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        m = _DIFF_GIT.match(line)
        if m:
            cur = FileChange(path=m.group(2), status="modified", old_path=None)
            files.append(cur)
            old_name = m.group(1)
            continue
        if line.startswith("--- "):
            src = line[4:].split("\t", 1)[0]
            if cur is None or (cur.hunks and not line.startswith("--- a/") and src != "/dev/null"):
                cur = FileChange(path=_clean(src), status="modified")
                files.append(cur)
            if src == "/dev/null":
                cur.status = "added"
            old_name = _clean(src) if src != "/dev/null" else None
            continue
        if line.startswith("+++ ") and cur is not None:
            dst = line[4:].split("\t", 1)[0]
            if dst == "/dev/null":
                cur.status = "deleted"
                cur.path = old_name or cur.path
            else:
                cur.path = _clean(dst)
                if old_name and old_name != cur.path and cur.status == "modified":
                    cur.status, cur.old_path = "renamed", old_name
            continue
        if cur is None:
            continue
        if line.startswith("new file mode"):
            cur.status = "added"
        elif line.startswith("deleted file mode"):
            cur.status = "deleted"
        elif line.startswith("rename from "):
            cur.status, cur.old_path = "renamed", line[len("rename from "):]
        elif line.startswith("rename to "):
            cur.path = line[len("rename to "):]
        elif line.startswith("Binary files"):
            cur.binary = True
        elif line.startswith("@@"):
            cur.hunks.append(line)
        elif line.startswith("+") and not line.startswith("+++"):
            cur.additions += 1
        elif line.startswith("-") and not line.startswith("---"):
            cur.deletions += 1
    return files


def parse_name_status(text: str) -> list[FileChange]:
    """Parse `git diff --name-status -M` output."""
    out: list[FileChange] = []
    for line in text.splitlines():
        parts = line.split("\t")
        if not parts or not parts[0]:
            continue
        code = parts[0][0]
        if code == "R" and len(parts) >= 3:
            out.append(FileChange(path=parts[2], status="renamed", old_path=parts[1]))
        elif code in "AMDTC" and len(parts) >= 2:
            out.append(FileChange(path=parts[-1], status={"A": "added", "D": "deleted"}.get(code, "modified")))
    return out
