"""Dispatch bridge for the isolated Barnes ML worker runtime."""
from __future__ import annotations

import asyncio

from backend.app.config import get_settings


_RUNNING: dict[int, asyncio.Task] = {}


async def _run_local(job_id: int) -> None:
    from backend.app.services.barnes_ml_service import execute_barnes_ml_job

    try:
        await execute_barnes_ml_job(job_id)
    finally:
        _RUNNING.pop(int(job_id), None)


def dispatch_barnes_ml_job(job_id: int) -> None:
    """Queue a job in standalone mode or hand it to the server ML worker."""
    job_id = int(job_id)
    if get_settings().standalone_mode:
        task = _RUNNING.get(job_id)
        if task is None or task.done():
            _RUNNING[job_id] = asyncio.create_task(_run_local(job_id))
        return
    try:
        from backend.app.worker.tasks import run_barnes_ml_job

        run_barnes_ml_job.delay(job_id)
    except Exception as error:
        raise RuntimeError(
            "Barnes ML worker dispatch is unavailable; install the worker extra "
            "and verify the configured worker runtime"
        ) from error
