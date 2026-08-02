"""流水线服务 — 编排 split→track→analyze→aggregate→export"""
import asyncio
import os
import glob
import pandas as pd
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.app.pipeline.splitter import split_one_video
from backend.app.pipeline.tracker import track_one_mouse
from backend.app.analysis import ANALYZER_REGISTRY
from backend.app.storage.local import LocalFileStore
from backend.app.models.mouse import Mouse
from backend.app.models.experiment import AnalysisResult, Experiment, ExperimentMouse
from backend.app.models.preprocessing import AssetAssignment, PreprocessOutput
from backend.app.services.media_resolution_service import AssignedMediaResolver


def _analyze_csv(analyzer_cls, csv_path: str, params: dict) -> dict:
    df = pd.read_csv(csv_path)
    result = analyzer_cls().analyze(df, params)
    return {
        "mouse_id": result.mouse_id,
        "indicators": result.indicators,
        "errors": result.errors,
    }


class PipelineService:
    def __init__(self, db: AsyncSession, file_store: LocalFileStore | None = None):
        self.db = db
        self.store = file_store or LocalFileStore()

    # ==================== Split ====================

    async def split(self, experiment_id: int, raw_video_paths: list[str], project_id: int = 0) -> list[dict]:
        """分割原始视频到实验目录，自动录入小鼠到数据库"""
        exp_dir = self.store.ensure_dir(f"experiments/{experiment_id}")
        results = []
        for vpath in raw_video_paths:
            ids, outputs, skip_info = await asyncio.to_thread(
                split_one_video, vpath, str(exp_dir)
            )
            results.append({
                "video": os.path.basename(vpath),
                "mouse_ids": ids,
                "outputs": outputs,
                "skip_info": skip_info,
            })
            # 自动录入小鼠到数据库
            if project_id > 0:
                video_name = os.path.splitext(os.path.basename(vpath))[0]
                for qid in ids:
                    mouse_id = f"{video_name}_{qid}"
                    # 检查是否已存在
                    existing = await self.db.execute(
                        select(Mouse).where(Mouse.project_id == project_id, Mouse.mouse_id == mouse_id)
                    )
                    if not existing.scalar_one_or_none():
                        mouse = Mouse(project_id=project_id, mouse_id=mouse_id)
                        self.db.add(mouse)
                        await self.db.flush()
        return results

    # ==================== Track ====================

    async def track(self, experiment_id: int, mouse_ids: list[int] | None = None) -> list[dict]:
        """追踪小鼠"""
        exp_dir = self.store.get_path(f"experiments/{experiment_id}")
        if not exp_dir:
            return [{"error": "实验目录不存在"}]

        results = []
        video_assets: dict[str, str | None] = {
            path: None for path in glob.glob(str(exp_dir / "*.mp4"))
        }
        assigned = await self.db.execute(
            select(PreprocessOutput)
            .join(
                AssetAssignment,
                AssetAssignment.output_id == PreprocessOutput.id,
            )
            .where(AssetAssignment.experiment_id == experiment_id)
        )
        resolver = AssignedMediaResolver(self.db, self.store, "raw/originals")
        for output in assigned.scalars().all():
            media_path, _, _ = await resolver.resolve_preprocess_path(
                output, label=f"预处理产物 {output.id}"
            )
            mask_path = await resolver.resolve_preprocess_mask(
                output, label=f"预处理产物 {output.id}"
            )
            video_assets[str(media_path)] = str(mask_path) if mask_path else None
        for vpath, mask_path in video_assets.items():
            name = os.path.basename(vpath).rsplit('.', 1)[0]
            name, ok = await asyncio.to_thread(
                track_one_mouse, vpath, str(exp_dir), str(exp_dir), mask_path
            )
            results.append({
                "mouse_id": name,
                "ok": ok,
                "mask_applied": bool(mask_path),
                "mask_path": mask_path,
            })
        return results

    # ==================== Analyze ====================

    async def analyze(self, experiment_id: int, paradigm: str, params: dict) -> list[dict]:
        """分析小鼠数据"""
        exp_dir = self.store.get_path(f"experiments/{experiment_id}")
        if not exp_dir:
            return [{"error": "实验目录不存在"}]

        csv_files = await asyncio.to_thread(glob.glob, str(exp_dir / "*.csv"))
        if paradigm not in ANALYZER_REGISTRY:
            return [{"error": f"未知范式: {paradigm}"}]

        analyzer_cls = ANALYZER_REGISTRY[paradigm]
        results = []

        for csv_path in csv_files:
            try:
                results.append(await asyncio.to_thread(_analyze_csv, analyzer_cls, csv_path, params))
            except Exception as e:
                results.append({"mouse_id": os.path.basename(csv_path), "error": str(e)})

        # 保存分析结果到 analyzed/ 目录
        analyzed_dir = self.store.ensure_dir(f"experiments/{experiment_id}/analyzed")
        combined_path = analyzed_dir / "indicator.csv"
        rows = [{"mouse_id": r["mouse_id"], **r.get("indicators", {})} for r in results if "indicators" in r]
        if rows:
            await asyncio.to_thread(pd.DataFrame(rows).to_csv, combined_path, index=False)

        return results

    # ==================== Aggregate ====================

    async def aggregate(self, experiment_ids: list[int], filters: dict | None = None) -> pd.DataFrame | None:
        """跨批次聚合正式数据库中的最新分析版本。"""
        ids = sorted(set(experiment_ids))
        result = await self.db.execute(
            select(AnalysisResult, Mouse, Experiment, ExperimentMouse)
            .join(Mouse, Mouse.id == AnalysisResult.mouse_id)
            .join(Experiment, Experiment.id == AnalysisResult.experiment_id)
            .outerjoin(
                ExperimentMouse,
                ExperimentMouse.id == AnalysisResult.experiment_record_id,
            )
            .where(AnalysisResult.experiment_id.in_(ids))
            .order_by(AnalysisResult.analysis_revision, AnalysisResult.id)
        )
        latest: dict[tuple[int, int, int], tuple] = {}
        for analysis, mouse, experiment, record in result.all():
            key = (
                experiment.id,
                mouse.id,
                int(analysis.experiment_record_id or 0),
            )
            latest[key] = (analysis, mouse, experiment, record)
        database_rows = []
        for analysis, mouse, experiment, record in latest.values():
            row = {
                "experiment_id": experiment.id,
                "experiment_name": experiment.name,
                "experiment_record_id": analysis.experiment_record_id,
                "analysis_result_id": analysis.id,
                "analysis_revision": analysis.analysis_revision,
                "analysis_run_at": analysis.created_at.isoformat() if analysis.created_at else "",
                "mouse_db_id": mouse.id,
                "mouse_id": mouse.mouse_id,
                "paradigm": experiment.paradigm,
                "sex": mouse.sex,
                "genotype": mouse.genotype,
                "strain_name": mouse.strain_name,
                "cage_id": mouse.cage_id,
                "repeat_number": record.repeat_number if record else None,
                "performed_at": record.performed_at.isoformat() if record and record.performed_at else "",
            }
            row.update({
                str(key): value for key, value in (analysis.indicators or {}).items()
                if not str(key).startswith("__")
            })
            database_rows.append(row)
        if database_rows:
            combined = pd.DataFrame(database_rows)
            for field, allowed in (filters or {}).items():
                if field in combined.columns and allowed:
                    values = allowed if isinstance(allowed, list) else [allowed]
                    combined = combined[combined[field].isin(values)]
            return combined.reset_index(drop=True)

        # Legacy fallback for projects imported before AnalysisResult existed.
        rows = []
        for eid in ids:
            indicator_path = self.store.get_path(f"experiments/{eid}/analyzed/indicator.csv")
            if indicator_path and indicator_path.exists():
                df = await asyncio.to_thread(pd.read_csv, indicator_path)
                df["experiment_id"] = eid
                rows.append(df)
        if not rows:
            return None
        combined = pd.concat(rows, ignore_index=True)
        return combined

    # ==================== Export ====================

    async def export(
        self,
        experiment_ids: list[int],
        format: str = "wide",
        output_path: str = "",
        mouse_ids: list[int] | None = None,
    ) -> str:
        """导出结果"""
        combined = await self.aggregate(
            experiment_ids,
            {"mouse_db_id": mouse_ids} if mouse_ids else None,
        )
        if combined is None or combined.empty:
            raise ValueError("所选实验尚无可导出的正式分析结果")

        export_dir = self.store.ensure_dir("exports")
        if output_path:
            requested = Path(output_path)
            if (
                requested.is_absolute()
                or "\\" in output_path
                or output_path.startswith("//")
                or (len(output_path) >= 2 and output_path[1] == ":")
                or any(part in ("", ".", "..") for part in output_path.split("/"))
            ):
                raise ValueError("invalid_export_path")
            out_path = export_dir.joinpath(*output_path.split("/"))
            resolved_parent = out_path.parent.resolve()
            export_root = export_dir.resolve()
            if resolved_parent != export_root and export_root not in resolved_parent.parents:
                raise ValueError("invalid_export_path")
            if any(part.is_symlink() or self.store._is_reparse(part) for part in out_path.parents if part.exists()):
                raise ValueError("invalid_export_path")
            if os.path.lexists(out_path) and self.store._is_reparse(out_path):
                raise ValueError("invalid_export_path")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out = str(out_path)
        else:
            stem = f"export_{'_'.join(str(i) for i in experiment_ids)}"
            out_path = export_dir / f"{stem}.csv"
            suffix = 1
            while out_path.exists():
                out_path = export_dir / f"{stem}_{suffix}.csv"
                suffix += 1
            out = str(out_path)

        if Path(out).exists() or os.path.lexists(out):
            raise FileExistsError("export_exists")

        if format == "tidy":
            id_vars = ['mouse_id', 'experiment_id']
            tidy = pd.melt(combined, id_vars=id_vars, var_name='indicator', value_name='value')
            await asyncio.to_thread(tidy.to_csv, out, index=False)
        else:
            await asyncio.to_thread(combined.to_csv, out, index=False)
        return out
