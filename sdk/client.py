"""MouseTrackClient — Python SDK 入口。"""
import httpx
from pathlib import Path
from typing import Any


class MouseTrackClient:
    """MouseTrack REST API 客户端 — 供 Agent 和脚本直接调用。"""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        token: str | None = None,
        http_client: Any | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self._token = token
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            base_url=self.base_url,
            headers=self._auth_headers(),
            timeout=600.0,
            trust_env=False,
        )
        if token and http_client is not None:
            self._client.headers.update(self._auth_headers())

    def _auth_headers(self) -> dict:
        if self._token:
            return {"Authorization": f"Bearer {self._token}"}
        return {}

    # ==================== Auth ====================

    def login(self, email: str, password: str) -> dict:
        r = self._client.post("/api/v1/auth/login", json={"email": email, "password": password})
        r.raise_for_status()
        data = r.json()
        self._token = data["access_token"]
        self._client.headers.update(self._auth_headers())
        return data

    def register(self, email: str, password: str, display_name: str, org_name: str = "默认实验室") -> dict:
        r = self._client.post("/api/v1/auth/register", json={
            "email": email, "password": password,
            "display_name": display_name, "organization_name": org_name,
        })
        r.raise_for_status()
        data = r.json()
        self._token = data["access_token"]
        self._client.headers.update(self._auth_headers())
        return data

    def close(self):
        """关闭 HTTP 客户端"""
        if self._owns_client:
            self._client.close()

    # ==================== Projects ====================

    @property
    def projects(self):
        return _ProjectAPI(self._client)

    @property
    def experiments(self):
        return _ExperimentAPI(self._client)

    @property
    def pipelines(self):
        return _PipelineAPI(self._client)

    @property
    def workflows(self):
        return _WorkflowAPI(self._client)

    @property
    def barnes(self):
        return _BarnesAPI(self._client)

    @property
    def ml(self):
        return _MlAPI(self._client)

    @property
    def agent(self):
        return _AgentAPI(self._client)

    @property
    def plotting(self):
        return _PlottingAPI(self._client)

    @property
    def preprocessing(self):
        return _PreprocessingAPI(self._client)


class _ProjectAPI:
    def __init__(self, client: httpx.Client):
        self._c = client

    def list_all(self) -> list[dict]:
        r = self._c.get("/api/v1/projects")
        r.raise_for_status()
        return r.json()

    def create(self, name: str, description: str = "") -> dict:
        r = self._c.post("/api/v1/projects", json={"name": name, "description": description})
        r.raise_for_status()
        return r.json()

    def delete(self, project_id: int) -> None:
        r = self._c.delete(f"/api/v1/projects/{project_id}")
        r.raise_for_status()

    # ==================== Mice ====================

    @property
    def mice(self):
        return _MouseAPI(self._c)


class _MouseAPI:
    def __init__(self, client: httpx.Client):
        self._c = client

    def list_all(self, project_id: int, genotype: str | None = None, sex: str | None = None, status: str | None = None) -> list[dict]:
        params = {"project_id": project_id}
        if genotype:
            params["genotype"] = genotype
        if sex:
            params["sex"] = sex
        if status:
            params["status"] = status
        r = self._c.get("/api/v1/mice", params=params)
        r.raise_for_status()
        return r.json()

    def create(self, project_id: int, **kwargs) -> dict:
        r = self._c.post(f"/api/v1/mice?project_id={project_id}", json=kwargs)
        r.raise_for_status()
        return r.json()

    def update(self, mouse_id: int, **kwargs) -> dict:
        r = self._c.patch(f"/api/v1/mice/{mouse_id}", json=kwargs)
        r.raise_for_status()
        return r.json()

    def batch_update(self, mouse_ids: list[int], updates: dict) -> dict:
        r = self._c.post("/api/v1/mice/batch", json={"mouse_ids": mouse_ids, "updates": updates})
        r.raise_for_status()
        return r.json()

    def add_life_event(self, mouse_id: int, event_date: str, event_type: str, detail: str = "") -> dict:
        r = self._c.post(f"/api/v1/mice/{mouse_id}/life-events", json={
            "event_date": event_date, "event_type": event_type, "detail": detail,
        })
        r.raise_for_status()
        return r.json()

    def batch_add_life_event(
        self,
        mouse_ids: list[int],
        event_date: str,
        event_type: str,
        detail: str = "",
    ) -> dict:
        r = self._c.post("/api/v1/mice/batch/life-events", json={
            "mouse_ids": mouse_ids,
            "event_date": event_date,
            "event_type": event_type,
            "detail": detail,
        })
        r.raise_for_status()
        return r.json()

    def delete(self, mouse_id: int) -> None:
        r = self._c.delete(f"/api/v1/mice/{mouse_id}")
        r.raise_for_status()

    def import_rows(self, project_id: int, rows: list[dict]) -> dict:
        r = self._c.post("/api/v1/mice/import", json={
            "project_id": project_id,
            "rows": rows,
        })
        r.raise_for_status()
        return r.json()

    def export_rows(self, project_id: int) -> dict:
        r = self._c.get("/api/v1/mice/export", params={"project_id": project_id})
        r.raise_for_status()
        return r.json()

    def list_experiments(self, mouse_id: int) -> list[dict]:
        r = self._c.get(f"/api/v1/mice/{mouse_id}/experiments")
        r.raise_for_status()
        return r.json()

    def create_experiment(
        self,
        mouse_id: int,
        name: str,
        paradigm: str,
        performed_at: str,
        **kwargs,
    ) -> dict:
        r = self._c.post(f"/api/v1/mice/{mouse_id}/experiments", json={
            "name": name,
            "paradigm": paradigm,
            "performed_at": performed_at,
            **kwargs,
        })
        r.raise_for_status()
        return r.json()

    def update_experiment(
        self, mouse_id: int, record_id: int, **updates
    ) -> dict:
        r = self._c.patch(
            f"/api/v1/mice/{mouse_id}/experiments/{record_id}",
            json=updates,
        )
        r.raise_for_status()
        return r.json()

    def delete_experiment(self, mouse_id: int, record_id: int) -> None:
        r = self._c.delete(
            f"/api/v1/mice/{mouse_id}/experiments/{record_id}"
        )
        r.raise_for_status()

    def experiment_database(self, mouse_id: int) -> list[dict]:
        """按实验类型读取完整实验记录、重复一致性和统计纳入状态。"""
        r = self._c.get(f"/api/v1/mice/{mouse_id}/experiment-database")
        r.raise_for_status()
        return r.json()

    def save_result_selection(
        self,
        mouse_id: int,
        paradigm: str,
        *,
        record_semantics: str,
        aggregation_method: str,
        included_record_ids: list[int] | None = None,
        excluded_record_ids: list[int] | None = None,
        notes: str = "",
    ) -> dict:
        r = self._c.put(
            f"/api/v1/mice/{mouse_id}/experiment-database/{paradigm}/selection",
            json={
                "record_semantics": record_semantics,
                "aggregation_method": aggregation_method,
                "included_record_ids": included_record_ids or [],
                "excluded_record_ids": excluded_record_ids or [],
                "notes": notes,
            },
        )
        r.raise_for_status()
        return r.json()


class _ExperimentAPI:
    def __init__(self, client: httpx.Client):
        self._c = client

    def list_all(self, project_id: int) -> list[dict]:
        r = self._c.get("/api/v1/experiments", params={"project_id": project_id})
        r.raise_for_status()
        return r.json()

    def list_records(self, project_id: int) -> list[dict]:
        """列出项目中的逐鼠实验记录（推荐的业务选择单位）。"""
        r = self._c.get(
            "/api/v1/experiments/records",
            params={"project_id": project_id},
        )
        r.raise_for_status()
        return r.json()

    def create(self, project_id: int, name: str, paradigm: str, experiment_date: str | None = None, performed_at: str | None = None, params: dict | None = None, mouse_ids: list[int] | None = None) -> dict:
        body = {"name": name, "paradigm": paradigm}
        if experiment_date:
            body["experiment_date"] = experiment_date
        if performed_at:
            body["performed_at"] = performed_at
        if params:
            body["params"] = params
        if mouse_ids:
            body["mouse_ids"] = mouse_ids
        r = self._c.post(f"/api/v1/experiments?project_id={project_id}", json=body)
        r.raise_for_status()
        return r.json()

    def get(self, experiment_id: int) -> dict:
        r = self._c.get(f"/api/v1/experiments/{experiment_id}")
        r.raise_for_status()
        return r.json()

    def delete(self, experiment_id: int) -> None:
        r = self._c.delete(f"/api/v1/experiments/{experiment_id}")
        r.raise_for_status()

    def list_mice(self, experiment_id: int) -> list[dict]:
        r = self._c.get(f"/api/v1/experiments/{experiment_id}/mice")
        r.raise_for_status()
        return r.json()

    def set_mice(self, experiment_id: int, mouse_ids: list[int]) -> list[dict]:
        r = self._c.put(
            f"/api/v1/experiments/{experiment_id}/mice",
            json={"mouse_ids": mouse_ids},
        )
        r.raise_for_status()
        return r.json()


class _PipelineAPI:
    def __init__(self, client: httpx.Client):
        self._c = client

    def split(self, experiment_id: int, raw_video_paths: list[str]) -> dict:
        r = self._c.post("/api/v1/pipelines/split", json={
            "experiment_id": experiment_id,
            "raw_video_paths": raw_video_paths,
        })
        r.raise_for_status()
        return r.json()

    def track(self, experiment_id: int, mouse_ids: list[int] | None = None) -> dict:
        r = self._c.post("/api/v1/pipelines/track", json={
            "experiment_id": experiment_id,
            "mouse_ids": mouse_ids,
        })
        r.raise_for_status()
        return r.json()

    def analyze(self, experiment_id: int, params: dict | None = None) -> dict:
        r = self._c.post("/api/v1/pipelines/analyze", json={
            "experiment_id": experiment_id,
            "params": params or {},
        })
        r.raise_for_status()
        return r.json()

    def aggregate(self, experiment_ids: list[int], filters: dict | None = None) -> dict:
        r = self._c.post("/api/v1/pipelines/aggregate", json={
            "experiment_ids": experiment_ids,
            "filters": filters or {},
        })
        r.raise_for_status()
        return r.json()

    def export(self, experiment_ids: list[int], format: str = "tidy", output_path: str = "") -> dict:
        r = self._c.post("/api/v1/pipelines/export", json={
            "experiment_ids": experiment_ids,
            "format": format,
            "output_path": output_path,
        })
        r.raise_for_status()
        return r.json()


class _WorkflowAPI:
    """五范式共用的导入、标定、分析和结果接口。"""

    def __init__(self, client: httpx.Client):
        self._c = client

    def paradigms(self) -> list[dict]:
        r = self._c.get("/api/v1/workflows/paradigms")
        r.raise_for_status()
        return r.json()

    def get(self, experiment_id: int) -> dict:
        r = self._c.get(f"/api/v1/workflows/experiments/{experiment_id}")
        r.raise_for_status()
        return r.json()

    def preview_import(
        self,
        experiment_id: int,
        paths: list[str],
        inspect_video: bool = True,
    ) -> dict:
        r = self._c.post(
            f"/api/v1/workflows/experiments/{experiment_id}/import/preview",
            json={"paths": paths, "inspect_video": inspect_video},
        )
        r.raise_for_status()
        return r.json()

    def confirm_import(
        self,
        experiment_id: int,
        rows: list[dict],
        ingestion_strategy: str = "auto",
        materialize: bool = True,
    ) -> dict:
        r = self._c.post(
            f"/api/v1/workflows/experiments/{experiment_id}/import/confirm",
            json={
                "rows": rows,
                "ingestion_strategy": ingestion_strategy,
                "materialize": materialize,
            },
        )
        r.raise_for_status()
        return r.json()

    def set_calibration(
        self,
        experiment_id: int,
        scope: str,
        config: dict,
        video_overrides: dict | None = None,
        save_as_default: bool = False,
    ) -> dict:
        r = self._c.put(
            f"/api/v1/workflows/experiments/{experiment_id}/calibrations/{scope}",
            json={
                "config": config,
                "video_overrides": video_overrides or {},
                "save_as_default": save_as_default,
            },
        )
        r.raise_for_status()
        return r.json()

    def analyze(
        self,
        experiment_id: int,
        subject_label: str,
        *,
        mouse_id: int | None = None,
        video_id: str | None = None,
        tracking_mode: str | None = None,
        tracking_params: dict | None = None,
        tracking_csv_path: str | None = None,
        tracking_csv_paths: dict[str, str] | None = None,
        tracking_data: list[dict] | dict[str, list[dict]] | None = None,
        params: dict | None = None,
    ) -> dict:
        r = self._c.post(
            f"/api/v1/workflows/experiments/{experiment_id}/analyze",
            json={
                "subject_label": subject_label,
                "mouse_id": mouse_id,
                "video_id": video_id,
                "tracking_mode": tracking_mode,
                "tracking_params": tracking_params or {},
                "tracking_csv_path": tracking_csv_path,
                "tracking_csv_paths": tracking_csv_paths,
                "tracking_data": tracking_data,
                "params": params or {},
            },
        )
        r.raise_for_status()
        return r.json()

    def results(self, experiment_id: int) -> dict:
        r = self._c.get(f"/api/v1/workflows/experiments/{experiment_id}/results")
        r.raise_for_status()
        return r.json()

    def readiness(self, experiment_id: int, mouse_id: int) -> dict:
        r = self._c.get(
            f"/api/v1/workflows/experiments/{experiment_id}/mice/{mouse_id}/readiness"
        )
        r.raise_for_status()
        return r.json()

    def resolve_review(
        self,
        experiment_id: int,
        event_id: str,
        action: str = "confirm",
        corrected_value: Any = None,
        note: str = "",
    ) -> dict:
        r = self._c.post(
            f"/api/v1/workflows/experiments/{experiment_id}/reviews/{event_id}",
            json={
                "action": action,
                "corrected_value": corrected_value,
                "note": note,
            },
        )
        r.raise_for_status()
        return r.json()


class _PlottingAPI:
    """结果数据集、绘图项目和无界面导出。"""

    def __init__(self, client: httpx.Client):
        self._c = client

    def create_dataset(
        self,
        experiment_ids: list[int] | None = None,
        name: str = "",
        *,
        experiment_record_ids: list[int] | None = None,
    ) -> dict:
        r = self._c.post("/api/v1/plotting/datasets", json={
            "experiment_ids": experiment_ids or [],
            "experiment_record_ids": experiment_record_ids or [],
            "name": name,
        })
        r.raise_for_status()
        return r.json()

    def create_dataset_from_records(
        self, experiment_record_ids: list[int], name: str = ""
    ) -> dict:
        return self.create_dataset(
            name=name,
            experiment_record_ids=experiment_record_ids,
        )

    def create_curated_dataset(
        self,
        project_id: int,
        paradigm: str,
        mouse_ids: list[int],
        name: str = "",
    ) -> dict:
        """按实验类型和小鼠档案中确认的规则创建统计数据集。"""
        r = self._c.post("/api/v1/plotting/curated-datasets", json={
            "project_id": project_id,
            "paradigm": paradigm,
            "mouse_ids": mouse_ids,
            "name": name,
        })
        r.raise_for_status()
        return r.json()

    def get_dataset(self, dataset_id: int) -> dict:
        r = self._c.get(f"/api/v1/plotting/datasets/{dataset_id}")
        r.raise_for_status()
        return r.json()

    def recommended_recipe(self, dataset_id: int) -> dict:
        r = self._c.get(
            f"/api/v1/plotting/datasets/{dataset_id}/recommended-recipe"
        )
        r.raise_for_status()
        return r.json()

    def create_project(
        self, dataset_id: int, name: str = "", recipe: dict | None = None
    ) -> dict:
        r = self._c.post("/api/v1/plotting/projects", json={
            "dataset_id": dataset_id,
            "name": name,
            "recipe": recipe,
        })
        r.raise_for_status()
        return r.json()

    def get_project(self, plot_project_id: int) -> dict:
        r = self._c.get(f"/api/v1/plotting/projects/{plot_project_id}")
        r.raise_for_status()
        return r.json()

    def update_project(
        self,
        plot_project_id: int,
        *,
        name: str | None = None,
        recipe: dict | None = None,
    ) -> dict:
        body = {}
        if name is not None:
            body["name"] = name
        if recipe is not None:
            body["recipe"] = recipe
        r = self._c.patch(
            f"/api/v1/plotting/projects/{plot_project_id}", json=body
        )
        r.raise_for_status()
        return r.json()

    def render(
        self, plot_project_id: int, format: str = "png", dpi: int = 180
    ) -> dict:
        r = self._c.post(
            f"/api/v1/plotting/projects/{plot_project_id}/render",
            json={"format": format, "dpi": dpi},
        )
        r.raise_for_status()
        return r.json()


class _PreprocessingAPI:
    """项目级原始录像、预处理产物和实验小鼠分配。"""

    def __init__(self, client: httpx.Client):
        self._c = client

    def register_recordings(
        self, project_id: int, paths: list[str]
    ) -> list[dict]:
        r = self._c.post("/api/v1/preprocessing/recordings/register", json={
            "project_id": project_id,
            "paths": paths,
        })
        r.raise_for_status()
        return r.json()

    def upload_folder(
        self, project_id: int, folder_path: str
    ) -> list[dict]:
        root = Path(folder_path).expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"视频文件夹不存在: {root}")
        supported = {".avi", ".mp4", ".mov", ".mkv", ".wmv", ".m4v"}
        paths = sorted(
            path for path in root.rglob("*")
            if path.is_file() and path.suffix.lower() in supported
        )
        if not paths:
            raise ValueError("文件夹及其子文件夹中没有支持的视频")
        handles = [path.open("rb") for path in paths]
        try:
            r = self._c.post(
                "/api/v1/preprocessing/recordings/upload-folder",
                data={
                    "project_id": str(project_id),
                    "relative_paths": [
                        f"{root.name}/{path.relative_to(root).as_posix()}"
                        for path in paths
                    ],
                },
                files=[
                    ("files", (path.name, handle, "application/octet-stream"))
                    for path, handle in zip(paths, handles)
                ],
            )
            r.raise_for_status()
            return r.json()
        finally:
            for handle in handles:
                handle.close()

    def list_recordings(self, project_id: int | None = None) -> list[dict]:
        r = self._c.get(
            "/api/v1/preprocessing/recordings",
            params={"project_id": project_id} if project_id else {},
        )
        r.raise_for_status()
        return r.json()

    def raw_library_info(self) -> dict:
        r = self._c.get("/api/v1/preprocessing/recordings/library-info")
        r.raise_for_status()
        return r.json()

    def sync_raw_library(self, project_id: int | None = None) -> list[dict]:
        r = self._c.post(
            "/api/v1/preprocessing/recordings/sync-library",
            params={"project_id": project_id} if project_id else {},
        )
        r.raise_for_status()
        return r.json()

    def update_recording(self, recording_id: int, **changes) -> dict:
        r = self._c.patch(
            f"/api/v1/preprocessing/recordings/{recording_id}",
            json=changes,
        )
        r.raise_for_status()
        return r.json()

    def delete_recording(self, recording_id: int) -> dict:
        r = self._c.delete(
            f"/api/v1/preprocessing/recordings/{recording_id}"
        )
        r.raise_for_status()
        return r.json()

    def recording_lineage(self, recording_id: int) -> dict:
        r = self._c.get(
            f"/api/v1/preprocessing/recordings/{recording_id}/lineage"
        )
        r.raise_for_status()
        return r.json()

    def create_acquisition(
        self,
        *,
        name: str,
        recording_ids: list[int],
        assignment_rules: list[dict],
        project_id: int | None = None,
        paradigm: str = "",
        acquired_at: str | None = None,
        notes: str = "",
    ) -> dict:
        r = self._c.post("/api/v1/preprocessing/acquisitions", json={
            "project_id": project_id,
            "name": name,
            "paradigm": paradigm,
            "acquired_at": acquired_at,
            "notes": notes,
            "recording_ids": recording_ids,
            "assignment_rules": assignment_rules,
        })
        r.raise_for_status()
        return r.json()

    def acquisition_drafts(self, acquisition_id: int) -> list[dict]:
        r = self._c.get(
            f"/api/v1/preprocessing/acquisitions/"
            f"{acquisition_id}/assignment-drafts"
        )
        r.raise_for_status()
        return r.json()

    def confirm_acquisition_drafts(
        self, acquisition_id: int, output_ids: list[int] | None = None
    ) -> list[dict]:
        r = self._c.post(
            f"/api/v1/preprocessing/acquisitions/"
            f"{acquisition_id}/assignment-drafts/confirm",
            json={"output_ids": output_ids or []},
        )
        r.raise_for_status()
        return r.json()

    def create_recipe(
        self,
        project_id: int,
        name: str,
        operations: list[dict],
        materialize: bool = False,
    ) -> dict:
        r = self._c.post("/api/v1/preprocessing/recipes", json={
            "project_id": project_id,
            "name": name,
            "operations": operations,
            "materialize": materialize,
        })
        r.raise_for_status()
        return r.json()

    def execute(self, recording_id: int, recipe_id: int) -> dict:
        r = self._c.post("/api/v1/preprocessing/runs", json={
            "recording_id": recording_id,
            "recipe_id": recipe_id,
        })
        r.raise_for_status()
        return r.json()

    def execute_batch(
        self, recording_ids: list[int], recipe_id: int
    ) -> dict:
        r = self._c.post("/api/v1/preprocessing/runs/batch", json={
            "recording_ids": recording_ids,
            "recipe_id": recipe_id,
        })
        r.raise_for_status()
        return r.json()

    def list_outputs(self, project_id: int) -> list[dict]:
        r = self._c.get(
            "/api/v1/preprocessing/outputs",
            params={"project_id": project_id},
        )
        r.raise_for_status()
        return r.json()

    def assign(
        self,
        output_id: int,
        experiment_id: int,
        *,
        mouse_id: int,
        slot_key: str,
        role: str = "focal",
        session_number: int | None = None,
        trial_number: int | None = None,
        assignment_note: str = "",
    ) -> dict:
        r = self._c.post("/api/v1/preprocessing/assignments", json={
            "output_id": output_id,
            "experiment_id": experiment_id,
            "mouse_id": mouse_id,
            "role": role,
            "slot_key": slot_key,
            "session_number": session_number,
            "trial_number": trial_number,
            "assignment_note": assignment_note,
        })
        r.raise_for_status()
        return r.json()

    def list_assignments(
        self, experiment_id: int | None = None
    ) -> list[dict]:
        r = self._c.get(
            "/api/v1/preprocessing/assignments",
            params={"experiment_id": experiment_id} if experiment_id else {},
        )
        r.raise_for_status()
        return r.json()

    def delete_assignment(self, assignment_id: int) -> None:
        r = self._c.delete(
            f"/api/v1/preprocessing/assignments/{assignment_id}"
        )
        r.raise_for_status()


class _BarnesAPI:
    """Barnes 导入、标定、分析和复核。"""

    def __init__(self, client: httpx.Client):
        self._c = client

    def workflow(self, experiment_id: int) -> dict:
        r = self._c.get(f"/api/v1/barnes/experiments/{experiment_id}")
        r.raise_for_status()
        return r.json()

    def preview_import(self, experiment_id: int, paths: list[str], inspect_video: bool = True) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/import/preview",
            json={"paths": paths, "inspect_video": inspect_video},
        )
        r.raise_for_status()
        return r.json()

    def confirm_import(
        self,
        experiment_id: int,
        project_id: int,
        rows: list[dict],
        ingestion_strategy: str = "auto",
        materialize: bool = True,
    ) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/import/confirm",
            json={
                "project_id": project_id,
                "rows": rows,
                "ingestion_strategy": ingestion_strategy,
                "materialize": materialize,
            },
        )
        r.raise_for_status()
        return r.json()

    def set_calibration(
        self,
        experiment_id: int,
        mouse_label: str,
        *,
        target_hole: int,
        holes: list[dict],
        arena: dict | None = None,
        pixel2cm: float = 1.0,
        max_duration_sec: float = 300.0,
        video_overrides: dict | None = None,
    ) -> dict:
        r = self._c.put(
            f"/api/v1/barnes/experiments/{experiment_id}/calibrations/{mouse_label}",
            json={
                "target_hole": target_hole,
                "holes": holes,
                "arena": arena or {},
                "pixel2cm": pixel2cm,
                "max_duration_sec": max_duration_sec,
                "video_overrides": video_overrides or {},
            },
        )
        r.raise_for_status()
        return r.json()

    def analyze(
        self,
        experiment_id: int,
        mouse_label: str,
        *,
        mouse_id: int | None = None,
        video_id: str | None = None,
        tracking_csv_path: str | None = None,
        tracking_data: list[dict] | None = None,
        params: dict | None = None,
    ) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/analyze",
            json={
                "mouse_label": mouse_label,
                "mouse_id": mouse_id,
                "video_id": video_id,
                "tracking_csv_path": tracking_csv_path,
                "tracking_data": tracking_data,
                "params": params or {},
            },
        )
        r.raise_for_status()
        return r.json()

    def resolve_review(
        self,
        experiment_id: int,
        event_id: str,
        action: str,
        corrected_time_sec: float | None = None,
        note: str = "",
    ) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/reviews/{event_id}",
            json={
                "action": action,
                "corrected_time_sec": corrected_time_sec,
                "note": note,
            },
        )
        r.raise_for_status()
        return r.json()

    def results(self, experiment_id: int) -> dict:
        r = self._c.get(f"/api/v1/barnes/experiments/{experiment_id}/results")
        r.raise_for_status()
        return r.json()

    @property
    def ml(self):
        return _BarnesMLAPI(self._c)


class _MlAPI:
    """ML control-plane methods shared by the web and Agent contracts."""

    def __init__(self, client: httpx.Client):
        self._c = client

    def capabilities(self) -> dict:
        r = self._c.get("/api/v1/ml/capabilities")
        r.raise_for_status()
        return r.json()

    def workers(self) -> list[dict]:
        r = self._c.get("/api/v1/ml/workers")
        r.raise_for_status()
        return r.json()

    def register_worker(
        self,
        worker_key: str,
        runtime_id: str = "builtin-cpu",
        runtime_version: str = "1",
        task_types: list[str] | None = None,
        capabilities: dict | None = None,
    ) -> dict:
        r = self._c.post("/api/v1/ml/workers/register", json={
            "worker_key": worker_key,
            "runtime_id": runtime_id,
            "runtime_version": runtime_version,
            "task_types": task_types or [
                "barnes.calibration.train",
                "barnes.calibration.evaluate",
                "barnes.calibration.infer",
            ],
            "capabilities": capabilities or {},
        })
        r.raise_for_status()
        return r.json()

    def job(self, job_id: int) -> dict:
        r = self._c.get(f"/api/v1/ml/jobs/{job_id}")
        r.raise_for_status()
        return r.json()


class _BarnesMLAPI:
    """Barnes auxiliary calibration Dataset/Annotation/Model API."""

    def __init__(self, client: httpx.Client):
        self._c = client

    def contract(self, experiment_id: int) -> dict:
        r = self._c.get(f"/api/v1/barnes/experiments/{experiment_id}/ml/contract")
        r.raise_for_status()
        return r.json()

    def create_dataset(
        self,
        experiment_id: int,
        name: str,
        observation_unit_ids: list[int],
        *,
        dataset_key: str = "barnes-calibration",
        metadata: dict | None = None,
    ) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/datasets",
            json={
                "name": name,
                "observation_unit_ids": observation_unit_ids,
                "dataset_key": dataset_key,
                "metadata": metadata or {},
            },
        )
        r.raise_for_status()
        return r.json()

    def dataset(self, experiment_id: int, dataset_id: int) -> dict:
        r = self._c.get(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/datasets/{dataset_id}"
        )
        r.raise_for_status()
        return r.json()

    def suggest(self, experiment_id: int, dataset_id: int, algorithm: str = "builtin-barnes-calibration-v1") -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/datasets/{dataset_id}/suggestions",
            json={"algorithm": algorithm},
        )
        r.raise_for_status()
        return r.json()

    def freeze(self, experiment_id: int, dataset_id: int) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/datasets/{dataset_id}/freeze"
        )
        r.raise_for_status()
        return r.json()

    def confirm_annotation(
        self,
        experiment_id: int,
        annotation_id: int,
        calibration: dict,
        note: str = "",
    ) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/annotations/{annotation_id}/confirm",
            json={"calibration": calibration, "note": note},
        )
        r.raise_for_status()
        return r.json()

    def train(
        self,
        experiment_id: int,
        dataset_id: int,
        *,
        model_key: str = "barnes-calibration",
        version_label: str = "v1",
        model_type: str = "barnes-calibration-heuristic",
    ) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/models/train",
            json={
                "dataset_id": dataset_id,
                "model_key": model_key,
                "version_label": version_label,
                "model_type": model_type,
            },
        )
        r.raise_for_status()
        return r.json()

    def evaluate(self, experiment_id: int, model_version_id: int) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/models/{model_version_id}/evaluate",
            json={"model_version_id": model_version_id},
        )
        r.raise_for_status()
        return r.json()

    def publish(self, experiment_id: int, model_version_id: int, approval_note: str = "") -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/models/{model_version_id}/publish",
            json={"model_version_id": model_version_id, "approval_note": approval_note},
        )
        r.raise_for_status()
        return r.json()

    def infer(self, experiment_id: int, model_version_id: int, observation_unit_id: int) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/inference",
            json={
                "model_version_id": model_version_id,
                "observation_unit_id": observation_unit_id,
            },
        )
        r.raise_for_status()
        return r.json()

    def inference(self, experiment_id: int, inference_id: int) -> dict:
        r = self._c.get(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/inference/{inference_id}"
        )
        r.raise_for_status()
        return r.json()

    def model(self, experiment_id: int, model_version_id: int) -> dict:
        r = self._c.get(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/models/{model_version_id}"
        )
        r.raise_for_status()
        return r.json()

    def job(self, experiment_id: int, job_id: int) -> dict:
        r = self._c.get(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/jobs/{job_id}"
        )
        r.raise_for_status()
        return r.json()

    def cancel(self, experiment_id: int, job_id: int) -> dict:
        r = self._c.post(
            f"/api/v1/barnes/experiments/{experiment_id}/ml/jobs/{job_id}/cancel"
        )
        r.raise_for_status()
        return r.json()


class _AgentAPI:
    def __init__(self, client: httpx.Client):
        self._c = client

    def capabilities(self) -> dict:
        r = self._c.get("/api/v1/agent/capabilities")
        r.raise_for_status()
        return r.json()

    def mcp(self, method: str, params: dict | None = None, request_id: str | int = 1) -> dict:
        r = self._c.post(
            "/api/v1/agent/mcp",
            json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}},
        )
        r.raise_for_status()
        return r.json()


# Backward-compatible import for existing automation written before the
# MouseTrack product rename.
BehaviorAppClient = MouseTrackClient
