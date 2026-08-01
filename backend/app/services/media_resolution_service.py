"""Resolve assigned experiment media without depending on API route modules.

The application currently has several compatible media sources: preprocessing
outputs, ObservationUnit metadata, the unified workflow manifest, and the
legacy Barnes manifest materialized into ObservationUnit metadata.  This
module is the single application boundary for turning those references into a
readable local media source.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.experiment import ObservationUnit
from backend.app.models.preprocessing import (
    AssetAssignment,
    PreprocessOutput,
    RawRecording,
)
from backend.app.services.preprocessing_service import (
    PreprocessingServices,
    _preview_frame,
)
from backend.app.services.artifact_resolution_service import (
    ArtifactResolutionError,
    resolve_artifact,
)
from backend.app.storage.local import LocalFileStore


class MediaResolutionError(ValueError):
    """Stable, user-actionable failure raised while resolving assigned media."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ResolvedMediaSource:
    """A readable media source and the provenance needed by downstream jobs."""

    path: Path
    source_kind: str
    source_ref: str = ""
    observation_unit_id: int | None = None
    preprocess_output_id: int | None = None
    transformation: dict[str, Any] = field(default_factory=dict)
    media_info: dict[str, Any] = field(default_factory=dict)
    is_virtual: bool = False
    provenance: dict[str, Any] = field(default_factory=dict)


def _value(source: Any, key: str, default: Any = None) -> Any:
    if isinstance(source, Mapping):
        return source.get(key, default)
    return getattr(source, key, default)


def _metadata(source: Any) -> dict[str, Any]:
    if isinstance(source, Mapping):
        value = source.get("metadata")
        if value is None:
            value = source.get("metadata_json")
    else:
        # SQLAlchemy declarative models expose ``metadata`` on the class;
        # ObservationUnit payload lives in the explicit metadata_json column.
        value = getattr(source, "metadata_json", None)
    return dict(value or {})


def _media_from_mapping(source: Mapping[str, Any]) -> dict[str, Any]:
    nested = dict(source.get("media_info") or {})
    for key in ("width", "height", "fps", "frame_count", "duration_sec"):
        if source.get(key) is not None:
            nested[key] = source[key]
    return nested


class AssignedMediaResolver:
    """Resolve an ObservationUnit to the exact readable assigned video."""

    def __init__(
        self,
        db: AsyncSession,
        store: LocalFileStore,
        raw_library_root: str,
    ):
        self.db = db
        self.store = store
        self.raw_library_root = raw_library_root

    @staticmethod
    def _manifest_video(
        manifest: dict[str, Any],
        *,
        source_ref: str,
        phase: str | None,
        mouse_id: int | None,
        subject_labels: set[str] | None = None,
    ) -> dict[str, Any] | None:
        videos = list(manifest.get("videos") or [])
        if source_ref:
            exact = next(
                (
                    item for item in videos
                    if str(item.get("id") or "") == source_ref
                ),
                None,
            )
            if exact is not None:
                return exact
        candidates = [
            item for item in videos
            if phase is not None
            and str(item.get("phase") or "") == str(phase)
            and (
                mouse_id is None
                or item.get("mouse_id") is None
                or int(item.get("mouse_id")) == int(mouse_id)
            )
        ]
        if subject_labels:
            labeled = [
                item for item in candidates
                if str(
                    item.get("subject_label")
                    or item.get("mouse_label")
                    or ""
                ) in subject_labels
            ]
            if labeled:
                return labeled[0]
        if candidates:
            return candidates[0]
        return videos[0] if len(videos) == 1 else None

    @staticmethod
    def _checked_path(raw_path: Any, *, label: str) -> Path:
        path = Path(str(raw_path or ""))
        if not path.is_file():
            raise MediaResolutionError(
                "MEDIA_FILE_MISSING",
                f"{label}对应的视频文件不存在或不可读取",
            )
        return path

    async def resolve_preprocess_path(
        self, output: PreprocessOutput, *, label: str
    ) -> tuple[Path, str, dict[str, Any]]:
        """Resolve a materialized output through Artifact first.

        ``file_path`` remains a compatibility carrier for historical rows, but
        a matching binding is authoritative and a broken binding never falls
        back to that carrier.
        """
        output_id = getattr(output, "id", None)
        if output_id is None:
            return (
                self._checked_path(output.file_path, label=label),
                "legacy_path",
                {"resolver": "legacy_path"},
            )
        try:
            resolved = await resolve_artifact(
                self.db,
                self.store,
                subject_kind="preprocess_output",
                subject_id=int(output_id),
                artifact_types=("preprocessed_video", "historical_preprocessed_output"),
                legacy_path=output.file_path,
            )
        except ArtifactResolutionError as error:
            raise MediaResolutionError(
                f"ARTIFACT_{error.code.upper()}",
                f"{label}对应的 Artifact 不可读取：{error.message}",
            ) from error
        return resolved.path, resolved.source_kind, dict(resolved.provenance)

    async def resolve_preprocess_mask(
        self, output: PreprocessOutput, *, label: str
    ) -> Path | None:
        mask_path = (output.transformation or {}).get("mask_path")
        if not mask_path:
            return None
        output_id = getattr(output, "id", None)
        if output_id is None:
            return self._checked_path(mask_path, label=label)
        try:
            resolved = await resolve_artifact(
                self.db,
                self.store,
                subject_kind="preprocess_output",
                subject_id=int(output_id),
                artifact_types="activity_mask",
                legacy_path=mask_path,
            )
        except ArtifactResolutionError as error:
            raise MediaResolutionError(
                f"ARTIFACT_{error.code.upper()}",
                f"{label}对应的活动区域掩膜不可读取：{error.message}",
            ) from error
        return resolved.path

    async def resolve_unit(
        self,
        unit: Any,
        *,
        manifest: dict[str, Any] | None = None,
        phase: str | None = None,
        mouse_id: int | None = None,
        subject_labels: set[str] | None = None,
    ) -> ResolvedMediaSource:
        unit_id = _value(unit, "id")
        source_kind = str(_value(unit, "source_kind", "") or "")
        source_ref = str(_value(unit, "source_ref", "") or "")
        output_id = _value(unit, "preprocess_output_id")
        label = str(phase or _value(unit, "slot_key", "当前输入槽位"))

        if output_id is not None:
            output = await self.db.get(PreprocessOutput, int(output_id))
            if output is None:
                raise MediaResolutionError(
                    "PREPROCESS_OUTPUT_NOT_FOUND",
                    f"{label}对应的预处理产物不存在",
                )
            transformation = dict(output.transformation or {})
            media_info = dict(output.media_info or {})
            if output.is_virtual:
                recording = await self.db.get(RawRecording, output.recording_id)
                if recording is None:
                    raise MediaResolutionError(
                        "RAW_RECORDING_NOT_FOUND",
                        f"{label}对应的原始录像不存在",
                    )
                preprocessing = PreprocessingServices(
                    self.db, self.store, self.raw_library_root
                )
                path = self._checked_path(
                    preprocessing.raw_media.recording_path(recording),
                    label=label,
                )
                media_info = {
                    **dict(recording.media_info or {}),
                    **media_info,
                }
                return ResolvedMediaSource(
                    path=path,
                    source_kind=source_kind or "preprocess_output",
                    source_ref=source_ref,
                    observation_unit_id=int(unit_id) if unit_id is not None else None,
                    preprocess_output_id=int(output_id),
                    transformation=transformation,
                    media_info=media_info,
                    is_virtual=True,
                    provenance={"resolver": "preprocess_output_virtual"},
                )
            path, resolved_kind, artifact_provenance = await self.resolve_preprocess_path(
                output, label=label
            )
            return ResolvedMediaSource(
                path=path,
                source_kind=source_kind or resolved_kind,
                source_ref=source_ref,
                observation_unit_id=int(unit_id) if unit_id is not None else None,
                preprocess_output_id=int(output_id),
                transformation=transformation,
                media_info=media_info,
                provenance={
                    "resolver": "preprocess_output_artifact",
                    **artifact_provenance,
                },
            )

        metadata = _metadata(unit)
        assigned_path = metadata.get("stored_path") or metadata.get("source_path")
        if assigned_path:
            path = self._checked_path(assigned_path, label=label)
            return ResolvedMediaSource(
                path=path,
                source_kind=source_kind or "observation_metadata",
                source_ref=source_ref,
                observation_unit_id=int(unit_id) if unit_id is not None else None,
                media_info=_media_from_mapping(metadata),
                provenance={"resolver": "observation_unit_metadata"},
            )

        video = self._manifest_video(
            manifest or {},
            source_ref=source_ref,
            phase=phase,
            mouse_id=mouse_id,
            subject_labels=subject_labels,
        )
        if video is not None:
            path = self._checked_path(
                video.get("stored_path") or video.get("source_path"),
                label=label,
            )
            return ResolvedMediaSource(
                path=path,
                source_kind=source_kind or "workflow_manifest",
                source_ref=source_ref or str(video.get("id") or ""),
                observation_unit_id=int(unit_id) if unit_id is not None else None,
                media_info=_media_from_mapping(video),
                provenance={
                    "resolver": "workflow_manifest",
                    "manifest_video_id": video.get("id"),
                },
            )

        raise MediaResolutionError(
            "MEDIA_SOURCE_NOT_FOUND",
            f"{label}没有可读取的已分配视频",
        )

    async def resolve_analysis_phase(
        self,
        analysis: dict[str, Any],
        phase: str,
        manifest: dict[str, Any],
    ) -> ResolvedMediaSource:
        unit_ids = [
            int(item) for item in analysis.get("observation_unit_ids") or []
        ]
        units = [
            unit
            for unit_id in unit_ids
            if (unit := await self.db.get(ObservationUnit, unit_id)) is not None
        ]
        observation_context = dict(
            (analysis.get("tracking_contexts") or {}).get(str(phase)) or {}
        )
        if not observation_context:
            observation_context = next(
            (
                item.get("context") or {}
                for item in analysis.get("observation_results") or []
                if str((item.get("context") or {}).get("observation_key"))
                == str(phase)
            ),
            {},
            )
        context_unit_id = observation_context.get("observation_unit_id")
        unit = next(
            (
                item for item in units
                if context_unit_id is not None
                and item.id == int(context_unit_id)
            ),
            None,
        )
        if unit is None:
            unit = next((item for item in units if item.slot_key == phase), None)
        if unit is None:
            # Compatibility only for analyses written before tracking_contexts
            # existed. The old key was generated internally as
            # ``<slot_key>__s..__t..__u..``; it is not user-entered semantics.
            candidates = [
                item
                for item in units
                if str(phase).startswith(f"{item.slot_key}__")
            ]
            if len(candidates) == 1:
                unit = candidates[0]
        if unit is None and len(units) == 1:
            unit = units[0]
        if unit is None and phase == "test" and units:
            unit = units[0]

        if unit is None:
            fallback = {
                "id": None,
                "slot_key": phase,
                "source_kind": "workflow_manifest",
                "source_ref": str(analysis.get("video_id") or ""),
                "preprocess_output_id": None,
                "metadata": {},
            }
            unit = fallback
        labels = {
            str(analysis.get("subject_label") or ""),
            str(analysis.get("mouse_label") or ""),
        }
        labels.discard("")
        return await self.resolve_unit(
            unit,
            manifest=manifest,
            phase=phase,
            subject_labels=labels,
        )


class CalibrationFrameResolver:
    """Resolve the first user-assigned video and return a preview frame."""

    def __init__(
        self,
        db: AsyncSession,
        media_resolver: AssignedMediaResolver,
    ):
        self.db = db
        self.media_resolver = media_resolver

    async def frame_content(
        self,
        experiment: Any,
        manifest: dict[str, Any],
    ) -> bytes:
        assignment_result = await self.db.execute(
            select(AssetAssignment)
            .where(AssetAssignment.experiment_id == experiment.id)
            .order_by(AssetAssignment.id)
            .limit(1)
        )
        assignment = assignment_result.scalar_one_or_none()
        if assignment is not None:
            return await PreprocessingServices(
                self.db,
                self.media_resolver.store,
                self.media_resolver.raw_library_root,
            ).catalog.preview_output_frame(assignment.output_id)

        videos = manifest.get("videos") or []
        if videos:
            raw_path = (
                videos[0].get("stored_path")
                or videos[0].get("source_path")
            )
            path = Path(str(raw_path or ""))
            if path.is_file():
                return await asyncio.to_thread(_preview_frame, path)

        unit_result = await self.db.execute(
            select(ObservationUnit)
            .where(
                ObservationUnit.experiment_id == experiment.id,
                ObservationUnit.status == "assigned",
            )
            .order_by(ObservationUnit.id)
            .limit(1)
        )
        unit = unit_result.scalar_one_or_none()
        if unit is not None:
            if unit.preprocess_output_id is not None:
                return await PreprocessingServices(
                    self.db,
                    self.media_resolver.store,
                    self.media_resolver.raw_library_root,
                ).catalog.preview_output_frame(unit.preprocess_output_id)
            resolved = await self.media_resolver.resolve_unit(
                unit,
                manifest=manifest,
                phase=_value(unit, "slot_key"),
                mouse_id=_value(unit, "mouse_id"),
            )
            return await asyncio.to_thread(_preview_frame, resolved.path)

        raise MediaResolutionError(
            "MEDIA_SOURCE_NOT_FOUND",
            "尚未分配或导入可用于标定的视频",
        )
