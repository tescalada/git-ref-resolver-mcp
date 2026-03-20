# git-ref-resolver-mcp

An MCP server that resolves `git:` URI references found in markdown documentation to local file content, using a config file as a persistent registry.

## git: URI Format

```
git:owner/repo.git@branch/path/to/file
```

- `owner/repo` — GitHub owner and repository name
- `.git` — optional suffix
- `@branch` — branch name (falls back to `default_branch` in config, default `"main"`)
- `/path/to/file` — path to the file within the repo

Examples:
```
git:tescalada/somerepo.git@main/docs/guide.md
git:tescalada/somerepo@dev/src/lib.py
git:org/project.git/README.md              # branch defaults to "main"
```

## Installation

```bash
uv tool install git+https://github.com/tescalada/git-ref-resolver-mcp.git
```

## MCP Server Setup

### Claude Desktop

Add to your Claude Desktop `mcpServers` config:

```json
{
  "mcpServers": {
    "git-ref-resolver": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/tescalada/git-ref-resolver-mcp.git", "git-ref-resolver-mcp"]
    }
  }
}
```

### Claude Code

```bash
claude mcp add --scope user git-ref-resolver -- uvx --from "git+https://github.com/tescalada/git-ref-resolver-mcp.git" git-ref-resolver-mcp
```

## MCP Tools

### `resolve(ref)`
Resolves a `git:` URI to local file content. Checks the local registry and search folders only — **no network access**. Returns `"found"` with content and local path, or `"missing"` with the clone URL.

### `fetch(ref)`
Fetches the content of a `git:` URI. Checks registry, then search folders, then clones to local cache if needed. **Always returns file content** if the repo and path exist. If the cached repo is older than `max_cache_age_days`, pulls before reading.

### `set_repo_path(owner_repo, branch, local_path)`
Registers or updates a local path for a repo+branch in the config. Use after discovering or cloning a repo so future lookups are instant.

## CLI

```bash
git-ref-resolver list                                        # show all registry entries
git-ref-resolver set owner/repo@branch /path/to/local/clone  # add/update an entry
git-ref-resolver remove owner/repo@branch                    # remove an entry
git-ref-resolver refresh owner/repo@branch                   # pull latest
git-ref-resolver scan                                        # scan search_folders from config
git-ref-resolver scan ~/some/other/folder                    # scan a specific folder
```

## Config

Located at `~/.config/git-ref-resolver/config.toml`:

```toml
default_branch = "main"
cache_dir = "~/.repos"
max_cache_age_days = 7
search_folders = [
  "~/code",
  "~/projects",
]

[repos]
# Managed automatically, but can be edited manually.
# Key is always "owner/repo@branch"
# "tescalada/somerepo@main" = { local_path = "~/code/tescalada/somerepo" }
# "tescalada/somerepo@dev" = { local_path = "~/code/tescalada/somerepo-dev" }
```

## For Agents

When you encounter a `git:` URI reference in documentation (e.g. `git:owner/repo.git@branch/path/to/file`), call the `fetch` tool to resolve it. This is the intended mechanism for cross-repo documentation references — the server handles registry lookup, local search, and cloning transparently.
