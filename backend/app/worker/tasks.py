"""Celery 异步任务 — 视频处理 + 分析"""
import asyncio
from celery.utils.log import get_task_logger

from backend.app.worker.celery_app import app
from backend.app.pipeline.splitter import split_one_video
from backend.app.pipeline.tracker import track_one_mouse
from backend.app.tools import PipelineContext, get_tool

logger = get_task_logger(__name__)


@app.task(bind=True, name="analysis.batch")
def run_analysis_batch(self, batch_id: int):
    """Execute a persisted AnalysisBatch outside the API process."""
    from backend.app.api.v1.analysis_batches import _run_batch

    logger.info("Analysis batch start: batch=%s", batch_id)
    asyncio.run(_run_batch(int(batch_id)))
    logger.info("Analysis batch complete: batch=%s", batch_id)
    return {"batch_id": int(batch_id), "ok": True}


@app.task(bind=True, name="ml.barnes_calibration")
def run_barnes_ml_job(self, job_id: int):
    """Execute one Barnes ML control-plane job in the separate worker process."""
    from backend.app.services.barnes_ml_service import execute_barnes_ml_job

    logger.info("Barnes ML job start: job=%s", job_id)
    asyncio.run(execute_barnes_ml_job(int(job_id)))
    logger.info("Barnes ML job complete: job=%s", job_id)
    return {"job_id": int(job_id), "ok": True}


@app.task(bind=True, name="pipeline.split")
def split_video(self, experiment_id: int, raw_video_path: str, output_dir: str):
    """分割原始视频 → 象限子视频"""
    logger.info(f"Split start: exp={experiment_id}, video={raw_video_path}")
    mouse_ids, output_paths, skip_info = split_one_video(raw_video_path, output_dir)
    return {
        "experiment_id": experiment_id,
        "mouse_ids": mouse_ids,
        "output_paths": output_paths,
        "skip_info": skip_info,
    }


@app.task(bind=True, name="pipeline.track")
def track_mouse(self, experiment_id: int, video_path: str, bg_dir: str, csv_dir: str, mask_path: str | None = None):
    """追踪单只小鼠"""
    logger.info(f"Track start: exp={experiment_id}, video={video_path}")
    name, ok = track_one_mouse(video_path, bg_dir, csv_dir, mask_path)
    return {"experiment_id": experiment_id, "mouse_id": name, "ok": ok}


@app.task(bind=True, name="pipeline.analyze")
def analyze_mouse(self, experiment_id: int, csv_path: str, paradigm: str, params: dict):
    """分析单只小鼠数据"""
    logger.info(f"Analyze start: exp={experiment_id}, paradigm={paradigm}")
    try:
        tool_cls = get_tool("analyze", paradigm)
        ctx = PipelineContext(experiment_id=experiment_id, project_id=0)
        ctx.set("tracking_csv_path", csv_path)
        ctx = asyncio.run(tool_cls().execute(ctx, params))
        result = ctx.get("analysis_result")
    except KeyError:
        return {"experiment_id": experiment_id, "error": f"UNKNOWN_PARADIGM:{paradigm}"}
    except Exception:
        logger.exception("analysis worker failed: paradigm=%s", paradigm)
        return {"experiment_id": experiment_id, "error": "ANALYSIS_FAILED"}
    return {
        "experiment_id": experiment_id,
        "mouse_id": result.mouse_id,
        "indicators": result.indicators,
        "errors": result.errors,
    }
