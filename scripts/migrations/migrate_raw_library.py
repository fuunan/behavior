"""将旧版 data/files 上传原片迁移到项目内 raw/originals。

该脚本只复制仍由数据库引用的原片并更新相对 ``storage_key``，不会修改预处理产物、
分配记录或分析结果。重复运行是安全的。
"""
from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath
import shutil
import sqlite3


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _current_source(original_path: str) -> Path:
    source = Path(original_path)
    if source.is_file():
        return source
    normalized = original_path.replace("\\", "/")
    marker = "/data/files/"
    if marker in normalized.lower():
        offset = normalized.lower().index(marker) + 1
        candidate = PROJECT_ROOT.joinpath(*PurePosixPath(normalized[offset:]).parts)
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(original_path)


def migrate(database: Path, raw_root: Path) -> tuple[int, list[str]]:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        "SELECT id, original_path, relative_path, filename, upload_batch_id "
        "FROM raw_recordings "
        "WHERE source_kind = 'uploaded' "
        "AND (storage_key IS NULL OR storage_key = '')"
    ).fetchall()
    migrated = 0
    errors: list[str] = []
    try:
        for row in rows:
            try:
                source = _current_source(row["original_path"])
                relative_path = (
                    row["relative_path"] or row["filename"] or source.name
                ).replace("\\", "/").strip("/")
                batch = row["upload_batch_id"] or f"recording-{row['id']}"
                storage_key = (
                    PurePosixPath("originals", "legacy-upload", batch)
                    / PurePosixPath(relative_path)
                ).as_posix()
                destination = raw_root.joinpath(
                    *PurePosixPath(storage_key).parts
                ).resolve()
                if raw_root.resolve() not in destination.parents:
                    raise ValueError("目标路径超出 Raw 素材区")
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.is_file() or destination.stat().st_size != source.stat().st_size:
                    shutil.copy2(source, destination)
                connection.execute(
                    "UPDATE raw_recordings "
                    "SET storage_key = ?, original_path = ?, "
                    "display_name = COALESCE(NULLIF(display_name, ''), filename) "
                    "WHERE id = ?",
                    (storage_key, str(destination), row["id"]),
                )
                migrated += 1
            except Exception as error:
                errors.append(f"{row['id']}: {error}")
        connection.commit()
    finally:
        connection.close()
    return migrated, errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--database",
        type=Path,
        default=PROJECT_ROOT / "data" / "behaviorapp.db",
    )
    parser.add_argument(
        "--raw-root",
        type=Path,
        default=PROJECT_ROOT / "raw",
    )
    args = parser.parse_args()
    migrated, errors = migrate(args.database.resolve(), args.raw_root.resolve())
    print(f"migrated={migrated}")
    for error in errors:
        print(f"error={error}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
