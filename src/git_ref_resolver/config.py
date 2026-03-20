"""Configuration management for git-ref-resolver."""

from __future__ import annotations

import os
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import tomli_w

CONFIG_DIR = Path("~/.config/git-ref-resolver").expanduser()
CONFIG_PATH = CONFIG_DIR / "config.toml"

DEFAULT_CONFIG = {
    "default_branch": "main",
    "cache_dir": "~/.repos",
    "max_cache_age_days": 7,
    "search_folders": [],
    "repos": {},
}


@dataclass
class Config:
    default_branch: str = "main"
    cache_dir: Path = field(default_factory=lambda: Path("~/.repos").expanduser())
    max_cache_age_days: int = 7
    search_folders: list[Path] = field(default_factory=list)
    repos: dict[str, dict] = field(default_factory=dict)

    @classmethod
    def load(cls) -> Config:
        if not CONFIG_PATH.exists():
            return cls()
        with open(CONFIG_PATH, "rb") as f:
            data = tomllib.load(f)
        return cls(
            default_branch=data.get("default_branch", "main"),
            cache_dir=Path(data.get("cache_dir", "~/.repos")).expanduser(),
            max_cache_age_days=data.get("max_cache_age_days", 7),
            search_folders=[
                Path(p).expanduser() for p in data.get("search_folders", [])
            ],
            repos=data.get("repos", {}),
        )

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = {
            "default_branch": self.default_branch,
            "cache_dir": str(self.cache_dir),
            "max_cache_age_days": self.max_cache_age_days,
            "search_folders": [str(p) for p in self.search_folders],
            "repos": self.repos,
        }
        # Atomic write
        fd, tmp_path = tempfile.mkstemp(
            dir=CONFIG_DIR, suffix=".tmp", prefix="config_"
        )
        try:
            with os.fdopen(fd, "wb") as f:
                tomli_w.dump(data, f)
            os.replace(tmp_path, CONFIG_PATH)
        except BaseException:
            os.unlink(tmp_path)
            raise

    def get_repo(self, key: str) -> dict | None:
        """Look up a repo by owner/repo@branch key."""
        return self.repos.get(key)

    def set_repo(self, key: str, local_path: str) -> None:
        """Set a repo entry and persist."""
        self.repos[key] = {"local_path": local_path}
        self.save()

    def remove_repo(self, key: str) -> bool:
        """Remove a repo entry. Returns True if it existed."""
        if key in self.repos:
            del self.repos[key]
            self.save()
            return True
        return False
