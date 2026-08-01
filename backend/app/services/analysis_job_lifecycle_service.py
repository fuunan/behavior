"""Persistent lease and state transitions for classic analysis jobs.

The legacy AnalysisBatch/AnalysisJob API remains the compatibility surface.  This
service owns all execution-state transitions so API handlers and local workers do
not independently overwrite a newer attempt.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.artifact import Artifact
from backend.app.models.analysis_batch import AnalysisJob, AnalysisJobAttempt


ACTIVE_STATUSES = {"running", "tracking", "analyzing", "persisting"}


class AnalysisJobLeaseError(RuntimeError):
    """Stable error for an invalid, expired, or superseded lease."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AnalysisJobLifecycleService:
    def __init__(self, db: AsyncSession, *, lease_seconds: int = 120):
        self.db = db
        self.lease_seconds = max(10, int(lease_seconds))

    async def claim(
        self, job_id: int, *, worker_id: str, lease_seconds: int | None = None
    ) -> tuple[AnalysisJob, AnalysisJobAttempt, str]:
        job = await self.db.get(AnalysisJob, job_id)
        if job is None:
            raise AnalysisJobLeaseError("JOB_NOT_FOUND", "分析任务不存在")
        now = _now()
        if job.status not in {"queued", "failed"}:
            raise AnalysisJobLeaseError("JOB_NOT_QUEUED", "分析任务当前不可领取")
        if job.cancel_requested or job.status == "canceled":
            raise AnalysisJobLeaseError("JOB_CANCELED", "分析任务已取消")
        if job.attempt >= job.max_attempts:
            raise AnalysisJobLeaseError("ATTEMPT_LIMIT_REACHED", "分析任务已达到最大重试次数")
        worker_id = worker_id.strip()
        if not worker_id:
            raise AnalysisJobLeaseError("WORKER_ID_REQUIRED", "worker_id is required")
        duration = max(10, int(lease_seconds or self.lease_seconds))
        token = secrets.token_urlsafe(32)
        job.attempt += 1
        job.status = "running"
        job.current_stage = "claimed"
        job.progress = max(0, min(job.progress, 100))
        job.worker_id = worker_id
        job.lease_token_hash = _hash_token(token)
        job.lease_expires_at = now + timedelta(seconds=duration)
        job.heartbeat_at = now
        job.started_at = job.started_at or now
        job.completed_at = None
        job.error_code = None
        job.error_message = None
        attempt = AnalysisJobAttempt(
            job_id=job.id,
            attempt_number=job.attempt,
            status="leased",
            worker_id=worker_id,
            lease_token_hash=job.lease_token_hash,
            lease_expires_at=job.lease_expires_at,
            heartbeat_at=now,
            progress=job.progress,
            current_stage="claimed",
            started_at=now,
        )
        self.db.add(attempt)
        await self.db.flush()
        return job, attempt, token

    async def _leased(
        self,
        job_id: int,
        attempt_id: int,
        token: str,
        *,
        allow_cancel: bool = False,
    ) -> tuple[AnalysisJob, AnalysisJobAttempt]:
        job = await self.db.get(AnalysisJob, job_id)
        attempt = await self.db.get(AnalysisJobAttempt, attempt_id)
        now = _now()
        if job is None or attempt is None or attempt.job_id != job_id:
            raise AnalysisJobLeaseError("ATTEMPT_NOT_FOUND", "分析任务 Attempt 不存在")
        if not allow_cancel and (job.cancel_requested or job.status == "canceled"):
            raise AnalysisJobLeaseError("JOB_CANCELED", "分析任务已取消")
        if attempt.status != "leased" or job.lease_token_hash != _hash_token(token):
            raise AnalysisJobLeaseError("LEASE_INVALID", "分析任务租约无效或已被替换")
        if attempt.lease_expires_at <= now:
            raise AnalysisJobLeaseError("LEASE_EXPIRED", "分析任务租约已过期")
        return job, attempt

    async def heartbeat(
        self, job_id: int, attempt_id: int, token: str, *, lease_seconds: int | None = None
    ) -> AnalysisJobAttempt:
        job, attempt = await self._leased(job_id, attempt_id, token)
        now = _now()
        expires = now + timedelta(seconds=max(10, int(lease_seconds or self.lease_seconds)))
        job.heartbeat_at = now
        job.lease_expires_at = expires
        attempt.heartbeat_at = now
        attempt.lease_expires_at = expires
        await self.db.flush()
        return attempt

    async def progress(
        self,
        job_id: int,
        attempt_id: int,
        token: str,
        *,
        progress: int,
        current_stage: str,
        checkpoint: dict | None = None,
    ) -> AnalysisJobAttempt:
        job, attempt = await self._leased(job_id, attempt_id, token)
        value = max(0, min(100, int(progress)))
        job.status = current_stage if current_stage in ACTIVE_STATUSES else "running"
        job.current_stage = current_stage
        job.progress = max(job.progress, value)
        job.checkpoint_json = checkpoint or job.checkpoint_json or {}
        attempt.progress = max(attempt.progress, value)
        attempt.current_stage = current_stage
        attempt.checkpoint_json = checkpoint or attempt.checkpoint_json or {}
        await self.db.flush()
        return attempt

    async def complete(
        self,
        job_id: int,
        attempt_id: int,
        token: str,
        *,
        output_artifact_ids: list[int] | None = None,
    ) -> AnalysisJob:
        job, attempt = await self._leased(job_id, attempt_id, token)
        now = _now()
        outputs = [int(item) for item in output_artifact_ids or []]
        if outputs:
            available = set((await self.db.execute(
                select(Artifact.id).where(
                    Artifact.id.in_(outputs),
                    Artifact.status == "ready",
                )
            )).scalars().all())
            if available != set(outputs):
                raise AnalysisJobLeaseError(
                    "OUTPUT_ARTIFACT_INVALID",
                    "all output artifacts must be ready",
                )
        job.status = "completed"
        job.current_stage = "completed"
        job.progress = 100
        job.output_artifact_ids = outputs
        job.completed_at = now
        job.lease_token_hash = None
        job.lease_expires_at = None
        attempt.status = "completed"
        attempt.current_stage = "completed"
        attempt.progress = 100
        attempt.output_artifact_ids = outputs
        attempt.completed_at = now
        await self.db.flush()
        return job

    async def cancel(
        self, job_id: int, attempt_id: int, token: str
    ) -> AnalysisJob:
        job, attempt = await self._leased(
            job_id, attempt_id, token, allow_cancel=True
        )
        now = _now()
        job.status = "canceled"
        job.current_stage = "canceled"
        job.completed_at = now
        job.lease_token_hash = None
        job.lease_expires_at = None
        attempt.status = "canceled"
        attempt.current_stage = "canceled"
        attempt.error_code = "USER_CANCELED"
        attempt.error_message = "analysis job canceled"
        attempt.completed_at = now
        await self.db.flush()
        return job

    async def fail(
        self,
        job_id: int,
        attempt_id: int,
        token: str,
        *,
        error_code: str,
        error_message: str,
        retry: bool = True,
    ) -> AnalysisJob:
        job, attempt = await self._leased(job_id, attempt_id, token)
        now = _now()
        retryable = bool(retry and job.attempt < job.max_attempts and not job.cancel_requested)
        job.status = "queued" if retryable else "failed"
        job.current_stage = "queued" if retryable else "failed"
        job.error_code = error_code
        job.error_message = error_message
        job.lease_token_hash = None
        job.lease_expires_at = None
        attempt.status = "failed"
        attempt.current_stage = "failed"
        attempt.error_code = error_code
        attempt.error_message = error_message
        attempt.completed_at = now
        await self.db.flush()
        return job

    async def request_cancel(self, job_id: int) -> AnalysisJob:
        job = await self.db.get(AnalysisJob, job_id)
        if job is None:
            raise AnalysisJobLeaseError("JOB_NOT_FOUND", "分析任务不存在")
        if job.status in {"completed", "failed", "canceled"}:
            return job
        job.cancel_requested = True
        if job.status == "queued":
            job.status = "canceled"
            job.current_stage = "canceled"
            job.completed_at = _now()
        await self.db.flush()
        return job

    async def recover_expired(self) -> list[AnalysisJob]:
        now = _now()
        result = await self.db.execute(
            select(AnalysisJob).where(
                AnalysisJob.status.in_(ACTIVE_STATUSES),
                AnalysisJob.lease_expires_at.is_not(None),
                AnalysisJob.lease_expires_at < now,
            )
        )
        recovered: list[AnalysisJob] = []
        for job in result.scalars().all():
            attempt = (await self.db.execute(
                select(AnalysisJobAttempt).where(
                    AnalysisJobAttempt.job_id == job.id,
                    AnalysisJobAttempt.attempt_number == job.attempt,
                )
            )).scalar_one_or_none()
            if attempt is not None and attempt.status == "leased":
                attempt.status = "lost"
                attempt.error_code = "LEASE_EXPIRED"
                attempt.error_message = "Worker 租约过期，任务已回收"
                attempt.completed_at = now
            job.lease_token_hash = None
            job.lease_expires_at = None
            job.worker_id = None
            if job.cancel_requested:
                job.status = "canceled"
                job.current_stage = "canceled"
            elif job.attempt < job.max_attempts:
                job.status = "queued"
                job.current_stage = "queued"
            else:
                job.status = "failed"
                job.current_stage = "failed"
                job.error_code = "ATTEMPT_LIMIT_REACHED"
                job.error_message = "任务因租约连续过期达到最大尝试次数"
            recovered.append(job)
        await self.db.flush()
        return recovered
