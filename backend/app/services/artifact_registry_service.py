"""Transactional publication staging for the R4.2 shadow artifact registry."""
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.artifact import Artifact, ArtifactBinding, ArtifactLineage
from backend.app.services.artifact_errors import ArtifactError, ArtifactPublishError
from backend.app.storage.local import LocalFileStore, PublishToken


@dataclass(frozen=True)
class PendingPublication:
    artifact: Artifact
    token: PublishToken


class ArtifactRegistryService:
    """Stages one or more files; only this service may commit their tokens."""

    def __init__(self, db: AsyncSession, store: LocalFileStore):
        self.db, self.store = db, store
        self._pending: list[PendingPublication] = []

    async def stage_publication(
        self, source_path: str | Path, storage_key: str, *, artifact_type: str,
        schema_name: str, schema_version: str, relation_type: str | None = None,
        binding: dict[str, int] | None = None,
        lineage: list[tuple[int, str]] | None = None, move_source: bool = False,
        **scope: object,
    ) -> PendingPublication:
        try:
            token, metadata = self.store.publish(source_path, storage_key, move_source=move_source)
        except ValueError as exc:
            raise ArtifactError(str(exc)) from exc
        except Exception as exc:
            raise ArtifactPublishError(str(exc)) from exc
        try:
            artifact = Artifact(
                artifact_type=artifact_type, status="ready", schema_name=schema_name,
                schema_version=schema_version, storage_backend="local",
                storage_key=storage_key, **metadata, **scope,
            )
            self.db.add(artifact)
            await self.db.flush()
            if binding:
                self.db.add(ArtifactBinding(
                    artifact_id=artifact.id, relation_type=relation_type or "output_of",
                    **binding,
                ))
            for parent_id, edge_type in lineage or []:
                self.db.add(ArtifactLineage(
                    parent_artifact_id=parent_id, child_artifact_id=artifact.id,
                    relation_type=edge_type,
                ))
            await self.db.flush()
            pending = PendingPublication(artifact, token)
            self._pending.append(pending)
            return pending
        except Exception:
            try:
                await self.db.rollback()
            finally:
                self._compensate(self._pending, token)
            raise

    # Kept as a staged alias: callers cannot receive an artifact and lose its token.
    publish_and_register = stage_publication

    async def commit(self) -> list[Artifact]:
        try:
            await self.db.commit()
            artifacts = [item.artifact for item in self._pending]
            self._pending.clear()
            return artifacts
        except Exception:
            try:
                await self.db.rollback()
            finally:
                self._compensate(self._pending)
            raise

    async def rollback(self) -> None:
        try:
            await self.db.rollback()
        finally:
            self._compensate(self._pending)

    async def publish_register_and_commit(self, *args: object, **kwargs: object) -> Artifact:
        pending = await self.stage_publication(*args, **kwargs)
        return (await self.commit())[0]

    def _compensate(self, pending: tuple[PendingPublication, ...] | list[PendingPublication], fallback: PublishToken | None = None) -> None:
        tokens = [item.token for item in pending]
        if fallback is not None and fallback not in tokens:
            tokens.append(fallback)
        errors = []
        for token in reversed(tokens):
            try:
                self.store.compensate_publish(token)
            except Exception as exc:
                errors.append(exc)
        self._pending.clear()
        if errors:
            raise ArtifactError("compensation_failed", "; ".join(map(str, errors))) from errors[0]
