"""MCP server for git-ref-resolver."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .config import Config
from .resolver import fetch_git_ref, resolve_git_ref

mcp = FastMCP("git-ref-resolver")


@mcp.tool()
def resolve(ref: str) -> dict:
    """Resolves a git: URI of the form `git:owner/repo.git@branch/path/to/file` to local file content.

    Checks the local registry and search folders only — no network access.
    Returns status 'found' with content and local_path, or 'missing' with the
    clone URL if not available locally. Call this when you encounter a git: URI
    in documentation and want to read the referenced file.
    """
    result = resolve_git_ref(ref)
    return {
        "status": result.status,
        "content": result.content,
        "local_path": result.local_path,
        "clone_url": result.clone_url,
    }


@mcp.tool()
def fetch(ref: str) -> dict:
    """Fetches the content of a git: URI of the form `git:owner/repo.git@branch/path/to/file`.

    Checks the local registry first, then search folders, then clones to the
    local cache if needed. Always returns file content if the repo and path exist.
    Call this when you need to read a git: URI reference and are willing to
    download the repo if it isn't cached locally.
    """
    result = fetch_git_ref(ref)
    return {
        "status": result.status,
        "content": result.content,
        "local_path": result.local_path,
        "clone_url": result.clone_url,
    }


@mcp.tool()
def set_repo_path(owner_repo: str, branch: str, local_path: str) -> dict:
    """Registers or updates a local path for a given repo and branch in the config.

    Use this after discovering or cloning a repo so future lookups are instant.
    owner_repo should be in the form 'owner/repo', e.g. 'tescalada/somerepo'.
    """
    config = Config.load()
    key = f"{owner_repo}@{branch}"
    config.set_repo(key, local_path)
    return {"status": "ok", "key": key, "local_path": local_path}


def main():
    mcp.run()


if __name__ == "__main__":
    main()
