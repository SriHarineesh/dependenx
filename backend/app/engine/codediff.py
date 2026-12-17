"""Line-level diffs and Python function-signature changes for the change workspace.

Both snapshots are read as text; Python files are parsed with ``ast`` only.
"""
from __future__ import annotations

import ast
import difflib
from pathlib import Path
from typing import Any

MAX_PATCH_LINES = 400
TEXT_SUFFIXES = (".py", ".yaml", ".yml", ".json", ".sql", ".md", ".txt", ".toml", ".cfg", ".ini", ".env", ".js", ".ts", ".tsx", ".go", ".java")


def _read(root: Path, rel: str | None) -> list[str] | None:
    if not rel:
        return []
    p = root / rel
    if not p.is_file():
        return []
    if p.stat().st_size > 512_000:
        return None
    try:
        return p.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return None


def file_patch(base_dir: Path, head_dir: Path, path: str, old_path: str | None, status: str) -> dict[str, Any]:
    """Unified diff of one file between the two snapshots."""
    if not path.lower().endswith(TEXT_SUFFIXES) and "dockerfile" not in path.lower():
        return {"patch": None, "truncated": False}
    before = _read(base_dir, None if status == "added" else (old_path or path))
    after = _read(head_dir, None if status == "deleted" else path)
    if before is None or after is None:
        return {"patch": None, "truncated": False}
    lines = list(difflib.unified_diff(before, after, f"a/{old_path or path}", f"b/{path}", n=3, lineterm=""))
    truncated = len(lines) > MAX_PATCH_LINES
    return {"patch": "\n".join(lines[:MAX_PATCH_LINES]), "truncated": truncated}


def _signature(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    a = fn.args
    parts: list[str] = []
    pos = a.posonlyargs + a.args
    defaults = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
    for arg, d in zip(pos, defaults):
        txt = arg.arg + (f": {ast.unparse(arg.annotation)}" if arg.annotation else "")
        parts.append(txt + (f" = {ast.unparse(d)}" if d is not None else ""))
    if a.vararg:
        parts.append("*" + a.vararg.arg)
    elif a.kwonlyargs:
        parts.append("*")
    for arg, d in zip(a.kwonlyargs, a.kw_defaults):
        txt = arg.arg + (f": {ast.unparse(arg.annotation)}" if arg.annotation else "")
        parts.append(txt + (f" = {ast.unparse(d)}" if d is not None else ""))
    if a.kwarg:
        parts.append("**" + a.kwarg.arg)
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns else ""
    prefix = "async def" if isinstance(fn, ast.AsyncFunctionDef) else "def"
    return f"{prefix} {fn.name}({', '.join(parts)}){ret}"


def _functions(lines: list[str] | None) -> dict[str, tuple[str, int]]:
    if not lines:
        return {}
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError:
        return {}
    out: dict[str, tuple[str, int]] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = (_signature(node), node.lineno)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out[f"{node.name}.{sub.name}"] = (_signature(sub), sub.lineno)
    return out


def signature_changes(base_dir: Path, head_dir: Path, path: str, old_path: str | None, status: str, service: str | None) -> list[dict[str, Any]]:
    if not path.endswith(".py"):
        return []
    before = _functions(_read(base_dir, None if status == "added" else (old_path or path)))
    after = _functions(_read(head_dir, None if status == "deleted" else path))
    out = []
    for name in sorted(set(before) | set(after)):
        b, a = before.get(name), after.get(name)
        if b and a and b[0] == a[0]:
            continue
        kind = "added" if not b else "removed" if not a else "changed"
        out.append({"file": path, "service": service, "function": name, "kind": kind,
                    "before": b[0] if b else None, "after": a[0] if a else None, "line": (a or b)[1]})
    return out
