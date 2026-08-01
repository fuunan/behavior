from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.models import Base
from backend.app.models.artifact import Artifact, ArtifactBinding
from backend.app.services.artifact_resolution_service import (
    ArtifactResolutionError,
    resolve_artifact,
)
from backend.app.storage.local import LocalFileStore


@pytest_asyncio.fixture
async def session(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'resolver.db').as_posix()}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as db:
        yield db
    await engine.dispose()


async def _binding(
    session: AsyncSession,
    store: LocalFileStore,
    *,
    subject_id: int = 1,
    subject_kind: str = "preprocess_output",
    artifact_type: str = "preprocessed_video",
    artifact_key: str = "video",
    content: bytes = b"registered",
    storage_key: str | None = "artifacts/source.bin",
    **artifact_changes: object,
) -> tuple[Artifact, ArtifactBinding, Path]:
    path = store.root / (storage_key or "unmanaged-source.bin")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    artifact_fields = {
        "artifact_uid": f"uid-{subject_id}-{artifact_key}-{storage_key or 'external'}",
        "artifact_type": artifact_type,
        "status": "ready",
        "schema_name": "test",
        "schema_version": "1",
        "storage_backend": "local",
        "storage_key": storage_key,
        "sha256": hashlib.sha256(content).hexdigest(),
        "byte_size": len(content),
        "provenance_json": {"artifact_key": artifact_key, "nested": {"items": [1]}},
    }
    artifact_fields.update(artifact_changes)
    artifact = Artifact(**artifact_fields)
    session.add(artifact)
    await session.flush()
    binding = ArtifactBinding(
        artifact_id=artifact.id,
        relation_type="output_of",
        **{f"{subject_kind}_id": subject_id},
    )
    session.add(binding)
    await session.commit()
    return artifact, binding, path


@pytest.mark.asyncio
async def test_resolves_valid_artifact_before_legacy_and_result_is_immutable(session: AsyncSession, tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    artifact, binding, path = await _binding(session, store)
    legacy = tmp_path / "legacy.bin"; legacy.write_bytes(b"legacy")

    resolved = await resolve_artifact(
        session, store, subject_kind="preprocess_output", subject_id=1,
        artifact_types="preprocessed_video", artifact_key="video", legacy_path=legacy,
    )

    assert resolved.path == path and resolved.source_kind == "artifact"
    assert (resolved.artifact_id, resolved.binding_id) == (artifact.id, binding.id)
    with pytest.raises(TypeError):
        resolved.provenance["new"] = "value"  # type: ignore[index]
    with pytest.raises(TypeError):
        resolved.provenance["nested"]["items"] = ()  # type: ignore[index]


@pytest.mark.asyncio
async def test_uses_checked_legacy_only_when_no_related_binding(session: AsyncSession, tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    await _binding(session, store, subject_id=2)
    legacy = tmp_path / "legacy.bin"; legacy.write_bytes(b"legacy")

    resolved = await resolve_artifact(
        session, store, subject_kind="preprocess_output", subject_id=1,
        artifact_types=["preprocessed_video"], legacy_path=legacy,
    )

    assert resolved.path == legacy and resolved.source_kind == "legacy_path"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "subject_kind",
    ["preprocess_output", "observation_unit", "analysis_result", "figure_artifact"],
)
async def test_resolves_every_supported_subject_kind(
    session: AsyncSession, tmp_path: Path, subject_kind: str,
) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    _, _, path = await _binding(session, store, subject_kind=subject_kind)

    resolved = await resolve_artifact(
        session, store, subject_kind=subject_kind, subject_id=1,
        artifact_types="preprocessed_video", artifact_key="video",
    )

    assert resolved.path == path


@pytest.mark.asyncio
async def test_missing_legacy_path_has_stable_error(session: AsyncSession, tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    with pytest.raises(ArtifactResolutionError) as error:
        await resolve_artifact(
            session, store, subject_kind="preprocess_output", subject_id=1,
            artifact_types="preprocessed_video", legacy_path=tmp_path / "missing.bin",
        )
    assert error.value.code == "legacy_missing"


@pytest.mark.asyncio
async def test_type_and_provenance_key_select_exact_binding(session: AsyncSession, tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    _, _, video = await _binding(session, store, artifact_key="video", storage_key="artifacts/video.bin")
    await _binding(session, store, artifact_key="mask", artifact_type="mask_png", storage_key="artifacts/mask.png")
    legacy = tmp_path / "legacy.bin"; legacy.write_bytes(b"legacy")

    resolved = await resolve_artifact(
        session, store, subject_kind="preprocess_output", subject_id=1,
        artifact_types=["mask_png"], artifact_key="mask", legacy_path=legacy,
    )
    fallback = await resolve_artifact(
        session, store, subject_kind="preprocess_output", subject_id=1,
        artifact_types=["other_type"], legacy_path=legacy,
    )

    assert resolved.path.name == "mask.png"
    assert resolved.path != video and fallback.path == legacy


@pytest.mark.asyncio
async def test_multiple_matching_bindings_are_ambiguous(session: AsyncSession, tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    await _binding(session, store, storage_key="artifacts/one.bin")
    await _binding(session, store, storage_key="artifacts/two.bin")

    with pytest.raises(ArtifactResolutionError, match="多个匹配") as error:
        await resolve_artifact(
            session, store, subject_kind="preprocess_output", subject_id=1,
            artifact_types=["preprocessed_video"], artifact_key="video", legacy_path=tmp_path / "legacy.bin",
        )
    assert error.value.code == "artifact_binding_ambiguous"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("change", "expected_code"),
    [
        ({"status": "pending"}, "artifact_not_ready"),
        ({"invalidated_at": datetime(2026, 1, 1)}, "artifact_invalidated"),
        ({"storage_backend": "external", "storage_key": None, "external_uri": "https://example.test/a"}, "unsupported_storage_backend"),
    ],
)
async def test_related_binding_validation_failures_never_fall_back(
    session: AsyncSession, tmp_path: Path, change: dict[str, object], expected_code: str,
) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    await _binding(session, store, **change)
    legacy = tmp_path / "legacy.bin"; legacy.write_bytes(b"legacy")

    with pytest.raises(ArtifactResolutionError) as error:
        await resolve_artifact(
            session, store, subject_kind="preprocess_output", subject_id=1,
            artifact_types=["preprocessed_video"], artifact_key="video", legacy_path=legacy,
        )
    assert error.value.code == expected_code


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mutate", "expected_code"),
    [
        (lambda artifact, path: path.unlink(), "artifact_missing"),
        (lambda artifact, path: path.write_bytes(b"corrupt"), "artifact_size_mismatch"),
        (lambda artifact, path: path.write_bytes(b"tampered!!"), "artifact_checksum_mismatch"),
        (lambda artifact, path: setattr(artifact, "storage_key", "../escape.bin"), "invalid_storage_key"),
    ],
)
async def test_related_binding_missing_corrupt_or_escaping_never_falls_back(
    session: AsyncSession, tmp_path: Path, mutate, expected_code: str,
) -> None:
    store = LocalFileStore(tmp_path / "artifact-root")
    artifact, _, path = await _binding(session, store)
    mutate(artifact, path)
    await session.commit()
    legacy = tmp_path / "legacy.bin"; legacy.write_bytes(b"legacy")

    with pytest.raises(ArtifactResolutionError) as error:
        await resolve_artifact(
            session, store, subject_kind="preprocess_output", subject_id=1,
            artifact_types=["preprocessed_video"], artifact_key="video", legacy_path=legacy,
        )
    assert error.value.code == expected_code


@pytest.mark.asyncio
async def test_root_relocation_uses_storage_key_and_resolution_does_not_write(session: AsyncSession, tmp_path: Path) -> None:
    original_root = tmp_path / "old-root"
    moved_root = tmp_path / "moved-root"
    old_store = LocalFileStore(original_root)
    _, _, source = await _binding(session, old_store)
    moved_path = moved_root / "artifacts" / "source.bin"
    moved_path.parent.mkdir(parents=True)
    source.replace(moved_path)
    moved_store = LocalFileStore(moved_root)
    before = sorted(path.relative_to(moved_root) for path in moved_root.rglob("*"))

    resolved = await resolve_artifact(
        session, moved_store, subject_kind="preprocess_output", subject_id=1,
        artifact_types=["preprocessed_video"], artifact_key="video",
    )

    assert resolved.path == moved_path
    assert before == sorted(path.relative_to(moved_root) for path in moved_root.rglob("*"))
    assert not session.new and not session.dirty and not session.deleted
