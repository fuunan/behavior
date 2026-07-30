"""Explicit BehaviorApp database migration and recovery command."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from backend.app.database_migrations import (
    DatabaseMigrationError,
    backup_sqlite_database,
    inspect_database,
    restore_sqlite_database,
    stamp_compatible_database,
    upgrade_database,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit, migrate, back up, or restore a BehaviorApp database."
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    for name in ("status", "upgrade", "stamp-compatible"):
        command_parser = subcommands.add_parser(name)
        command_parser.add_argument("--database-url", required=True)

    backup = subcommands.add_parser("backup")
    backup.add_argument("--source", type=Path, required=True)
    backup.add_argument("--destination", type=Path, required=True)

    restore = subcommands.add_parser("restore")
    restore.add_argument("--backup", type=Path, required=True)
    restore.add_argument("--destination", type=Path, required=True)
    restore.add_argument("--overwrite", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "status":
            result = inspect_database(args.database_url)
        elif args.command == "upgrade":
            result = upgrade_database(args.database_url)
        elif args.command == "stamp-compatible":
            result = stamp_compatible_database(args.database_url)
        elif args.command == "backup":
            result = backup_sqlite_database(args.source, args.destination)
        else:
            result = restore_sqlite_database(
                args.backup, args.destination, overwrite=args.overwrite
            )
    except DatabaseMigrationError as error:
        print(json.dumps({"ok": False, "code": error.code, "message": str(error)}))
        return 2

    payload = asdict(result)
    payload = {
        key: str(value) if isinstance(value, Path) else value
        for key, value in payload.items()
    }
    print(json.dumps({"ok": True, "result": payload}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
