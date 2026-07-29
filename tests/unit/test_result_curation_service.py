"""Regression tests for the mouse-owned experiment result database."""
import asyncio
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.models.base import Base
from backend.app.models.experiment import AnalysisResult, Experiment, ExperimentMouse
from backend.app.models.mouse import Mouse
from backend.app.models.organization import Organization
from backend.app.models.project import Project
from backend.app.models.user import User
from backend.app.schemas.result_curation import ResultCurationUpdate
from backend.app.services.result_curation_service import ResultCurationService


async def _exercise_repeat_curation_and_barnes_protocol(db_session):
    suffix = uuid4().hex[:8]
    organization = Organization(name=f"Curation {suffix}", slug=f"curation-{suffix}")
    db_session.add(organization)
    await db_session.flush()
    user = User(
        email=f"curation-{suffix}@test.local",
        password_hash="test",
        display_name="Curation Tester",
        org_id=organization.id,
    )
    db_session.add(user)
    await db_session.flush()
    project = Project(org_id=organization.id, name="Result database", created_by=user.id)
    db_session.add(project)
    await db_session.flush()
    mouse = Mouse(project_id=project.id, mouse_id="M01")
    db_session.add(mouse)
    await db_session.flush()

    records: dict[str, list[ExperimentMouse]] = {"OF": [], "BARNES": []}
    for paradigm, values in (("OF", (10.0, 14.0)), ("BARNES", (20.0, 30.0))):
        for repeat, value in enumerate(values, start=1):
            experiment = Experiment(
                project_id=project.id,
                name=f"{paradigm} complete protocol {repeat}",
                paradigm=paradigm,
                created_by=user.id,
            )
            db_session.add(experiment)
            await db_session.flush()
            record = ExperimentMouse(
                experiment_id=experiment.id,
                mouse_id=mouse.id,
                repeat_number=repeat,
                status="analyzed",
            )
            db_session.add(record)
            await db_session.flush()
            db_session.add(AnalysisResult(
                experiment_id=experiment.id,
                experiment_record_id=record.id,
                mouse_id=mouse.id,
                paradigm=paradigm,
                indicators={"total_distance": value},
            ))
            records[paradigm].append(record)
    await db_session.flush()

    service = ResultCurationService(db_session)
    database = await service.list_database(mouse.id)
    assert {item["paradigm"]: item["selection"]["status"] for item in database} == {
        "BARNES": "needs_curation",
        "OF": "needs_curation",
    }

    of_group = await service.save_selection(
        mouse.id,
        "OF",
        ResultCurationUpdate(
            record_semantics="replicate",
            aggregation_method="mean",
            included_record_ids=[record.id for record in records["OF"]],
        ),
    )
    assert of_group["selection"]["status"] == "ready"
    assert of_group["selection"]["aggregated_metrics"]["total_distance"] == 12.0

    with pytest.raises(ValueError, match="完整协议"):
        await service.save_selection(
            mouse.id,
            "BARNES",
            ResultCurationUpdate(
                record_semantics="replicate",
                aggregation_method="mean",
                included_record_ids=[record.id for record in records["BARNES"]],
            ),
        )

    barnes_group = await service.save_selection(
        mouse.id,
        "BARNES",
        ResultCurationUpdate(
            record_semantics="protocol",
            aggregation_method="mean",
            included_record_ids=[record.id for record in records["BARNES"]],
        ),
    )
    assert barnes_group["selection"]["record_semantics"] == "protocol"
    assert barnes_group["selection"]["aggregated_metrics"]["total_distance"] == 25.0


def test_repeat_curation_and_barnes_protocol_are_kept_separate():
    async def scenario():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            await _exercise_repeat_curation_and_barnes_protocol(session)
            await session.commit()
        await engine.dispose()

    asyncio.run(scenario())
