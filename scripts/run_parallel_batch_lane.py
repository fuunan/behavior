"""Run a small parallel lane for an existing analysis batch.

This intentionally claims only queued jobs, so the original scheduler can keep
running without duplicate work. It is a local single-machine utility.
"""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.api.v1.analysis_batches import _run_job
from backend.app.models.base import async_session
from backend.app.models.analysis_batch import AnalysisBatch, AnalysisJob


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def claim_next(batch_id: int) -> int | None:
    async with async_session() as db:
        result = await db.execute(
            select(AnalysisJob)
            .where(
                AnalysisJob.batch_id == batch_id,
                AnalysisJob.status == "queued",
            )
            .order_by(AnalysisJob.id)
            .limit(1)
        )
        job = result.scalar_one_or_none()
        if job is None:
            return None
        job.status = "tracking"
        job.current_stage = "tracking"
        job.progress = 10
        job.attempt += 1
        batch = await db.get(AnalysisBatch, batch_id)
        if batch is not None:
            batch.status = "running"
            batch.started_at = batch.started_at or now()
        await db.commit()
        return job.id


async def run_one(job_id: int) -> None:
    async with async_session() as db:
        job = await db.get(
            AnalysisJob,
            job_id,
            options=[selectinload(AnalysisJob.batch)],
        )
        if job is None:
            return
        try:
            await _run_job(db, job)
            job.status = "review_pending"
            job.current_stage = "manual_review"
            job.progress = 100
            job.actual_backend = "cuda_cupy"
            await db.commit()
        except Exception as error:
            await db.rollback()
            job = await db.get(AnalysisJob, job_id)
            if job is not None:
                job.status = "failed"
                job.current_stage = "failed"
                job.progress = 100
                job.error_message = str(error)
                await db.commit()


async def lane(batch_id: int, workers: int) -> None:
    claim_lock = asyncio.Lock()

    async def worker() -> None:
        while True:
            async with claim_lock:
                job_id = await claim_next(batch_id)
            if job_id is None:
                return
            await run_one(job_id)

    await asyncio.gather(*(worker() for _ in range(workers)))


if __name__ == "__main__":
    batch_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    asyncio.run(lane(batch_id, workers))
