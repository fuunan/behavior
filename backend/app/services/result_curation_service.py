"""Organize repeated complete experiments inside the mouse record."""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.experiment import AnalysisResult, Experiment, ExperimentMouse
from backend.app.models.mouse import Mouse
from backend.app.models.result_curation import MouseParadigmResultProfile


def _numeric_metrics(indicators: dict[str, Any] | None) -> dict[str, float]:
    output: dict[str, float] = {}
    for key, value in (indicators or {}).items():
        if str(key).startswith("__") or isinstance(value, bool):
            continue
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            output[str(key)] = float(value)
    return output


class ResultCurationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _mouse(self, mouse_id: int) -> Mouse:
        mouse = await self.db.get(Mouse, mouse_id)
        if mouse is None:
            raise ValueError("小鼠不存在")
        return mouse

    async def _groups(self, mouse_id: int) -> dict[str, list[tuple[ExperimentMouse, Experiment]]]:
        rows = (await self.db.execute(
            select(ExperimentMouse, Experiment)
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .where(ExperimentMouse.mouse_id == mouse_id)
            .order_by(Experiment.paradigm, ExperimentMouse.repeat_number, ExperimentMouse.performed_at)
        )).all()
        groups: dict[str, list[tuple[ExperimentMouse, Experiment]]] = defaultdict(list)
        for record, experiment in rows:
            groups[experiment.paradigm.upper()].append((record, experiment))
        return groups

    async def _latest_results(self, record_ids: list[int]) -> dict[int, AnalysisResult]:
        if not record_ids:
            return {}
        rows = list((await self.db.execute(
            select(AnalysisResult)
            .where(AnalysisResult.experiment_record_id.in_(record_ids))
            .order_by(AnalysisResult.analysis_revision, AnalysisResult.id)
        )).scalars().all())
        latest: dict[int, AnalysisResult] = {}
        for result in rows:
            if result.experiment_record_id is not None:
                latest[int(result.experiment_record_id)] = result
        return latest

    @staticmethod
    def _consistency(results: dict[int, AnalysisResult], record_ids: list[int]) -> list[dict]:
        values: dict[str, list[tuple[int, float]]] = defaultdict(list)
        for record_id in record_ids:
            result = results.get(record_id)
            for metric, value in _numeric_metrics(result.indicators if result else {}).items():
                values[metric].append((record_id, value))
        output = []
        for metric, pairs in sorted(values.items()):
            numbers = [value for _, value in pairs]
            mean = statistics.fmean(numbers)
            sd = statistics.stdev(numbers) if len(numbers) > 1 else 0.0
            output.append({
                "metric_key": metric,
                "count": len(numbers),
                "mean": mean,
                "median": statistics.median(numbers),
                "sd": sd,
                "minimum": min(numbers),
                "maximum": max(numbers),
                "cv_percent": abs(sd / mean * 100) if abs(mean) > 1e-12 else None,
                "change": numbers[-1] - numbers[0] if len(numbers) > 1 else 0.0,
                "values": [{"record_id": record_id, "value": value} for record_id, value in pairs],
            })
        return output

    @staticmethod
    def _aggregate(
        method: str,
        included_ids: list[int],
        results: dict[int, AnalysisResult],
    ) -> dict[str, Any]:
        if method == "all_sessions":
            return {}
        metrics: dict[str, list[float]] = defaultdict(list)
        for record_id in included_ids:
            for key, value in _numeric_metrics(results[record_id].indicators).items():
                metrics[key].append(value)
        output: dict[str, float] = {}
        for key, values in metrics.items():
            if method in {"latest", "specific"}:
                output[key] = values[-1]
            elif method == "median":
                output[key] = float(statistics.median(values))
            elif method == "trimmed_mean":
                if len(values) < 3:
                    raise ValueError("去除最高最低值至少需要 3 次完整实验")
                ordered = sorted(values)[1:-1]
                output[key] = float(statistics.fmean(ordered))
            else:
                output[key] = float(statistics.fmean(values))
        return output

    async def list_database(self, mouse_id: int) -> list[dict]:
        mouse = await self._mouse(mouse_id)
        groups = await self._groups(mouse_id)
        profiles = {
            item.paradigm: item for item in (await self.db.execute(
                select(MouseParadigmResultProfile).where(
                    MouseParadigmResultProfile.mouse_id == mouse_id
                )
            )).scalars().all()
        }
        output = []
        for paradigm, pairs in groups.items():
            record_ids = [record.id for record, _ in pairs]
            results = await self._latest_results(record_ids)
            available_ids = [record_id for record_id in record_ids if record_id in results]
            profile = profiles.get(paradigm)
            current_sources = [results[item].id for item in available_ids]
            if profile is None:
                selection = {
                    "record_semantics": "protocol" if paradigm == "BARNES" else "replicate",
                    "aggregation_method": "specific" if len(available_ids) == 1 else "mean",
                    "included_record_ids": available_ids if len(available_ids) == 1 else [],
                    "excluded_record_ids": [],
                    "source_analysis_ids": current_sources if len(available_ids) == 1 else [],
                    "aggregated_metrics": (
                        _numeric_metrics(results[available_ids[0]].indicators)
                        if len(available_ids) == 1 else {}
                    ),
                    "status": "ready" if len(available_ids) == 1 else "needs_curation",
                    "notes": "",
                    "automatic": len(available_ids) == 1,
                    "stale": False,
                }
            else:
                selection = {
                    "id": profile.id,
                    "record_semantics": profile.record_semantics,
                    "aggregation_method": profile.aggregation_method,
                    "included_record_ids": profile.included_record_ids or [],
                    "excluded_record_ids": profile.excluded_record_ids or [],
                    "source_analysis_ids": profile.source_analysis_ids or [],
                    "aggregated_metrics": profile.aggregated_metrics or {},
                    "status": profile.status,
                    "notes": profile.notes or "",
                    "automatic": False,
                    "stale": sorted(profile.source_analysis_ids or []) != sorted(current_sources),
                }
                if selection["stale"]:
                    selection["status"] = "stale"
            output.append({
                "mouse_id": mouse.id,
                "mouse_label": mouse.mouse_id,
                "paradigm": paradigm,
                "record_count": len(pairs),
                "analyzed_record_count": len(available_ids),
                "records": [{
                    "id": record.id,
                    "experiment_id": experiment.id,
                    "experiment_name": experiment.name,
                    "repeat_number": record.repeat_number or 1,
                    "performed_at": record.performed_at.isoformat() if record.performed_at else None,
                    "status": record.status,
                    "has_result": record.id in results,
                    "analysis_result_id": results[record.id].id if record.id in results else None,
                    "analysis_revision": results[record.id].analysis_revision if record.id in results else None,
                    "metrics": _numeric_metrics(results[record.id].indicators) if record.id in results else {},
                } for record, experiment in pairs],
                "consistency": self._consistency(results, available_ids),
                "selection": selection,
            })
        return output

    async def save_selection(self, mouse_id: int, paradigm: str, request) -> dict:
        mouse = await self._mouse(mouse_id)
        paradigm = paradigm.upper()
        groups = await self._groups(mouse_id)
        pairs = groups.get(paradigm, [])
        if not pairs:
            raise ValueError("该小鼠没有这种实验记录")
        record_ids = [record.id for record, _ in pairs]
        results = await self._latest_results(record_ids)
        available = [item for item in record_ids if item in results]
        included = list(dict.fromkeys(request.included_record_ids or []))
        if request.aggregation_method == "latest":
            included = [max(
                (record for record, _ in pairs if record.id in results),
                key=lambda item: (item.performed_at or item.created_at, item.repeat_number or 0, item.id),
            ).id]
        elif not included and request.aggregation_method not in {"specific"}:
            included = [item for item in available if item not in set(request.excluded_record_ids)]
        if request.aggregation_method == "specific" and len(included) != 1:
            raise ValueError("使用指定一次时必须且只能选择一条实验记录")
        invalid = sorted(set(included) - set(available))
        if invalid:
            raise ValueError(f"所选记录不存在或尚无分析结果: {invalid}")
        if not included:
            raise ValueError("至少纳入一条已有分析结果的完整实验记录")
        if paradigm == "BARNES" and request.record_semantics != "protocol":
            raise ValueError("Barnes 的训练日、轮次和测试属于一条完整协议，记录语义必须为 protocol")
        metrics = self._aggregate(request.aggregation_method, included, results)
        # Snapshot every currently available record revision so a later rerun
        # or newly added repeat marks this curation stale, including records
        # the user deliberately excluded from the aggregate.
        source_ids = [results[item].id for item in available]
        profile = (await self.db.execute(
            select(MouseParadigmResultProfile).where(
                MouseParadigmResultProfile.mouse_id == mouse_id,
                MouseParadigmResultProfile.paradigm == paradigm,
            )
        )).scalar_one_or_none()
        if profile is None:
            profile = MouseParadigmResultProfile(
                project_id=mouse.project_id, mouse_id=mouse_id, paradigm=paradigm
            )
            self.db.add(profile)
        profile.record_semantics = "protocol" if paradigm == "BARNES" else request.record_semantics
        profile.aggregation_method = request.aggregation_method
        profile.included_record_ids = included
        profile.excluded_record_ids = sorted(set(record_ids) - set(included))
        profile.source_analysis_ids = source_ids
        profile.aggregated_metrics = metrics
        profile.status = "ready"
        profile.notes = request.notes
        await self.db.flush()
        groups_payload = await self.list_database(mouse_id)
        return next(item for item in groups_payload if item["paradigm"] == paradigm)

    async def resolve_for_statistics(
        self,
        project_id: int,
        paradigm: str,
        mouse_ids: list[int],
        *,
        allow_updated_sources: bool = False,
    ) -> list[dict]:
        output = []
        for mouse_id in list(dict.fromkeys(mouse_ids)):
            mouse = await self._mouse(mouse_id)
            if mouse.project_id != project_id:
                raise ValueError("所选小鼠不属于当前项目")
            groups = await self.list_database(mouse_id)
            group = next((item for item in groups if item["paradigm"] == paradigm.upper()), None)
            acceptable_statuses = (
                {"ready", "stale"} if allow_updated_sources else {"ready"}
            )
            if (
                group is None
                or group["selection"]["status"] not in acceptable_statuses
            ):
                raise ValueError(f"{mouse.mouse_id} 的 {paradigm.upper()} 重复实验尚未整理")
            output.append(group)
        return output
