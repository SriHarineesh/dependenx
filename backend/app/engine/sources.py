"""Preparing the two snapshots an analysis compares, without executing repository code.

* git refs      -> ``git archive`` of each ref (no checkout, hooks disabled)
* pasted diff   -> copy of the base snapshot + ``git apply`` (paths validated first)
* GitHub        -> tarballs of the base and head commits through the REST API
* ZIP upload    -> safe extraction (no absolute paths, no '..', no symlinks, size limits)
"""
from __future__ import annotations

import io
import logging
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Optional

import yaml

from .gitdiff import FileChange, parse_name_status, parse_unified_diff

log = logging.getLogger("dependenx.sources")


class SourceError(Exception):
    """A user-facing problem with the supplied repository, diff or archive."""


# ------------------------------------------------------------------ git
def _git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_AUTHOR_NAME": "DependenX", "GIT_AUTHOR_EMAIL": "demo@dependenx.local",
        "GIT_COMMITTER_NAME": "DependenX", "GIT_COMMITTER_EMAIL": "demo@dependenx.local",
    })
    return env


SAFE_GIT = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "protocol.file.allow=never",
            "-c", "core.sshCommand=false", "-c", "diff.external=", "-c", "safe.directory=*"]


def git(repo: Path | str, *args: str, input_bytes: Optional[bytes] = None, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run([*SAFE_GIT, "-C", str(repo), *args], capture_output=True, env=_git_env(), input=input_bytes, timeout=120)
    if check and proc.returncode != 0:
        raise SourceError(f"git {' '.join(args[:2])} failed: {proc.stderr.decode(errors='replace').strip()[:500]}")
    return proc


def sanitize_git_dir(repo: Path) -> None:
    """Neutralise an uploaded repository's own git config and hooks before we run git on it."""
    gd = repo / ".git"
    if not gd.is_dir():
        return
    (gd / "config").write_text("[core]\n\trepositoryformatversion = 0\n\tbare = false\n", encoding="utf-8")
    shutil.rmtree(gd / "hooks", ignore_errors=True)
    for f in ("info/attributes",):
        (gd / f).unlink(missing_ok=True)


def is_git_repo(repo: Path) -> bool:
    return (repo / ".git").is_dir() and git(repo, "rev-parse", "--git-dir", check=False).returncode == 0


def list_refs(repo: Path) -> dict[str, object]:
    if not is_git_repo(repo):
        return {"branches": [], "default": None}
    out = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes").stdout.decode()
    branches = [b for b in out.split() if b and not b.endswith("/HEAD")]
    head = git(repo, "symbolic-ref", "--short", "HEAD", check=False).stdout.decode().strip() or None
    return {"branches": branches, "default": head}


def _valid_ref(ref: str) -> str:
    if not ref or ref.startswith("-") or any(c in ref for c in " \t\n~^:?*[\\") or ".." in ref:
        raise SourceError(f"Invalid git ref: {ref!r}")
    return ref


def archive_ref(repo: Path, ref: str, dest: Path) -> None:
    ref = _valid_ref(ref)
    data = git(repo, "archive", "--format=tar", ref).stdout
    dest.mkdir(parents=True, exist_ok=True)
    safe_extract_tar(io.BytesIO(data), dest, strip_top=False)


def diff_refs(repo: Path, base: str, head: str) -> tuple[list[FileChange], str]:
    base, head = _valid_ref(base), _valid_ref(head)
    names = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--name-status", "-M", base, head).stdout.decode(errors="replace")
    text = git(repo, "diff", "--no-ext-diff", "--no-textconv", "-M", base, head).stdout.decode(errors="replace")
    files = parse_name_status(names)
    stats = {f.path: f for f in parse_unified_diff(text)}
    for f in files:
        if f.path in stats:
            f.additions, f.deletions, f.binary = stats[f.path].additions, stats[f.path].deletions, stats[f.path].binary
    return files, text


def _check_rel(p: str) -> None:
    pp = PurePosixPath(p)
    if pp.is_absolute() or ".." in pp.parts or p.startswith("~"):
        raise SourceError(f"Unsafe path in diff: {p!r}")


def apply_diff(base_dir: Path, diff_text: str, dest: Path) -> list[FileChange]:
    files = parse_unified_diff(diff_text)
    if not files:
        raise SourceError("The diff contains no file changes. Paste the output of `git diff` (unified format).")
    for f in files:
        _check_rel(f.path)
        if f.old_path:
            _check_rel(f.old_path)
    shutil.copytree(base_dir, dest, dirs_exist_ok=True)
    patch = diff_text if diff_text.endswith("\n") else diff_text + "\n"
    env = _git_env()
    env["GIT_CEILING_DIRECTORIES"] = str(dest.resolve().parent)  # never treat an enclosing repo as the target
    proc = subprocess.run(["git", "apply", "--whitespace=nowarn", "--recount", "-"], cwd=dest, input=patch.encode(),
                          capture_output=True, env=env, timeout=60)
    if proc.returncode != 0:
        raise SourceError("The diff does not apply to the selected base: " + proc.stderr.decode(errors="replace").strip()[:500])
    return files


# ------------------------------------------------------------------ archives
def _limits(max_bytes: int, max_files: int):
    state = {"bytes": 0, "files": 0}

    def account(size: int) -> None:
        state["bytes"] += size
        state["files"] += 1
        if state["bytes"] > max_bytes:
            raise SourceError(f"Archive expands to more than {max_bytes // (1024 * 1024)} MB")
        if state["files"] > max_files:
            raise SourceError(f"Archive has more than {max_files} files")
    return account


def _safe_member_path(dest: Path, name: str) -> Optional[Path]:
    name = name.replace("\\", "/")
    pp = PurePosixPath(name)
    if pp.is_absolute() or ".." in pp.parts or (pp.parts and ":" in pp.parts[0]):
        raise SourceError(f"Archive entry escapes the extraction folder: {name!r}")
    target = (dest / Path(*pp.parts)).resolve() if pp.parts else None
    if target is not None and not str(target).startswith(str(dest.resolve()) + os.sep):
        raise SourceError(f"Archive entry escapes the extraction folder: {name!r}")
    return target


def safe_extract_zip(zip_path: Path, dest: Path, max_bytes: int = 200 * 1024 * 1024, max_files: int = 20000) -> None:
    account = _limits(max_bytes, max_files)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise SourceError("The upload is not a valid ZIP file") from exc
    with zf:
        members = zf.infolist()
        # Strip a single top-level folder (GitHub "Download ZIP" style).
        tops = {m.filename.replace("\\", "/").split("/", 1)[0] for m in members if m.filename.strip("/")}
        strip = len(tops) == 1 and all("/" in m.filename.replace("\\", "/") or m.is_dir() for m in members)
        for m in members:
            name = m.filename.replace("\\", "/")
            if strip:
                name = name.split("/", 1)[1] if "/" in name else ""
            if not name or name.endswith("/"):
                continue
            mode = (m.external_attr >> 16) & 0o177777
            if stat.S_ISLNK(mode):
                continue  # never materialise symlinks from uploads
            target = _safe_member_path(dest, name)
            account(m.file_size)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(m) as src, open(target, "wb") as out:
                copied = 0
                while chunk := src.read(65536):
                    copied += len(chunk)
                    if copied > m.file_size + 1024:  # lying header (zip bomb)
                        raise SourceError("Archive entry is larger than declared")
                    out.write(chunk)
            target.chmod(0o644)


def safe_extract_tar(fileobj, dest: Path, strip_top: bool = True, max_bytes: int = 200 * 1024 * 1024, max_files: int = 20000) -> None:
    account = _limits(max_bytes, max_files)
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=fileobj, mode="r:*") as tf:
        for m in tf.getmembers():
            name = m.name
            if strip_top:
                name = name.split("/", 1)[1] if "/" in name else ""
            if not name or not m.isfile():
                continue  # skip dirs, links, devices
            target = _safe_member_path(dest, name)
            account(m.size)
            target.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(m)
            if src is None:
                continue
            with src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            target.chmod(0o644)


def new_workdir(root: Path, prefix: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix, dir=root))


# ------------------------------------------------------------------ sample project
def create_sample_repo(samples_dir: Path, dest: Path) -> dict:
    """Build the sample git repository with one branch per demo scenario."""
    meta = yaml.safe_load((samples_dir / "scenarios.yaml").read_text())
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(samples_dir / "base", dest)
    git(dest, "init", "-q", "-b", "main")
    git(dest, "add", "-A")
    git(dest, "commit", "-q", "-m", f"{meta['project']['name']}: snapshot of the services, contracts and manifests")
    for sc in meta["scenarios"]:
        git(dest, "checkout", "-q", "-b", sc["branch"], "main")
        shutil.copytree(samples_dir / "overlays" / sc["overlay"], dest, dirs_exist_ok=True)
        git(dest, "add", "-A")
        git(dest, "commit", "-q", "-m", sc["commit"])
    git(dest, "checkout", "-q", "main")
    return meta
