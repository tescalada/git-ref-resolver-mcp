"""Core resolution logic for git: URI references."""

from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from dulwich import porcelain
from dulwich.repo import Repo

from .config import Config

# Pattern: git:owner/repo.git@branch/path/to/file
# The .git suffix and @branch are optional in the URI
REF_PATTERN = re.compile(
    r"^git:(?P<owner>[^/]+)/(?P<repo>[^/.@]+)(?:\.git)?(?:@(?P<branch>[^/]+))?/(?P<path>.+)$"
)


@dataclass
class ParsedRef:
    owner: str
    repo: str
    branch: str
    path: str

    @property
    def owner_repo(self) -> str:
        return f"{self.owner}/{self.repo}"

    @property
    def key(self) -> str:
        return f"{self.owner}/{self.repo}@{self.branch}"

    @property
    def clone_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}.git"


@dataclass
class ResolveResult:
    status: str  # "found" or "missing"
    content: str | None = None
    local_path: str | None = None
    clone_url: str | None = None


def parse_ref(ref: str, default_branch: str = "main") -> ParsedRef:
    """Parse a git: URI into components."""
    m = REF_PATTERN.match(ref)
    if not m:
        raise ValueError(
            f"Invalid git: URI format: {ref!r}. "
            "Expected: git:owner/repo.git@branch/path/to/file"
        )
    return ParsedRef(
        owner=m.group("owner"),
        repo=m.group("repo"),
        branch=m.group("branch") or default_branch,
        path=m.group("path"),
    )


def _read_file_from_path(base_path: Path, file_path: str) -> str | None:
    """Read a file relative to a repo root, return None if not found."""
    full = base_path / file_path
    if full.is_file():
        return full.read_text()
    return None


def _get_remote_url(repo_path: Path) -> str | None:
    """Get the origin remote URL from a dulwich repo."""
    try:
        r = Repo(str(repo_path))
        config = r.get_config()
        url = config.get((b"remote", b"origin"), b"url")
        return url.decode() if url else None
    except Exception:
        return None


def _matches_repo(repo_path: Path, owner: str, repo: str) -> bool:
    """Check if a local repo matches the expected owner/repo by remote URL."""
    url = _get_remote_url(repo_path)
    if not url:
        return False
    # Normalize URL for comparison
    normalized = url.rstrip("/")
    if normalized.endswith(".git"):
        normalized = normalized[:-4]
    expected_suffix = f"{owner}/{repo}"
    return normalized.endswith(expected_suffix)


def _get_current_branch(repo_path: Path) -> str | None:
    """Get the current branch name of a repo."""
    try:
        r = Repo(str(repo_path))
        ref = r.refs.get_symrefs().get(b"HEAD")
        if ref and ref.startswith(b"refs/heads/"):
            return ref[len(b"refs/heads/"):].decode()
        return None
    except Exception:
        return None


def _scan_folder_for_repo(
    folder: Path, parsed: ParsedRef
) -> Path | None:
    """Scan a folder for a matching git checkout."""
    if not folder.is_dir():
        return None
    for entry in folder.iterdir():
        if not entry.is_dir():
            continue
        git_dir = entry / ".git"
        if not git_dir.exists():
            continue
        if _matches_repo(entry, parsed.owner, parsed.repo):
            branch = _get_current_branch(entry)
            if branch == parsed.branch:
                return entry
    return None


def resolve_git_ref(ref: str, config: Config | None = None) -> ResolveResult:
    """Resolve a git: URI using config lookup and search folders only (no network)."""
    if config is None:
        config = Config.load()

    parsed = parse_ref(ref, config.default_branch)

    # Step 1: Config lookup
    entry = config.get_repo(parsed.key)
    if entry:
        local_path = Path(entry["local_path"]).expanduser()
        content = _read_file_from_path(local_path, parsed.path)
        if content is not None:
            return ResolveResult(
                status="found", content=content, local_path=str(local_path)
            )

    # Step 2: Search folders scan
    for folder in config.search_folders:
        match = _scan_folder_for_repo(folder, parsed)
        if match:
            config.set_repo(parsed.key, str(match))
            content = _read_file_from_path(match, parsed.path)
            if content is not None:
                return ResolveResult(
                    status="found", content=content, local_path=str(match)
                )

    return ResolveResult(status="missing", clone_url=parsed.clone_url)


def fetch_git_ref(ref: str, config: Config | None = None) -> ResolveResult:
    """Fetch a git: URI, cloning if necessary."""
    if config is None:
        config = Config.load()

    # Try local resolution first
    result = resolve_git_ref(ref, config)
    if result.status == "found":
        return result

    parsed = parse_ref(ref, config.default_branch)

    # Step 3: Clone to cache
    cache_path = config.cache_dir / parsed.owner / f"{parsed.repo}@{parsed.branch}"

    if cache_path.exists():
        # Check age and pull if stale
        _pull_if_stale(cache_path, config.max_cache_age_days)
    else:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        porcelain.clone(
            parsed.clone_url,
            str(cache_path),
            depth=1,
            branch=parsed.branch.encode(),
        )

    config.set_repo(parsed.key, str(cache_path))
    content = _read_file_from_path(cache_path, parsed.path)
    if content is not None:
        return ResolveResult(
            status="found", content=content, local_path=str(cache_path)
        )

    return ResolveResult(status="missing", clone_url=parsed.clone_url)


def _pull_if_stale(repo_path: Path, max_age_days: int) -> None:
    """Pull if the repo cache is older than max_age_days."""
    # Use the mtime of .git/FETCH_HEAD or .git/HEAD as a proxy
    fetch_head = repo_path / ".git" / "FETCH_HEAD"
    head = repo_path / ".git" / "HEAD"
    marker = fetch_head if fetch_head.exists() else head

    if marker.exists():
        age_days = (time.time() - marker.stat().st_mtime) / 86400
        if age_days < max_age_days:
            return

    try:
        porcelain.pull(str(repo_path), "origin")
    except Exception:
        pass  # Best-effort pull


def refresh_repo(key: str, config: Config | None = None) -> bool:
    """Pull latest for a registered repo. Returns True on success."""
    if config is None:
        config = Config.load()

    entry = config.get_repo(key)
    if not entry:
        return False

    local_path = Path(entry["local_path"]).expanduser()
    if not local_path.exists():
        return False

    try:
        porcelain.pull(str(local_path), "origin")
        return True
    except Exception:
        return False


def scan_folders(
    folders: list[Path] | None = None, config: Config | None = None
) -> list[str]:
    """Scan folders for git repos, register them. Returns list of keys registered."""
    if config is None:
        config = Config.load()

    if folders is None:
        folders = config.search_folders

    registered = []
    for folder in folders:
        folder = folder.expanduser()
        if not folder.is_dir():
            continue
        for entry in folder.iterdir():
            if not entry.is_dir():
                continue
            git_dir = entry / ".git"
            if not git_dir.exists():
                continue
            url = _get_remote_url(entry)
            if not url:
                continue
            # Extract owner/repo from URL
            normalized = url.rstrip("/")
            if normalized.endswith(".git"):
                normalized = normalized[:-4]
            parts = normalized.split("/")
            if len(parts) < 2:
                continue
            owner = parts[-2]
            # Handle github.com:owner/repo SSH format
            if ":" in owner:
                owner = owner.split(":")[-1]
            repo = parts[-1]
            branch = _get_current_branch(entry)
            if branch:
                key = f"{owner}/{repo}@{branch}"
                if key not in config.repos:
                    config.set_repo(key, str(entry))
                    registered.append(key)

    return registered
