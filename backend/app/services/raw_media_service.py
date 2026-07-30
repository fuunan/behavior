"""Raw 素材登记、来源解析与引用删除保护边界。"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import shutil
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from backend.app.models.preprocessing import (
    PreprocessOutput, RawRecording,
)
from backend.app.models.project import Project
from backend.app.services.preprocessing_support import (
    PreprocessingContext, VIDEO_SUFFIXES, _inspect_video,
    _safe_relative_path, _sha256, _strip_selected_root,
)


class RawMediaService:
    """管理 Raw 素材生命周期，不处理变换、产物或实验语义。"""

    def __init__(self, context: PreprocessingContext):
        self.context = context
        self.db = context.db
        self.store = context.store
        self.raw_library_root = context.raw_library_root
    def recording_path(self, recording: RawRecording) -> Path:
        """解析可随项目整体移动的原始录像路径。"""
        if recording.storage_key:
            relative = _safe_relative_path(recording.storage_key)
            path = self.raw_library_root.joinpath(
                *PurePosixPath(relative).parts
            ).resolve()
            if (
                path != self.raw_library_root
                and self.raw_library_root not in path.parents
            ):
                raise ValueError("Raw 素材路径超出项目素材区")
            return path
        return Path(recording.original_path).expanduser().resolve()

    async def register_recordings(
        self,
        project_id: int,
        paths: list[str],
        *,
        relative_paths: list[str] | None = None,
        source_kind: str = "linked",
        upload_batch_id: str | None = None,
        storage_keys: list[str] | None = None,
        acquisition_id: int | None = None,
    ) -> list[RawRecording]:
        project = await self.db.get(Project, project_id)
        if project is None:
            raise ValueError("项目不存在")
        recordings = []
        if relative_paths is not None and len(relative_paths) != len(paths):
            raise ValueError("视频文件与相对路径数量不一致")
        if storage_keys is not None and len(storage_keys) != len(paths):
            raise ValueError("视频文件与素材库存储键数量不一致")
        for index, raw_path in enumerate(paths):
            path = Path(raw_path).expanduser().resolve()
            if not path.is_file():
                raise ValueError(f"录像文件不存在: {path}")
            if path.suffix.lower() not in VIDEO_SUFFIXES:
                raise ValueError(f"不支持的视频格式: {path.suffix}")
            existing = await self.db.execute(
                select(RawRecording).where(
                    RawRecording.project_id == project_id,
                    (
                        RawRecording.storage_key
                        == _safe_relative_path(storage_keys[index])
                        if storage_keys is not None
                        else RawRecording.original_path == str(path)
                    ),
                )
            )
            recording = existing.scalar_one_or_none()
            relative_path = (
                _safe_relative_path(relative_paths[index])
                if relative_paths is not None else path.name
            )
            storage_key = (
                _safe_relative_path(storage_keys[index])
                if storage_keys is not None else ""
            )
            if recording is None:
                media = await asyncio.to_thread(_inspect_video, path)
                checksum = await asyncio.to_thread(_sha256, path)
                recording = RawRecording(
                    project_id=project_id,
                    original_path=str(path),
                    filename=path.name,
                    relative_path=relative_path,
                    source_kind=source_kind,
                    upload_batch_id=upload_batch_id,
                    acquisition_id=acquisition_id,
                    storage_key=storage_key,
                    display_name=path.name,
                    file_size=path.stat().st_size,
                    checksum=checksum,
                    media_info=media,
                    status="inspected",
                )
                self.db.add(recording)
                await self.db.flush()
            elif not recording.relative_path:
                recording.relative_path = relative_path
            if acquisition_id is not None:
                recording.acquisition_id = acquisition_id
            recordings.append(recording)
        return recordings

    async def upload_recordings(
        self,
        project_id: int,
        files: list[Any],
        relative_paths: list[str],
    ) -> list[RawRecording]:
        if await self.db.get(Project, project_id) is None:
            raise ValueError("项目不存在")
        if not files or len(files) != len(relative_paths):
            raise ValueError("视频文件与相对路径数量不一致")
        normalized_paths = _strip_selected_root(relative_paths)
        for relative_path in normalized_paths:
            suffix = PurePosixPath(relative_path).suffix.lower()
            if suffix not in VIDEO_SUFFIXES:
                raise ValueError(f"不支持的视频格式: {suffix}")

        batch_id = uuid4().hex
        now = datetime.now(timezone.utc)
        batch_key = f"originals/{now:%Y/%m}/{batch_id}"
        batch_root = self.raw_library_root.joinpath(
            *PurePosixPath(batch_key).parts
        ).resolve()
        batch_root.mkdir(parents=True, exist_ok=True)
        stored_paths: list[str] = []
        storage_keys: list[str] = []
        try:
            for upload, relative_path in zip(files, normalized_paths):
                destination = batch_root.joinpath(
                    *PurePosixPath(relative_path).parts
                ).resolve()
                if batch_root not in destination.parents:
                    raise ValueError("上传相对路径超出 Raw 素材区")
                destination.parent.mkdir(parents=True, exist_ok=True)
                stored_paths.append(str(destination))
                storage_keys.append(
                    f"{batch_key}/{relative_path}"
                )
                with destination.open("wb") as handle:
                    while chunk := await upload.read(1024 * 1024):
                        handle.write(chunk)
                await upload.close()
                if destination.stat().st_size <= 0:
                    raise ValueError(f"视频文件为空: {relative_path}")
            return await self.register_recordings(
                project_id,
                stored_paths,
                relative_paths=normalized_paths,
                source_kind="uploaded",
                upload_batch_id=batch_id,
                storage_keys=storage_keys,
            )
        except Exception:
            for raw_path in stored_paths:
                path = Path(raw_path)
                if path.is_file() and batch_root in path.resolve().parents:
                    path.unlink()
            raise

    async def list_recordings(
        self,
        project_id: int | None = None,
        *,
        include_deleted: bool = False,
        query_text: str = "",
    ) -> list[RawRecording]:
        query = select(RawRecording).order_by(RawRecording.id.desc())
        if project_id is not None:
            query = query.where(RawRecording.project_id == project_id)
        if not include_deleted:
            query = query.where(RawRecording.status != "deleted")
        if query_text.strip():
            token = f"%{query_text.strip()}%"
            query = query.where(
                RawRecording.display_name.ilike(token)
                | RawRecording.relative_path.ilike(token)
                | RawRecording.notes.ilike(token)
            )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def sync_library(
        self,
        project_id: int,
        *,
        acquisition_id: int | None = None,
    ) -> list[RawRecording]:
        """登记 raw/originals 中尚未进入数据库的原片，不复制或改写文件。"""
        originals = (self.raw_library_root / "originals").resolve()
        originals.mkdir(parents=True, exist_ok=True)
        paths = sorted(
            path for path in originals.rglob("*")
            if path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES
        )
        if not paths:
            return []
        relative_paths = [
            path.relative_to(originals).as_posix() for path in paths
        ]
        storage_keys = [
            path.relative_to(self.raw_library_root).as_posix()
            for path in paths
        ]
        existing_result = await self.db.execute(select(RawRecording))
        existing_recordings = list(existing_result.scalars().all())
        by_storage_key = {
            item.storage_key: item
            for item in existing_recordings
            if item.storage_key
        }
        stale_by_signature: dict[tuple[str, int], list[RawRecording]] = {}
        for item in existing_recordings:
            if item.status == "deleted":
                continue
            try:
                path_exists = self.recording_path(item).is_file()
            except (OSError, ValueError):
                path_exists = False
            if path_exists:
                continue
            stale_by_signature.setdefault(
                (item.filename, int(item.file_size or 0)), []
            ).append(item)

        recordings: list[RawRecording] = []
        for path, relative_path, storage_key in zip(
            paths, relative_paths, storage_keys
        ):
            exact = by_storage_key.get(storage_key)
            if exact is not None:
                # original_path is a compatibility/diagnostic field. Keep it
                # canonical as well so a moved application never displays a
                # stale or mojibake absolute path.
                if exact.original_path != str(path):
                    exact.original_path = str(path)
                if exact.relative_path != relative_path:
                    exact.relative_path = relative_path
                if acquisition_id is not None:
                    exact.acquisition_id = acquisition_id
                continue

            # Older Windows imports could replace non-ASCII directory names
            # before they reached SQLite. Repair a uniquely identifiable,
            # unreadable record in place instead of creating a duplicate Raw
            # asset and losing its stable lineage ID.
            signature = (path.name, int(path.stat().st_size))
            stale = stale_by_signature.get(signature, [])
            if len(stale) == 1:
                repaired = stale[0]
                repaired.original_path = str(path)
                repaired.relative_path = relative_path
                repaired.storage_key = storage_key
                repaired.source_kind = "library_import"
                repaired.upload_batch_id = "library-sync-repaired"
                repaired.status = "inspected"
                if acquisition_id is not None:
                    repaired.acquisition_id = acquisition_id
                recordings.append(repaired)
                by_storage_key[storage_key] = repaired
                stale_by_signature[signature] = []
                continue

            try:
                recordings.extend(await self.register_recordings(
                    project_id,
                    [str(path)],
                    relative_paths=[relative_path],
                    source_kind="library_import",
                    upload_batch_id="library-sync",
                    storage_keys=[storage_key],
                    acquisition_id=acquisition_id,
                ))
            except ValueError:
                # 目录同步不因一份损坏或不完整的视频放弃已检查的其他素材。
                continue
        return recordings

    async def update_recording(
        self, recording_id: int, changes: dict[str, Any]
    ) -> RawRecording:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("Raw 素材不存在")
        for field in ("display_name", "captured_at", "notes", "tags"):
            if field in changes and changes[field] is not None:
                value = changes[field]
                if field == "tags":
                    value = sorted({
                        str(item).strip() for item in value
                        if str(item).strip()
                    })
                setattr(recording, field, value)
        await self.db.flush()
        return recording

    async def delete_recording(self, recording_id: int) -> RawRecording:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("Raw 素材不存在")
        output_count = int((await self.db.execute(
            select(func.count(PreprocessOutput.id)).where(
                PreprocessOutput.recording_id == recording_id
            )
        )).scalar_one())
        if output_count:
            raise ValueError(
                f"该原片已有 {output_count} 个预处理子单元，"
                "为保证小鼠实验溯源关系，不能删除原文件"
            )
        path = self.recording_path(recording)
        if recording.storage_key and path.is_file():
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            trash_key = (
                f"trash/{timestamp}/{recording.id}/"
                f"{PurePosixPath(recording.storage_key).name}"
            )
            destination = self.raw_library_root.joinpath(
                *PurePosixPath(trash_key).parts
            ).resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.move, str(path), str(destination))
            recording.storage_key = trash_key
            recording.original_path = str(destination)
        recording.status = "deleted"
        await self.db.flush()
        return recording
