"""CLI for git-ref-resolver."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import Config
from .resolver import refresh_repo, scan_folders


def cmd_list(args: argparse.Namespace) -> None:
    config = Config.load()
    if not config.repos:
        print("No repos registered.")
        return
    for key, entry in sorted(config.repos.items()):
        local_path = Path(entry["local_path"]).expanduser()
        exists = local_path.exists()
        flag = "" if exists else " [MISSING]"
        print(f"  {key} -> {entry['local_path']}{flag}")


def cmd_set(args: argparse.Namespace) -> None:
    config = Config.load()
    key = args.key
    local_path = args.path
    config.set_repo(key, local_path)
    print(f"Set {key} -> {local_path}")


def cmd_remove(args: argparse.Namespace) -> None:
    config = Config.load()
    if config.remove_repo(args.key):
        print(f"Removed {args.key}")
    else:
        print(f"Not found: {args.key}")
        sys.exit(1)


def cmd_refresh(args: argparse.Namespace) -> None:
    if refresh_repo(args.key):
        print(f"Refreshed {args.key}")
    else:
        print(f"Failed to refresh {args.key} (not found or error)")
        sys.exit(1)


def cmd_scan(args: argparse.Namespace) -> None:
    folders = None
    if args.folder:
        folders = [Path(args.folder)]
    registered = scan_folders(folders)
    if registered:
        print(f"Registered {len(registered)} repo(s):")
        for key in registered:
            print(f"  {key}")
    else:
        print("No new repos found.")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="git-ref-resolver",
        description="Manage git-ref-resolver registry",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="Show all registry entries")

    p_set = sub.add_parser("set", help="Add or update an entry")
    p_set.add_argument("key", help="owner/repo@branch")
    p_set.add_argument("path", help="Local path to the checkout")

    p_rm = sub.add_parser("remove", help="Remove an entry")
    p_rm.add_argument("key", help="owner/repo@branch")

    p_refresh = sub.add_parser("refresh", help="Pull latest for an entry")
    p_refresh.add_argument("key", help="owner/repo@branch")

    p_scan = sub.add_parser("scan", help="Scan folders and register repos")
    p_scan.add_argument("folder", nargs="?", help="Specific folder to scan")

    args = parser.parse_args()

    commands = {
        "list": cmd_list,
        "set": cmd_set,
        "remove": cmd_remove,
        "refresh": cmd_refresh,
        "scan": cmd_scan,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
