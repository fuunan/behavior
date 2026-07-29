"""重定位迁移后数据库和工作流 JSON 中的旧项目绝对路径。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _replace_text(value: str, old_root: Path, new_root: Path) -> str:
    result = value
    pairs = [
        (str(old_root), str(new_root)),
        (old_root.as_posix(), new_root.as_posix()),
    ]
    for old, new in pairs:
        result = result.replace(old, new)
    return result


def _replace_value(value: Any, old_root: Path, new_root: Path) -> Any:
    if isinstance(value, str):
        return _replace_text(value, old_root, new_root)
    if isinstance(value, list):
        return [_replace_value(item, old_root, new_root) for item in value]
    if isinstance(value, dict):
        return {
            key: _replace_value(item, old_root, new_root)
            for key, item in value.items()
        }
    return value


def rebase_database(
    database: Path, old_root: Path, new_root: Path
) -> int:
    connection = sqlite3.connect(database)
    changed = 0
    try:
        tables = [
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        for table in tables:
            columns = connection.execute(
                f'PRAGMA table_info("{table}")'
            ).fetchall()
            if not columns:
                continue
            id_column = next(
                (item[1] for item in columns if item[5]), "rowid"
            )
            for _, column, sql_type, *_ in columns:
                normalized_type = str(sql_type or "").upper()
                if not any(
                    token in normalized_type
                    for token in ("CHAR", "TEXT", "JSON")
                ):
                    continue
                rows = connection.execute(
                    f'SELECT "{id_column}", "{column}" FROM "{table}" '
                    f'WHERE "{column}" IS NOT NULL'
                ).fetchall()
                for row_id, raw_value in rows:
                    updated = raw_value
                    if "JSON" in normalized_type:
                        try:
                            parsed = json.loads(raw_value)
                            replaced = _replace_value(
                                parsed, old_root, new_root
                            )
                            updated = json.dumps(
                                replaced, ensure_ascii=False
                            )
                        except (TypeError, json.JSONDecodeError):
                            updated = _replace_text(
                                str(raw_value), old_root, new_root
                            )
                    else:
                        updated = _replace_text(
                            str(raw_value), old_root, new_root
                        )
                    if updated != raw_value:
                        connection.execute(
                            f'UPDATE "{table}" SET "{column}" = ? '
                            f'WHERE "{id_column}" = ?',
                            (updated, row_id),
                        )
                        changed += 1
        connection.commit()
    finally:
        connection.close()
    return changed


def rebase_json_files(
    data_root: Path, old_root: Path, new_root: Path
) -> int:
    changed = 0
    for path in data_root.rglob("*.json"):
        try:
            raw = path.read_text(encoding="utf-8")
            value = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        replaced = _replace_value(value, old_root, new_root)
        if replaced != value:
            temporary = path.with_suffix(path.suffix + ".tmp")
            temporary.write_text(
                json.dumps(replaced, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(path)
            changed += 1
    return changed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--old-root", type=Path, required=True)
    parser.add_argument("--new-root", type=Path, default=PROJECT_ROOT)
    parser.add_argument(
        "--database",
        type=Path,
        default=PROJECT_ROOT / "data" / "behaviorapp.db",
    )
    args = parser.parse_args()
    old_root = args.old_root
    new_root = args.new_root.resolve()
    database_changes = rebase_database(
        args.database.resolve(), old_root, new_root
    )
    json_changes = rebase_json_files(
        new_root / "data", old_root, new_root
    )
    print(f"database_fields={database_changes}")
    print(f"json_files={json_changes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
