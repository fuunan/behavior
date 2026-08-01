"""Strict, read-only resolution of files registered in the artifact registry."""
from __future__ import annotations

import asyncio
import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Iterable, Mapping

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.artifact import Artifact, ArtifactBinding
from backend.app.storage.local import LocalFileStore


class ArtifactResolutionError(ValueError):
    """Stable failure raised when an Artifact or legacy source is unreadable."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ResolvedArtifactSource:
    """An immutable readable path and the evidence used to select it."""

    path: Path
    source_kind: str
    artifact_id: int | None
    artifact_uid: str | None
    artifact_type: str | None
    artifact_key: str | None
    binding_id: int | None
    provenance: Mapping[str, Any]


_SUBJECT_COLUMNS = {
    "preprocess_output": ArtifactBinding.preprocess_output_id,
    "observation_unit": ArtifactBinding.observation_unit_id,
    "analysis_result": ArtifactBinding.analysis_result_id,
    "figure_artifact": ArtifactBinding.figure_artifact_id,
}


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, list | tuple):
        return tuple(_freeze(item) for item in value)
    return value


def _provenance(value: Mapping[str, Any] | None) -> Mapping[str, Any]:
    return _freeze(dict(value or {}))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_regular_file(path: Path) -> bool:
    """Reject symlinks and Windows reparse points as non-ordinary files."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    if not stat.S_ISREG(info.st_mode):
        return False
    return not bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _validate_legacy_path(legacy_path: str | Path | None) -> Path:
    if legacy_path is None or not str(legacy_path):
        raise ArtifactResolutionError("legacy_missing", "没有可读取的兼容旧路径")
    path = Path(legacy_path)
    if not path.exists():
        raise ArtifactResolutionError("legacy_missing", "兼容旧路径对应的文件不存在")
    if not _is_regular_file(path):
        raise ArtifactResolutionError("legacy_not_regular_file", "兼容旧路径不是普通文件")
    try:
        with path.open("rb"):
            pass
    except OSError as exc:
        raise ArtifactResolutionError("legacy_unreadable", "兼容旧路径不可读取") from exc
    return path


def _validate_artifact_file(artifact: Artifact, store: LocalFileStore) -> Path:
    if artifact.status != "ready":
        raise ArtifactResolutionError("artifact_not_ready", "Artifact 尚未就绪")
    if artifact.invalidated_at is not None:
        raise ArtifactResolutionError("artifact_invalidated", "Artifact 已失效")
    if artifact.storage_backend != "local":
        raise ArtifactResolutionError("unsupported_storage_backend", "Artifact 不是本地存储")
    if not artifact.storage_key:
        raise ArtifactResolutionError("invalid_storage_key", "Artifact 缺少 storage key")
    try:
        path = store.get_path(artifact.storage_key)
    except ValueError as exc:
        code = str(exc)
        if code not in {"invalid_storage_key", "storage_escape"}:
            code = "invalid_storage_key"
        raise ArtifactResolutionError(code, "Artifact storage key 不安全") from exc
    if path is None:
        raise ArtifactResolutionError("artifact_missing", "Artifact 文件不存在")
    if not _is_regular_file(path):
        raise ArtifactResolutionError("artifact_not_regular_file", "Artifact 不是普通文件")
    try:
        byte_size = path.stat().st_size
        digest = _sha256(path)
    except OSError as exc:
        raise ArtifactResolutionError("artifact_unreadable", "Artifact 文件不可读取") from exc
    if artifact.byte_size != byte_size:
        raise ArtifactResolutionError("artifact_size_mismatch", "Artifact 文件大小校验失败")
    if artifact.sha256 != digest:
        raise ArtifactResolutionError("artifact_checksum_mismatch", "Artifact SHA-256 校验失败")
    return path


async def validate_artifact_record(
    artifact: Artifact,
    store: LocalFileStore,
    *,
    legacy_path: str | Path | None = None,
) -> ResolvedArtifactSource:
    """Validate one already-selected Artifact record.

    Used by consumers that select an artifact from immutable provenance rather
    than from a subject binding (for example a manifest analysis revision).
    """
    try:
        path = await asyncio.to_thread(_validate_artifact_file, artifact, store)
    except ArtifactResolutionError:
        raise
    except Exception as error:
        if legacy_path is not None:
            path = await asyncio.to_thread(_validate_legacy_path, legacy_path)
            return ResolvedArtifactSource(
                path=path,
                source_kind="legacy_path",
                provenance=_provenance({"resolver": "legacy_path"}),
            )
        raise error
    provenance = dict(artifact.provenance_json or {})
    return ResolvedArtifactSource(
        path=path,
        source_kind="artifact",
        artifact_id=artifact.id,
        artifact_uid=artifact.artifact_uid,
        artifact_type=artifact.artifact_type,
        binding_id=None,
        artifact_key=str(provenance.get("artifact_key")) if provenance.get("artifact_key") is not None else None,
        provenance=_provenance(provenance),
    )


def _normalized_types(artifact_types: Iterable[str] | str) -> tuple[str, ...]:
    values = (artifact_types,) if isinstance(artifact_types, str) else artifact_types
    try:
        types = tuple(sorted({str(item) for item in values if str(item)}))
    except TypeError as exc:
        raise ArtifactResolutionError(
            "invalid_artifact_types", "必须提供允许的 Artifact 类型"
        ) from exc
    if not types:
        raise ArtifactResolutionError("invalid_artifact_types", "必须提供允许的 Artifact 类型")
    return types


async def resolve_artifact(
    db: AsyncSession,
    store: LocalFileStore,
    *,
    subject_kind: str,
    subject_id: int,
    artifact_types: Iterable[str] | str,
    artifact_key: str | None = None,
    legacy_path: str | Path | None = None,
) -> ResolvedArtifactSource:
    """Resolve one typed Artifact binding, or a checked legacy path if none exists.

    A broken related binding is authoritative: it raises a stable error and is
    never silently replaced with the legacy carrier.
    """
    subject_column = _SUBJECT_COLUMNS.get(subject_kind)
    if subject_column is None:
        raise ArtifactResolutionError("invalid_subject_kind", "不支持的 Artifact 绑定主体类型")
    if not isinstance(subject_id, int) or isinstance(subject_id, bool) or subject_id <= 0:
        raise ArtifactResolutionError("invalid_subject_id", "Artifact 绑定主体 ID 无效")
    if artifact_key is not None and not isinstance(artifact_key, str):
        raise ArtifactResolutionError("invalid_artifact_key", "Artifact provenance key 无效")
    types = _normalized_types(artifact_types)

    result = await db.execute(
        select(ArtifactBinding, Artifact)
        .join(Artifact, Artifact.id == ArtifactBinding.artifact_id)
        .where(subject_column == subject_id, Artifact.artifact_type.in_(types))
    )
    candidates = [
        (binding, artifact)
        for binding, artifact in result.all()
        if artifact_key is None
        or str((artifact.provenance_json or {}).get("artifact_key") or "") == artifact_key
    ]
    if not candidates:
        path = await asyncio.to_thread(_validate_legacy_path, legacy_path)
        return ResolvedArtifactSource(
            path=path,
            source_kind="legacy_path",
            artifact_id=None,
            artifact_uid=None,
            artifact_type=None,
            artifact_key=None,
            binding_id=None,
            provenance=_provenance({"resolver": "legacy_path"}),
        )
    if len(candidates) != 1:
        raise ArtifactResolutionError("artifact_binding_ambiguous", "存在多个匹配的 Artifact 绑定")

    binding, artifact = candidates[0]
    path = await asyncio.to_thread(_validate_artifact_file, artifact, store)
    provenance = dict(artifact.provenance_json or {})
    return ResolvedArtifactSource(
        path=path,
        source_kind="artifact",
        artifact_id=artifact.id,
        artifact_uid=artifact.artifact_uid,
        artifact_type=artifact.artifact_type,
        artifact_key=(
            str(provenance["artifact_key"])
            if provenance.get("artifact_key") is not None
            else None
        ),
        binding_id=binding.id,
        provenance=_provenance(provenance),
    )
