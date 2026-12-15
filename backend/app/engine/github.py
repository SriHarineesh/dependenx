"""GitHub REST integration (server-side only; the token never reaches the browser)."""
from __future__ import annotations

import io
import logging
import re
from pathlib import Path
from typing import Any, Optional

import httpx

from .gitdiff import FileChange
from .sources import SourceError, safe_extract_tar

log = logging.getLogger("dependenx.github")
REPO_RE = re.compile(r"^(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
PR_URL_RE = re.compile(r"^https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/(\d+)")


def parse_repo(text: str) -> tuple[str, str]:
    text = text.strip()
    m = PR_URL_RE.match(text)
    if m:
        return m.group(1), m.group(2)
    m = REPO_RE.match(text)
    if not m:
        raise SourceError("Enter a GitHub repository as owner/name or https://github.com/owner/name")
    return m.group(1), m.group(2)


def parse_pr(text: str | int | None) -> Optional[int]:
    if text in (None, ""):
        return None
    if isinstance(text, int):
        return text
    m = PR_URL_RE.match(str(text).strip())
    if m:
        return int(m.group(3))
    s = str(text).strip().lstrip("#")
    if s.isdigit():
        return int(s)
    raise SourceError("Pull request must be a number or a github.com/.../pull/N URL")


class GitHubClient:
    def __init__(self, token: str = "", api: str = "https://api.github.com", timeout: float = 30.0):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "DependenX"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.authenticated = bool(token)
        self.client = httpx.Client(base_url=api, headers=headers, timeout=timeout, follow_redirects=True)

    def _get(self, url: str, **params: Any) -> Any:
        r = self.client.get(url, params=params or None)
        if r.status_code == 404:
            raise SourceError("GitHub returned 404: the repository or pull request was not found, or is private and no token is configured.")
        if r.status_code in (401, 403):
            msg = r.json().get("message", "") if r.headers.get("content-type", "").startswith("application/json") else ""
            raise SourceError(f"GitHub refused the request ({r.status_code}). {msg} Configure DEPENDENX_GITHUB_TOKEN for private repos or higher rate limits.")
        r.raise_for_status()
        return r.json()

    def repo(self, owner: str, name: str) -> dict:
        return self._get(f"/repos/{owner}/{name}")

    def branches(self, owner: str, name: str) -> list[str]:
        return [b["name"] for b in self._get(f"/repos/{owner}/{name}/branches", per_page=100)]

    def pulls(self, owner: str, name: str, state: str = "open") -> list[dict]:
        return [{"number": p["number"], "title": p["title"], "head": p["head"]["ref"], "base": p["base"]["ref"], "user": p["user"]["login"],
                 "url": p["html_url"]} for p in self._get(f"/repos/{owner}/{name}/pulls", state=state, per_page=50)]

    def pull(self, owner: str, name: str, number: int) -> dict:
        return self._get(f"/repos/{owner}/{name}/pulls/{number}")

    def compare(self, owner: str, name: str, base: str, head: str) -> tuple[list[FileChange], dict]:
        data = self._get(f"/repos/{owner}/{name}/compare/{base}...{head}")
        files = []
        for f in data.get("files", []):
            status = {"added": "added", "removed": "deleted", "renamed": "renamed"}.get(f["status"], "modified")
            files.append(FileChange(path=f["filename"], status=status, old_path=f.get("previous_filename"),
                                    additions=f.get("additions", 0), deletions=f.get("deletions", 0)))
        return files, {"base_sha": data.get("merge_base_commit", {}).get("sha"), "head_sha": (data.get("commits") or [{}])[-1].get("sha")}

    def download(self, owner: str, name: str, ref: str, dest: Path, max_bytes: int) -> None:
        r = self.client.get(f"/repos/{owner}/{name}/tarball/{ref}")
        if r.status_code != 200:
            raise SourceError(f"Could not download {owner}/{name}@{ref} from GitHub ({r.status_code}).")
        if len(r.content) > max_bytes:
            raise SourceError("Repository archive is too large")
        safe_extract_tar(io.BytesIO(r.content), dest, strip_top=True, max_bytes=max_bytes)
