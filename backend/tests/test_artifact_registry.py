import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from backend.app.models import Base
from backend.app.services.artifact_registry_service import ArtifactRegistryService
from backend.app.storage.local import LocalFileStore


class FakeSession:
    def __init__(self, *, fail_flush=False, fail_flush_on=None, fail_commit=False, fail_rollback=False):
        self.fail_flush, self.fail_flush_on, self.fail_commit, self.fail_rollback = fail_flush, fail_flush_on, fail_commit, fail_rollback
        self.added, self.rollbacks, self.flushes = [], 0, 0

    def add(self, value):
        self.added.append(value)
        if getattr(value, "id", None) is None:
            value.id = len(self.added)

    async def flush(self):
        self.flushes += 1
        if self.fail_flush or self.flushes == self.fail_flush_on:
            raise RuntimeError("flush failed")

    async def commit(self):
        if self.fail_commit:
            raise RuntimeError("commit failed")

    async def rollback(self):
        self.rollbacks += 1
        if self.fail_rollback:
            raise RuntimeError("rollback failed")


def test_artifact_constraints_are_database_enforced(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{(tmp_path / 'artifact.db').as_posix()}")
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, parameters_json, provenance_json) VALUES ('a', 'x', 'pending', '', '', 'local', '{}', '{}')"))
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, storage_key, sha256, byte_size, parameters_json, provenance_json) VALUES ('b', 'x', 'ready', '', '', 'local', 'a', 'short', 1, '{}', '{}')"))
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, storage_key, parameters_json, provenance_json) VALUES ('empty-key', 'x', 'pending', '', '', 'local', '', '{}', '{}')"))
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, external_uri, parameters_json, provenance_json) VALUES ('empty-uri', 'x', 'pending', '', '', 'external', '', '{}', '{}')"))


def test_binding_and_lineage_constraints_are_database_enforced(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{(tmp_path / 'relations.db').as_posix()}")
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, external_uri, parameters_json, provenance_json) VALUES ('parent', 'x', 'pending', '', '', 'external', 'https://one', '{}', '{}')"))
        connection.execute(text("INSERT INTO artifacts (artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, external_uri, parameters_json, provenance_json) VALUES ('child', 'x', 'pending', '', '', 'external', 'https://two', '{}', '{}')"))
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO artifact_bindings (artifact_id, relation_type) VALUES (1, 'output_of')"))
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO artifact_lineage (parent_artifact_id, child_artifact_id, relation_type) VALUES (1, 1, 'input')"))


def test_subject_delete_cascades_binding_but_keeps_artifact_and_scope_is_null(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{(tmp_path / 'delete-actions.db').as_posix()}")
    Base.metadata.create_all(engine)
    with engine.connect() as connection:
        # Build the minimum legacy parent rows with checking disabled, then test
        # the candidate revision's actual SQLite FK actions with checking enabled.
        connection.execute(text("PRAGMA foreign_keys=OFF"))
        connection.execute(text("INSERT INTO projects (id, org_id, name, description) VALUES (1, 1, 'p', '')"))
        connection.execute(text("INSERT INTO preprocess_outputs (id, run_id, recording_id, name, file_path, is_virtual, transformation, media_info, checksum, qc_status) VALUES (1, 1, 1, 'o', 'x', 0, '{}', '{}', '', 'ready')"))
        connection.execute(text("INSERT INTO artifacts (id, artifact_uid, artifact_type, status, schema_name, schema_version, storage_backend, external_uri, project_id, parameters_json, provenance_json) VALUES (1, 'keep', 'x', 'pending', '', '', 'external', 'https://x', 1, '{}', '{}')"))
        connection.execute(text("INSERT INTO artifact_bindings (artifact_id, relation_type, preprocess_output_id) VALUES (1, 'output_of', 1)"))
        connection.commit()
        connection.execute(text("PRAGMA foreign_keys=ON"))
        connection.execute(text("DELETE FROM preprocess_outputs WHERE id=1"))
        connection.execute(text("DELETE FROM projects WHERE id=1"))
        connection.commit()
        assert connection.execute(text("SELECT count(*) FROM artifact_bindings")).scalar_one() == 0
        row = connection.execute(text("SELECT project_id FROM artifacts WHERE id=1")).one()
        assert row.project_id is None


@pytest.mark.asyncio
async def test_registry_stages_and_commits_a_publication(tmp_path) -> None:
    source = tmp_path / "source.bin"; source.write_bytes(b"artifact")
    store = LocalFileStore(tmp_path / "store")
    service = ArtifactRegistryService(FakeSession(), store)
    pending = await service.stage_publication(source, "registry/file.bin", artifact_type="test", schema_name="test", schema_version="1")
    assert pending.token.final_path.exists()
    artifacts = await service.commit()
    assert artifacts == [pending.artifact]
    assert pending.token.final_path.exists()


@pytest.mark.asyncio
async def test_registry_compensates_flush_failure(tmp_path) -> None:
    source = tmp_path / "source.bin"; source.write_bytes(b"artifact")
    store = LocalFileStore(tmp_path / "store")
    service = ArtifactRegistryService(FakeSession(fail_flush=True), store)
    with pytest.raises(RuntimeError, match="flush failed"):
        await service.stage_publication(source, "registry/flush.bin", artifact_type="test", schema_name="test", schema_version="1")
    assert not [path for path in store.root.rglob("*") if path.is_file()]


@pytest.mark.asyncio
async def test_registry_compensates_all_files_on_commit_failure(tmp_path) -> None:
    source = tmp_path / "source.bin"; source.write_bytes(b"artifact")
    store = LocalFileStore(tmp_path / "store")
    service = ArtifactRegistryService(FakeSession(fail_commit=True), store)
    one = await service.stage_publication(source, "registry/one.bin", artifact_type="test", schema_name="test", schema_version="1")
    two = await service.stage_publication(source, "registry/two.bin", artifact_type="test", schema_name="test", schema_version="1")
    with pytest.raises(RuntimeError, match="commit failed"):
        await service.commit()
    assert not one.token.final_path.exists()
    assert not two.token.final_path.exists()


@pytest.mark.asyncio
async def test_registry_commit_returns_every_staged_artifact(tmp_path) -> None:
    source = tmp_path / "source.bin"; source.write_bytes(b"artifact")
    service = ArtifactRegistryService(FakeSession(), LocalFileStore(tmp_path / "store"))
    one = await service.stage_publication(source, "registry/one.bin", artifact_type="test", schema_name="test", schema_version="1")
    two = await service.stage_publication(source, "registry/two.bin", artifact_type="test", schema_name="test", schema_version="1")
    assert await service.commit() == [one.artifact, two.artifact]


@pytest.mark.asyncio
async def test_rollback_exception_still_compensates_every_file(tmp_path) -> None:
    source = tmp_path / "source.bin"; source.write_bytes(b"artifact")
    store = LocalFileStore(tmp_path / "store")
    service = ArtifactRegistryService(FakeSession(fail_rollback=True), store)
    one = await service.stage_publication(source, "registry/one.bin", artifact_type="test", schema_name="test", schema_version="1")
    two = await service.stage_publication(source, "registry/two.bin", artifact_type="test", schema_name="test", schema_version="1")
    with pytest.raises(RuntimeError, match="rollback failed"):
        await service.rollback()
    assert not one.token.final_path.exists() and not two.token.final_path.exists()


@pytest.mark.asyncio
async def test_second_stage_failure_compensates_prior_staged_file(tmp_path) -> None:
    source = tmp_path / "source.bin"; source.write_bytes(b"artifact")
    store = LocalFileStore(tmp_path / "store")
    # Two flushes complete the first stage; its next flush is the second stage.
    service = ArtifactRegistryService(FakeSession(fail_flush_on=3), store)
    first = await service.stage_publication(source, "registry/first.bin", artifact_type="test", schema_name="test", schema_version="1")
    with pytest.raises(RuntimeError, match="flush failed"):
        await service.stage_publication(source, "registry/second.bin", artifact_type="test", schema_name="test", schema_version="1")
    assert not first.token.final_path.exists()
    assert not (store.root / "registry/second.bin").exists()
