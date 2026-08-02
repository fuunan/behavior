"""面向本机 Agent 的能力发现与 MCP JSON-RPC 入口。"""
from __future__ import annotations

from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_user
from backend.app.config import get_settings
from backend.app.models.base import get_db
from backend.app.models.experiment import Experiment
from backend.app.models.mouse import Mouse
from backend.app.models.project import Project
from backend.app.models.user import User
from backend.app.paradigms import list_paradigm_definitions
from backend.app.schemas.barnes import (
    BarnesCalibrationRequest,
    BarnesImportPreviewRequest,
    BarnesReviewResolveRequest,
    MCPRequest,
)
from backend.app.schemas.barnes_ml import (
    BarnesMlAnnotationConfirmRequest,
    BarnesMlDatasetCreateRequest,
    BarnesMlEvaluateRequest,
    BarnesMlInferenceRequest,
    BarnesMlPublishRequest,
    BarnesMlSuggestionRequest,
    BarnesMlTrainRequest,
)
from backend.app.schemas.plotting import PlotRecipe
from backend.app.schemas.result_curation import ResultCurationUpdate
from backend.app.schemas.experiment import (
    MouseExperimentRecordCreate,
    MouseExperimentRecordUpdate,
)
from backend.app.schemas.preprocessing import (
    AssetAssignmentCreate, PreprocessOperation, RawAcquisitionCreate,
)
from backend.app.services.barnes_service import BarnesService
from backend.app.services.analysis_run_service import AnalysisRunCoordinator
from backend.app.services.plotting_service import PlottingService
from backend.app.services.preprocessing_service import PreprocessingServices
from backend.app.services.observation_service import ObservationService
from backend.app.services.workflow_service import WorkflowService
from backend.app.services.experiment_service import ExperimentService
from backend.app.services.result_curation_service import ResultCurationService
from backend.app.services.barnes_ml_service import (
    BarnesMlService,
    annotation_payload,
    dataset_payload,
    inference_payload,
    model_payload,
    _job_payload,
)
from backend.app.services.barnes_ml_worker import dispatch_barnes_ml_job
from backend.app.storage.local import LocalFileStore

router = APIRouter()


MCP_TOOLS = [
    {
        "name": "behaviorapp.register_raw_recordings",
        "description": "在项目级登记和检查原始录像，不把录像直接绑定给小鼠。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "integer", "minimum": 1},
                "paths": {
                    "type": "array", "items": {"type": "string"}, "minItems": 1
                },
            },
            "required": ["project_id", "paths"],
        },
    },
    {
        "name": "behaviorapp.list_raw_recordings",
        "description": "列出项目内 Raw 素材库档案；路径使用可随项目移动的相对存储键。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": ["integer", "null"], "minimum": 1}
            },
        },
    },
    {
        "name": "behaviorapp.update_raw_recording",
        "description": "修改 Raw 素材的显示名称、说明和标签，不改写原始视频。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recording_id": {"type": "integer", "minimum": 1},
                "display_name": {"type": "string"},
                "notes": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["recording_id"],
        },
    },
    {
        "name": "behaviorapp.get_raw_recording_lineage",
        "description": "查询原片、预处理子单元和小鼠实验记录之间的完整溯源关系。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recording_id": {"type": "integer", "minimum": 1}
            },
            "required": ["recording_id"],
        },
    },
    {
        "name": "behaviorapp.delete_raw_recording",
        "description": "将没有任何预处理产物或实验引用的 Raw 原片安全移入项目 trash；存在引用时拒绝。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recording_id": {"type": "integer", "minimum": 1}
            },
            "required": ["recording_id"],
        },
    },
    {
        "name": "behaviorapp.create_raw_acquisition",
        "description": "保存用户确认的采集记录和技术子单元到实验槽位的自动分配规则。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": ["integer", "null"], "minimum": 1},
                "name": {"type": "string", "minLength": 1},
                "paradigm": {"type": "string"},
                "acquired_at": {"type": ["string", "null"]},
                "notes": {"type": "string"},
                "recording_ids": {
                    "type": "array", "items": {"type": "integer"}, "minItems": 1
                },
                "assignment_rules": {
                    "type": "array", "items": {"type": "object"}
                },
            },
            "required": ["name", "recording_ids", "assignment_rules"],
        },
    },
    {
        "name": "behaviorapp.confirm_raw_assignment_drafts",
        "description": "生成并确认采集记录中唯一匹配的自动分配草稿；冲突项不会写入正式实验记录。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "acquisition_id": {"type": "integer", "minimum": 1},
                "output_ids": {
                    "type": "array", "items": {"type": "integer"}
                },
            },
            "required": ["acquisition_id"],
        },
    },
    {
        "name": "behaviorapp.create_preprocess_recipe",
        "description": "创建网格切割、自定义 ROI、圆形/多边形活动区域掩膜或直通预处理配方。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "integer", "minimum": 1},
                "name": {"type": "string", "minLength": 1},
                "operations": {
                    "type": "array", "items": {"type": "object"}, "minItems": 1
                },
                "materialize": {"type": "boolean"},
            },
            "required": ["project_id", "name", "operations"],
        },
    },
    {
        "name": "behaviorapp.execute_preprocessing",
        "description": "对一份原始录像执行配方，生成尚未绑定小鼠的标准视频产物。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recording_id": {"type": "integer", "minimum": 1},
                "recipe_id": {"type": "integer", "minimum": 1},
            },
            "required": ["recording_id", "recipe_id"],
        },
    },
    {
        "name": "behaviorapp.execute_preprocessing_batch",
        "description": "对多份原始录像执行同一配方，汇总生成未绑定小鼠的技术子单元。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recording_ids": {
                    "type": "array", "items": {"type": "integer"}, "minItems": 1
                },
                "recipe_id": {"type": "integer", "minimum": 1},
            },
            "required": ["recording_ids", "recipe_id"],
        },
    },
    {
        "name": "behaviorapp.assign_preprocess_output",
        "description": "由人或受控 Agent 将质控后的子单元精确分配给逐鼠实验槽位。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_id": {"type": "integer", "minimum": 1},
                "experiment_id": {"type": "integer", "minimum": 1},
                "mouse_id": {"type": "integer", "minimum": 1},
                "role": {"enum": ["focal", "stimulus", "partner", "reference"]},
                "slot_key": {"type": "string", "minLength": 1},
                "session_number": {"type": ["integer", "null"], "minimum": 1},
                "trial_number": {"type": ["integer", "null"], "minimum": 1},
                "assignment_note": {"type": "string"},
                "phase": {"type": "string"},
                "trial": {"type": "string"},
            },
            "required": ["output_id", "experiment_id", "mouse_id", "slot_key"],
        },
    },
    {
        "name": "behaviorapp.get_experiment_readiness",
        "description": "读取指定逐鼠实验记录的输入槽位、已分配子单元、缺失项和分析就绪状态。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "mouse_id": {"type": "integer", "minimum": 1},
            },
            "required": ["experiment_id", "mouse_id"],
        },
    },
    {
        "name": "behaviorapp.get_mouse_experiment_database",
        "description": "按实验类型读取一只小鼠的完整实验记录、重复一致性和统计纳入状态。",
        "inputSchema": {
            "type": "object",
            "properties": {"mouse_id": {"type": "integer", "minimum": 1}},
            "required": ["mouse_id"],
        },
    },
    {
        "name": "behaviorapp.save_mouse_result_selection",
        "description": "保存一只小鼠某实验类型的完整记录纳入与聚合规则；Barnes 只能使用完整协议语义。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mouse_id": {"type": "integer", "minimum": 1},
                "paradigm": {"type": "string"},
                "record_semantics": {"enum": ["replicate", "retest", "longitudinal", "protocol"]},
                "aggregation_method": {"enum": ["all_sessions", "latest", "specific", "mean", "median", "trimmed_mean", "manual_mean"]},
                "included_record_ids": {"type": "array", "items": {"type": "integer"}},
                "excluded_record_ids": {"type": "array", "items": {"type": "integer"}},
                "notes": {"type": "string"},
            },
            "required": ["mouse_id", "paradigm", "record_semantics", "aggregation_method"],
        },
    },
    {
        "name": "behaviorapp.create_curated_result_dataset",
        "description": "先选实验类型再选小鼠，创建随小鼠实验数据库规则和最新结果动态更新的统计数据集。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "integer", "minimum": 1},
                "paradigm": {"type": "string"},
                "mouse_ids": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "name": {"type": "string"},
            },
            "required": ["project_id", "paradigm", "mouse_ids"],
        },
    },
    {
        "name": "behaviorapp.create_result_dataset",
        "description": "兼容旧客户端：自由选择逐鼠实验记录并创建固定绘图数据集；新流程应使用动态整理数据集。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_record_ids": {
                    "type": "array", "items": {"type": "integer"}, "minItems": 1
                },
                "experiment_ids": {
                    "type": "array", "items": {"type": "integer"}, "minItems": 1
                },
                "name": {"type": "string"},
            },
            "anyOf": [
                {"required": ["experiment_record_ids"]},
                {"required": ["experiment_ids"]},
            ],
        },
    },
    {
        "name": "behaviorapp.create_plot_project",
        "description": "从结果数据集创建可复现绘图项目，未提供配方时使用范式推荐图。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "integer", "minimum": 1},
                "name": {"type": "string"},
                "recipe": {"type": "object"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "behaviorapp.get_plot_project",
        "description": "读取绘图项目、配方和统计结果。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plot_project_id": {"type": "integer", "minimum": 1}
            },
            "required": ["plot_project_id"],
        },
    },
    {
        "name": "behaviorapp.render_plot_project",
        "description": "无界面渲染绘图项目并导出图片、数据、统计结果和绘图配方。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plot_project_id": {"type": "integer", "minimum": 1},
                "format": {"enum": ["png", "svg", "pdf", "tiff"]},
                "dpi": {"type": "integer", "minimum": 72, "maximum": 1200},
            },
            "required": ["plot_project_id"],
        },
    },
    {
        "name": "behaviorapp.list_mice",
        "description": "列出项目鼠库中的小鼠主数据，供 Agent 选择稳定的小鼠 ID。",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "integer", "minimum": 1}},
            "required": ["project_id"],
        },
    },
    {
        "name": "behaviorapp.list_mouse_experiments",
        "description": "列出一只小鼠按时间归档的全部行为学实验记录，包含重复序号和实验时年龄。",
        "inputSchema": {
            "type": "object",
            "properties": {"mouse_id": {"type": "integer", "minimum": 1}},
            "required": ["mouse_id"],
        },
    },
    {
        "name": "behaviorapp.list_project_experiment_records",
        "description": "列出项目内可独立选择的全部逐鼠实验记录，供统计分析、绘图或视频分配使用。",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "integer", "minimum": 1}},
            "required": ["project_id"],
        },
    },
    {
        "name": "behaviorapp.create_mouse_experiment",
        "description": "在指定小鼠档案下创建可独立编辑的实验记录。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mouse_id": {"type": "integer", "minimum": 1},
                "name": {"type": "string", "minLength": 1},
                "paradigm": {"enum": ["OF", "NOR", "EPM", "3CT", "BARNES"]},
                "performed_at": {"type": "string", "format": "date-time"},
                "repeat_number": {"type": "integer", "minimum": 1},
                "status": {"type": "string"},
                "notes": {"type": "string"},
                "params": {"type": "object"},
                "extra_data": {"type": "object"},
            },
            "required": ["mouse_id", "name", "paradigm", "performed_at"],
        },
    },
    {
        "name": "behaviorapp.update_mouse_experiment",
        "description": "修改逐鼠实验记录的时间、重复序号、状态或备注。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mouse_id": {"type": "integer", "minimum": 1},
                "record_id": {"type": "integer", "minimum": 1},
                "experiment_name": {"type": "string", "minLength": 1},
                "paradigm": {"enum": ["OF", "NOR", "EPM", "3CT", "BARNES"]},
                "performed_at": {"type": "string", "format": "date-time"},
                "repeat_number": {"type": "integer", "minimum": 1},
                "status": {"type": "string"},
                "notes": {"type": "string"},
                "params": {"type": "object"},
                "extra_data": {"type": "object"},
            },
            "required": ["mouse_id", "record_id"],
        },
    },
    {
        "name": "behaviorapp.delete_mouse_experiment",
        "description": "删除逐鼠实验记录及该鼠在该批次中的视频分配和分析结果。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mouse_id": {"type": "integer", "minimum": 1},
                "record_id": {"type": "integer", "minimum": 1},
            },
            "required": ["mouse_id", "record_id"],
        },
    },
    {
        "name": "behaviorapp.set_experiment_mice",
        "description": "设置参加一个实验的小鼠，建立稳定的实验—小鼠关联。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "mouse_ids": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["experiment_id", "mouse_ids"],
        },
    },
    {
        "name": "behaviorapp.list_paradigms",
        "description": "列出软件支持的全部行为学范式及导入、标定、追踪和指标能力。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "behaviorapp.get_workflow",
        "description": "读取任意范式实验的统一导入、标定、分析、复核和结果状态。",
        "inputSchema": {
            "type": "object",
            "properties": {"experiment_id": {"type": "integer", "minimum": 1}},
            "required": ["experiment_id"],
        },
    },
    {
        "name": "behaviorapp.set_calibration",
        "description": "保存任意范式的实验级或逐受试者标定。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "scope": {"type": "string", "minLength": 1},
                "config": {"type": "object"},
                "video_overrides": {"type": "object"},
                "save_as_default": {"type": "boolean"},
            },
            "required": ["experiment_id", "scope", "config"],
        },
    },
    {
        "name": "behaviorapp.analyze",
        "description": "直接追踪已分配视频并分析 OF、NOR、EPM 或 3CT；也可传入外部追踪数据。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "subject_label": {"type": "string", "minLength": 1},
                "mouse_id": {"type": ["integer", "null"]},
                "video_id": {"type": ["string", "null"]},
                "tracking_mode": {
                    "enum": ["assigned_video", "uploaded_csv"],
                    "description": "默认 assigned_video，直接消费实验记录的正式视频分配。",
                },
                "tracking_params": {
                    "type": "object",
                    "description": (
                        "省略时使用范式能力注册表中的推荐值；可覆盖自动追踪参数和"
                        "跳点质控阈值。"
                    ),
                    "properties": {
                        "background_samples": {"type": "integer", "minimum": 10},
                        "difference_threshold": {
                            "type": "integer", "minimum": 1, "maximum": 255,
                        },
                        "min_area_px": {"type": "number", "minimum": 0},
                        "max_area_px": {"type": "number", "exclusiveMinimum": 0},
                        "max_link_distance_px": {
                            "type": "number", "exclusiveMinimum": 0,
                        },
                        "max_gap_frames": {"type": "integer", "minimum": 0},
                        "component_merge_distance_px": {
                            "type": "number", "minimum": 0,
                        },
                        "erosion_iterations": {
                            "type": "integer", "minimum": 0, "maximum": 5,
                        },
                        "background_method": {
                            "enum": ["mean", "median", "bright_percentile"],
                        },
                        "min_jump_distance_cm": {
                            "type": "number", "exclusiveMinimum": 0,
                        },
                        "max_speed_cm_s": {
                            "type": "number", "exclusiveMinimum": 0,
                        },
                    },
                },
                "tracking_data": {
                    "oneOf": [
                        {"type": "array", "items": {"type": "object"}},
                        {"type": "object"},
                    ]
                },
                "params": {"type": "object"},
            },
            "required": ["experiment_id", "subject_label", "mouse_id"],
        },
    },
    {
        "name": "behaviorapp.resolve_review",
        "description": "确认、调整或否决任意范式的统一复核事件。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "event_id": {"type": "string", "minLength": 1},
                "action": {"enum": ["confirm", "adjust", "reject"]},
                "corrected_value": {},
                "note": {"type": "string"},
            },
            "required": ["experiment_id", "event_id", "action"],
        },
    },
    {
        "name": "behaviorapp.get_barnes_workflow",
        "description": "读取一个 Barnes 实验的导入、标定、分析与复核状态。",
        "inputSchema": {
            "type": "object",
            "properties": {"experiment_id": {"type": "integer", "minimum": 1}},
            "required": ["experiment_id"],
        },
    },
    {
        "name": "behaviorapp.preview_barnes_import",
        "description": "扫描视频文件或目录并识别小鼠、日期、阶段和试次，不修改项目。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "inspect_video": {"type": "boolean", "default": True},
            },
            "required": ["paths"],
        },
    },
    {
        "name": "behaviorapp.set_barnes_calibration",
        "description": "为指定实验中的一只小鼠设置目标洞、洞位、装置和判定规则。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "mouse_label": {"type": "string", "minLength": 1},
                "calibration": {"type": "object"},
            },
            "required": ["experiment_id", "mouse_label", "calibration"],
        },
    },
    {
        "name": "behaviorapp.analyze_barnes",
        "description": "使用已保存标定分析 Barnes 关键点轨迹。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "mouse_label": {"type": "string"},
                "mouse_id": {"type": ["integer", "null"]},
                "video_id": {"type": ["string", "null"]},
                "tracking_data": {"type": "array", "items": {"type": "object"}},
                "params": {"type": "object"},
            },
            "required": ["experiment_id", "mouse_label", "tracking_data"],
        },
    },
    {
        "name": "behaviorapp.resolve_barnes_review",
        "description": "确认、调整或否决一个 Barnes 低置信度事件。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "event_id": {"type": "string"},
                "action": {"enum": ["confirm", "adjust", "not_escaped"]},
                "corrected_time_sec": {"type": ["number", "null"], "minimum": 0},
                "note": {"type": "string"},
            },
            "required": ["experiment_id", "event_id", "action"],
        },
    },
]


MCP_TOOLS.extend([
    {
        "name": "behaviorapp.get_barnes_ml_contract",
        "description": "读取 Barnes 辅助标定的输入槽位契约和人工确认规则。",
        "inputSchema": {
            "type": "object",
            "properties": {"experiment_id": {"type": "integer", "minimum": 1}},
            "required": ["experiment_id"],
        },
    },
    {
        "name": "behaviorapp.create_barnes_ml_dataset",
        "description": "用用户显式选择的 ObservationUnit 创建 Barnes 标定数据集。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "name": {"type": "string", "minLength": 1},
                "observation_unit_ids": {
                    "type": "array", "items": {"type": "integer"}, "minItems": 1,
                },
                "dataset_key": {"type": "string"},
                "metadata": {"type": "object"},
            },
            "required": ["experiment_id", "name", "observation_unit_ids"],
        },
    },
    {
        "name": "behaviorapp.suggest_barnes_calibration",
        "description": "生成不会写入正式实验语义的 Barnes 标定建议。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "dataset_id": {"type": "integer", "minimum": 1},
                "algorithm": {"type": "string"},
            },
            "required": ["experiment_id", "dataset_id"],
        },
    },
    {
        "name": "behaviorapp.confirm_barnes_calibration",
        "description": "确认模型建议并将用户提供的目标洞写入正式 Barnes 标定与 Artifact。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "annotation_id": {"type": "integer", "minimum": 1},
                "calibration": {"type": "object"},
                "note": {"type": "string"},
            },
            "required": ["experiment_id", "annotation_id", "calibration"],
        },
    },
    {
        "name": "behaviorapp.train_barnes_calibration",
        "description": "在独立 Barnes ML Worker 中创建标定模型训练任务。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "dataset_id": {"type": "integer", "minimum": 1},
                "model_key": {"type": "string"},
                "version_label": {"type": "string"},
            },
            "required": ["experiment_id", "dataset_id"],
        },
    },
    {
        "name": "behaviorapp.evaluate_barnes_calibration",
        "description": "在独立 Barnes ML Worker 中评估模型版本。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "model_version_id": {"type": "integer", "minimum": 1},
            },
            "required": ["experiment_id", "model_version_id"],
        },
    },
    {
        "name": "behaviorapp.publish_barnes_calibration",
        "description": "发布已通过评估的 Barnes 标定模型版本。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "model_version_id": {"type": "integer", "minimum": 1},
                "approval_note": {"type": "string"},
            },
            "required": ["experiment_id", "model_version_id"],
        },
    },
    {
        "name": "behaviorapp.infer_barnes_calibration",
        "description": "用已发布 Barnes 模型生成待人工确认的标定建议。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "integer", "minimum": 1},
                "model_version_id": {"type": "integer", "minimum": 1},
                "observation_unit_id": {"type": "integer", "minimum": 1},
            },
            "required": ["experiment_id", "model_version_id", "observation_unit_id"],
        },
    },
])


def _service() -> BarnesService:
    return BarnesService(LocalFileStore(get_settings().file_storage_root))


def _workflow_service() -> WorkflowService:
    return WorkflowService(LocalFileStore(get_settings().file_storage_root))


def _text_result(value: Any) -> dict[str, Any]:
    import json
    return {
        "content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}],
        "structuredContent": value,
        "isError": False,
    }


def _error_result(message: str) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": message}],
        "isError": True,
    }


async def _get_experiment(db: AsyncSession, experiment_id: int, user: User) -> Experiment:
    result = await db.execute(
        select(Experiment).join(Project, Project.id == Experiment.project_id).where(
            Experiment.id == experiment_id, Project.org_id == user.org_id
        )
    )
    experiment = result.scalar_one_or_none()
    if experiment is None:
        raise ValueError("实验不存在")
    return experiment


async def _call_tool(
    name: str,
    arguments: dict[str, Any],
    db: AsyncSession,
    user: User,
) -> dict[str, Any]:
    service = _service()
    plotting = PlottingService(
        db, LocalFileStore(get_settings().file_storage_root)
    )
    preprocessing = PreprocessingServices(
        db,
        LocalFileStore(get_settings().file_storage_root),
        get_settings().raw_library_root,
    )
    observations = ObservationService(db)
    curation = ResultCurationService(db)
    if name == "behaviorapp.register_raw_recordings":
        recordings = await preprocessing.raw_media.register_recordings(
            int(arguments["project_id"]),
            [str(path) for path in arguments["paths"]],
        )
        return _text_result([
            {
                "id": item.id,
                "filename": item.filename,
                "relative_path": item.relative_path or item.filename,
                "source_kind": item.source_kind,
                "media_info": item.media_info,
                "checksum": item.checksum,
                "status": item.status,
            }
            for item in recordings
        ])
    if name == "behaviorapp.list_raw_recordings":
        recordings = await preprocessing.raw_media.list_recordings(
            int(arguments["project_id"])
            if arguments.get("project_id") is not None else None
        )
        return _text_result([{
            "id": item.id,
            "display_name": item.display_name or item.filename,
            "filename": item.filename,
            "relative_path": item.relative_path,
            "storage_key": item.storage_key,
            "captured_at": item.captured_at,
            "notes": item.notes,
            "tags": item.tags or [],
            "status": item.status,
        } for item in recordings])
    if name == "behaviorapp.update_raw_recording":
        recording_id = int(arguments["recording_id"])
        item = await preprocessing.raw_media.update_recording(
            recording_id,
            {
                key: value for key, value in arguments.items()
                if key in {"display_name", "notes", "tags"}
            },
        )
        return _text_result({
            "id": item.id,
            "display_name": item.display_name,
            "notes": item.notes,
            "tags": item.tags or [],
            "status": item.status,
        })
    if name == "behaviorapp.get_raw_recording_lineage":
        return _text_result(await preprocessing.catalog.recording_lineage(
            int(arguments["recording_id"])
        ))
    if name == "behaviorapp.delete_raw_recording":
        item = await preprocessing.raw_media.delete_recording(
            int(arguments["recording_id"])
        )
        return _text_result({
            "id": item.id,
            "status": item.status,
            "storage_key": item.storage_key,
        })
    if name == "behaviorapp.create_raw_acquisition":
        request = RawAcquisitionCreate.model_validate(arguments)
        item = await preprocessing.acquisition_drafts.create_acquisition(
            **request.model_dump(),
            created_by=None,
        )
        return _text_result({
            "id": item.id,
            "project_id": item.project_id,
            "name": item.name,
            "paradigm": item.paradigm,
            "status": item.status,
            "assignment_rules": item.assignment_rules or [],
        })
    if name == "behaviorapp.confirm_raw_assignment_drafts":
        acquisition_id = int(arguments["acquisition_id"])
        drafts = await preprocessing.acquisition_drafts.acquisition_drafts(
            acquisition_id
        )
        assignments = await (
            preprocessing.acquisition_drafts.confirm_acquisition_drafts(
                acquisition_id,
                [int(item) for item in arguments.get("output_ids") or []],
                assigned_by=None,
            )
        )
        return _text_result({
            "drafts": drafts,
            "confirmed_assignments": [
                {
                    "id": item.id,
                    "output_id": item.output_id,
                    "experiment_record_id": item.experiment_record_id,
                    "slot_key": item.slot_key,
                }
                for item in assignments
            ],
        })
    if name == "behaviorapp.create_preprocess_recipe":
        recipe = await preprocessing.planning.create_recipe(
            int(arguments["project_id"]),
            str(arguments["name"]),
            [
                PreprocessOperation.model_validate(item)
                for item in arguments["operations"]
            ],
            bool(arguments.get("materialize", False)),
        )
        return _text_result({
            "id": recipe.id,
            "name": recipe.name,
            "operations": recipe.operations,
            "materialize": recipe.materialize,
        })
    if name == "behaviorapp.execute_preprocessing":
        run, outputs = await preprocessing.execution.execute(
            int(arguments["recording_id"]),
            int(arguments["recipe_id"]),
        )
        return _text_result({
            "run": {"id": run.id, "status": run.status},
            "outputs": [
                {
                    "id": item.id,
                    "name": item.name,
                    "file_path": item.file_path,
                    "is_virtual": item.is_virtual,
                    "transformation": item.transformation,
                    "qc_status": item.qc_status,
                }
                for item in outputs
            ],
        })
    if name == "behaviorapp.execute_preprocessing_batch":
        runs = []
        outputs = []
        for recording_id in arguments["recording_ids"]:
            run, items = await preprocessing.execution.execute(
                int(recording_id), int(arguments["recipe_id"])
            )
            runs.append({"id": run.id, "status": run.status})
            outputs.extend({
                "id": item.id,
                "recording_id": item.recording_id,
                "name": item.name,
                "file_path": item.file_path,
                "is_virtual": item.is_virtual,
                "transformation": item.transformation,
                "qc_status": item.qc_status,
            } for item in items)
        return _text_result({"runs": runs, "outputs": outputs})
    if name == "behaviorapp.assign_preprocess_output":
        assignment = await preprocessing.assignments.assign(
            AssetAssignmentCreate.model_validate(arguments)
        )
        return _text_result({
            "id": assignment.id,
            "output_id": assignment.output_id,
            "experiment_id": assignment.experiment_id,
            "mouse_id": assignment.mouse_id,
            "experiment_record_id": assignment.experiment_record_id,
            "observation_unit_id": assignment.observation_unit_id,
            "role": assignment.role,
            "slot_key": assignment.slot_key,
            "session_number": assignment.session_number,
            "trial_number": assignment.trial_number,
            "phase": assignment.phase,
            "trial": assignment.trial,
            "status": assignment.status,
        })
    if name == "behaviorapp.get_experiment_readiness":
        experiment = await _get_experiment(db, int(arguments["experiment_id"]), user)
        return _text_result(await observations.readiness(
            experiment, int(arguments["mouse_id"])
        ))
    if name == "behaviorapp.get_mouse_experiment_database":
        return _text_result(await curation.list_database(int(arguments["mouse_id"])))
    if name == "behaviorapp.save_mouse_result_selection":
        request = ResultCurationUpdate.model_validate({
            key: value for key, value in arguments.items() if key != "mouse_id" and key != "paradigm"
        })
        return _text_result(await curation.save_selection(
            int(arguments["mouse_id"]), str(arguments["paradigm"]), request
        ))
    if name == "behaviorapp.create_curated_result_dataset":
        dataset = await plotting.create_curated_dataset(
            int(arguments["project_id"]),
            str(arguments["paradigm"]),
            [int(item) for item in arguments["mouse_ids"]],
            str(arguments.get("name") or ""),
        )
        return _text_result({
            "id": dataset.id,
            "project_id": dataset.project_id,
            "name": dataset.name,
            "paradigm": dataset.paradigm,
            "row_count": len(dataset.rows or []),
            "provenance": dataset.provenance,
        })
    if name == "behaviorapp.create_result_dataset":
        dataset = await plotting.create_dataset(
            [int(item) for item in arguments.get("experiment_ids", [])],
            str(arguments.get("name") or ""),
            experiment_record_ids=[
                int(item)
                for item in arguments.get("experiment_record_ids", [])
            ],
        )
        return _text_result({
            "id": dataset.id,
            "project_id": dataset.project_id,
            "experiment_id": dataset.experiment_id,
            "name": dataset.name,
            "paradigm": dataset.paradigm,
            "row_count": len(dataset.rows or []),
            "provenance": dataset.provenance,
        })
    if name == "behaviorapp.create_plot_project":
        recipe_data = arguments.get("recipe")
        project = await plotting.create_plot_project(
            int(arguments["dataset_id"]),
            str(arguments.get("name") or ""),
            PlotRecipe.model_validate(recipe_data) if recipe_data else None,
        )
        return _text_result({
            "id": project.id,
            "dataset_id": project.dataset_id,
            "name": project.name,
            "recipe": project.recipe,
            "status": project.status,
        })
    if name == "behaviorapp.get_plot_project":
        project = await plotting.get_plot_project(
            int(arguments["plot_project_id"])
        )
        return _text_result({
            "id": project.id,
            "dataset_id": project.dataset_id,
            "name": project.name,
            "recipe": project.recipe,
            "statistics": project.statistics,
            "status": project.status,
        })
    if name == "behaviorapp.render_plot_project":
        project, artifacts = await plotting.render(
            int(arguments["plot_project_id"]),
            str(arguments.get("format") or "png"),
            int(arguments.get("dpi") or 180),
        )
        return _text_result({
            "project_id": project.id,
            "status": project.status,
            "statistics": project.statistics,
            "artifacts": [
                {
                    "id": artifact.id,
                    "type": artifact.artifact_type,
                    "format": artifact.format,
                    "content_url": f"/api/v1/plotting/artifacts/{artifact.id}/content",
                    "checksum": artifact.checksum,
                }
                for artifact in artifacts
            ],
        })
    if name == "behaviorapp.list_mice":
        result = await db.execute(
            select(Mouse).join(Project, Project.id == Mouse.project_id).where(
                Mouse.project_id == int(arguments["project_id"]), Project.org_id == user.org_id
            ).order_by(Mouse.mouse_id)
        )
        return _text_result([
            {
                "id": mouse.id,
                "project_id": mouse.project_id,
                "mouse_id": mouse.mouse_id,
                "sex": mouse.sex,
                "genotype": mouse.genotype,
                "strain_name": mouse.strain_name,
                "cage_id": mouse.cage_id,
                "status": mouse.status,
            }
            for mouse in result.scalars().all()
        ])
    if name == "behaviorapp.list_mouse_experiments":
        mouse_id = int(arguments["mouse_id"])
        rows = await ExperimentService(db).list_mouse_records(user, mouse_id)
        return _text_result([
            {
                "record_id": record.id,
                "experiment_id": experiment.id,
                "mouse_id": mouse.id,
                "mouse_label": mouse.mouse_id,
                "experiment_name": experiment.name,
                "paradigm": experiment.paradigm,
                "performed_at": (
                    record.performed_at.isoformat()
                    if record.performed_at is not None else None
                ),
                "repeat_number": record.repeat_number,
                "age_days": (
                    (record.performed_at.date() - mouse.birth_date).days
                    if record.performed_at is not None
                    and mouse.birth_date is not None else None
                ),
                "status": record.status,
                "notes": record.notes or "",
            }
            for record, experiment, mouse in rows
        ])
    if name == "behaviorapp.list_project_experiment_records":
        rows = await ExperimentService(db).list_project_records(
            user, int(arguments["project_id"])
        )
        return _text_result([
            {
                "record_id": record.id,
                "experiment_id": experiment.id,
                "mouse_id": mouse.id,
                "mouse_label": mouse.mouse_id,
                "experiment_name": experiment.name,
                "paradigm": experiment.paradigm,
                "performed_at": (
                    record.performed_at.isoformat()
                    if record.performed_at is not None else None
                ),
                "repeat_number": record.repeat_number,
                "status": record.status,
                "has_result": any(
                    result.mouse_id == mouse.id
                    for result in (experiment.analysis_results or [])
                ),
            }
            for record, experiment, mouse in rows
        ])
    if name == "behaviorapp.create_mouse_experiment":
        mouse_id = int(arguments["mouse_id"])
        mouse_result = await db.execute(
            select(Mouse).join(Project, Project.id == Mouse.project_id).where(
                Mouse.id == mouse_id, Project.org_id == user.org_id
            )
        )
        mouse = mouse_result.scalar_one_or_none()
        if mouse is None:
            raise ValueError("小鼠不存在")
        payload = {
            key: value for key, value in arguments.items()
            if key != "mouse_id"
        }
        request = MouseExperimentRecordCreate.model_validate(payload)
        record = await ExperimentService(db).create_mouse_record(
            mouse, user=user, **request.model_dump()
        )
        return _text_result({
            "record_id": record.id,
            "experiment_id": record.experiment_id,
            "mouse_id": record.mouse_id,
            "performed_at": (
                record.performed_at.isoformat()
                if record.performed_at is not None else None
            ),
            "repeat_number": record.repeat_number,
            "status": record.status,
        })
    if name == "behaviorapp.update_mouse_experiment":
        mouse_id = int(arguments["mouse_id"])
        record_id = int(arguments["record_id"])
        request = MouseExperimentRecordUpdate.model_validate({
            key: value for key, value in arguments.items()
            if key not in {"mouse_id", "record_id"}
        })
        record = await ExperimentService(db).update_mouse_record(
            user, mouse_id,
            record_id,
            **request.model_dump(exclude_unset=True),
        )
        if record is None:
            raise ValueError("实验记录不存在")
        return _text_result({
            "record_id": record.id,
            "experiment_id": record.experiment_id,
            "mouse_id": record.mouse_id,
            "performed_at": (
                record.performed_at.isoformat()
                if record.performed_at is not None else None
            ),
            "repeat_number": record.repeat_number,
            "status": record.status,
            "notes": record.notes or "",
        })
    if name == "behaviorapp.delete_mouse_experiment":
        deleted = await ExperimentService(db).delete_mouse_record(
            user, int(arguments["mouse_id"]), int(arguments["record_id"])
        )
        if not deleted:
            raise ValueError("实验记录不存在")
        return _text_result({"deleted": True})
    if name == "behaviorapp.set_experiment_mice":
        experiment = await _get_experiment(db, int(arguments["experiment_id"]), user)
        mice = await ExperimentService(db).set_mice(
            experiment, [int(item) for item in arguments.get("mouse_ids", [])]
        )
        return _text_result({
            "experiment_id": experiment.id,
            "mice": [{"id": mouse.id, "mouse_id": mouse.mouse_id} for mouse in mice],
        })
    if name == "behaviorapp.list_paradigms":
        return _text_result(list_paradigm_definitions())
    if name in {
        "behaviorapp.get_workflow",
        "behaviorapp.set_calibration",
        "behaviorapp.analyze",
        "behaviorapp.resolve_review",
    }:
        experiment = await _get_experiment(db, int(arguments["experiment_id"]), user)
        workflow = _workflow_service()
        coordinator = AnalysisRunCoordinator(db, workflow)
        if name == "behaviorapp.get_workflow":
            manifest = workflow.enable_nonblocking_results(
                experiment.id, experiment.project_id, experiment.paradigm
            )
            for analysis in manifest.get("analyses", []):
                await coordinator.persist_available_analysis(
                    experiment, analysis
                )
            experiment.status = manifest["state"]
            return _text_result(manifest)
        if name == "behaviorapp.set_calibration":
            manifest = workflow.set_calibration(
                experiment.id,
                experiment.project_id,
                experiment.paradigm,
                str(arguments["scope"]),
                arguments["config"],
                arguments.get("video_overrides") or {},
            )
            if arguments.get("save_as_default"):
                workflow.save_calibration_template(
                    experiment.project_id,
                    experiment.paradigm,
                    arguments["config"],
                )
            return _text_result(manifest)
        if name == "behaviorapp.resolve_review":
            resolved = workflow.resolve_review(
                experiment.id,
                experiment.project_id,
                experiment.paradigm,
                str(arguments["event_id"]),
                str(arguments["action"]),
                arguments.get("corrected_value"),
                str(arguments.get("note") or ""),
            )
            manifest = workflow.load_manifest(
                experiment.id, experiment.project_id, experiment.paradigm
            )
            event = resolved["event"]
            analysis = next(
                (
                    item for item in manifest.get("analyses", [])
                    if item.get("id") == event.get("analysis_id")
                ),
                None,
            )
            if analysis is not None:
                await coordinator.persist_available_analysis(
                    experiment, analysis
                )
            experiment.status = resolved["state"]
            return _text_result(resolved)
        observation_unit_ids: list[int] = []
        mouse_id = arguments.get("mouse_id")
        tracking_data = arguments.get("tracking_data")
        tracking_csv_path = None
        tracking_csv_paths = None
        analysis_params = dict(arguments.get("params") or {})
        effective_tracking_params = dict(arguments.get("tracking_params") or {})
        if mouse_id is not None:
            mouse = await db.get(Mouse, int(mouse_id))
            if mouse is None:
                raise ValueError("小鼠不存在")
            automatic = (
                arguments.get("tracking_mode") == "assigned_video"
                or (
                    arguments.get("tracking_mode") is None
                    and tracking_data is None
                )
            )
            if not automatic:
                await observations.ensure_tracking_inputs(
                    experiment,
                    mouse,
                    tracking_data=tracking_data,
                )
            ready = await observations.readiness(experiment, mouse.id)
            if not ready["ready"]:
                missing = "、".join(
                    item["label"] for item in ready["missing_slots"]
                )
                raise ValueError(f"实验输入尚未就绪：{missing}")
            observation_unit_ids = observations.analysis_unit_ids(
                ready, video_id=arguments.get("video_id")
            )
            if automatic:
                (
                    tracking_csv_path,
                    tracking_csv_paths,
                    derived_params,
                    effective_tracking_params,
                ) = await coordinator.automatic_tracking_sources(
                    experiment,
                    ready,
                    arguments.get("tracking_params") or {},
                )
                analysis_params = {**derived_params, **analysis_params}
        analysis = await coordinator.run_workflow_analysis(
            experiment,
            subject_label=str(arguments["subject_label"]),
            mouse_id=int(mouse_id) if mouse_id is not None else None,
            tracking_data=tracking_data,
            tracking_csv_path=tracking_csv_path,
            tracking_csv_paths=tracking_csv_paths,
            video_id=arguments.get("video_id"),
            params=analysis_params,
            observation_unit_ids=observation_unit_ids,
            tracking_parameters=effective_tracking_params,
        )
        manifest = coordinator.load_manifest(experiment)
        if not analysis.get("errors"):
            await coordinator.persist_available_analysis(
                experiment, analysis
            )
        experiment.status = manifest["state"]
        return _text_result(analysis)
    if name == "behaviorapp.get_barnes_workflow":
        return _text_result(service.enable_nonblocking_results(
            int(arguments["experiment_id"])
        ))
    if name == "behaviorapp.preview_barnes_import":
        request = BarnesImportPreviewRequest.model_validate(arguments)
        return _text_result(service.preview_import(request.paths, request.inspect_video))
    if name == "behaviorapp.set_barnes_calibration":
        request = BarnesCalibrationRequest.model_validate(arguments["calibration"])
        result = service.set_calibration(
            int(arguments["experiment_id"]),
            str(arguments["mouse_label"]),
            request,
        )
        return _text_result(result)
    if name == "behaviorapp.analyze_barnes":
        tracking = pd.DataFrame(arguments["tracking_data"])
        experiment = await _get_experiment(db, int(arguments["experiment_id"]), user)
        observation_unit_ids: list[int] = []
        mouse_id = arguments.get("mouse_id")
        if mouse_id is not None:
            mouse = await db.get(Mouse, int(mouse_id))
            if mouse is None:
                raise ValueError("小鼠不存在")
            await observations.ensure_tracking_inputs(
                experiment, mouse, tracking_data=arguments["tracking_data"]
            )
            ready = await observations.readiness(experiment, mouse.id)
            if not ready["ready"]:
                missing = "、".join(
                    item["label"] for item in ready["missing_slots"]
                )
                raise ValueError(f"实验输入尚未就绪：{missing}")
            observation_unit_ids = observations.analysis_unit_ids(
                ready, video_id=arguments.get("video_id")
            )
        result = service.analyze(
            int(arguments["experiment_id"]),
            str(arguments["mouse_label"]),
            tracking,
            arguments.get("video_id"),
            arguments.get("params") or {},
            mouse_id=int(mouse_id) if mouse_id is not None else None,
            observation_unit_ids=observation_unit_ids,
        )
        if not result.get("errors"):
            await AnalysisRunCoordinator(db).persist_available_analysis(
                experiment,
                result,
                require_record=True,
            )
            experiment.status = "completed"
        return _text_result(result)
    if name == "behaviorapp.resolve_barnes_review":
        request = BarnesReviewResolveRequest.model_validate({
            "action": arguments["action"],
            "corrected_time_sec": arguments.get("corrected_time_sec"),
            "note": arguments.get("note", ""),
        })
        result = service.resolve_review(
            int(arguments["experiment_id"]),
            str(arguments["event_id"]),
            request,
        )
        return _text_result(result)
    ml = BarnesMlService(db)
    if name == "behaviorapp.get_barnes_ml_contract":
        await ml._experiment(int(arguments["experiment_id"]))
        return _text_result(ml.contract())
    if name == "behaviorapp.create_barnes_ml_dataset":
        request = BarnesMlDatasetCreateRequest.model_validate(arguments)
        dataset = await ml.create_dataset(
            int(arguments["experiment_id"]),
            name=request.name,
            observation_unit_ids=request.observation_unit_ids,
            dataset_key=request.dataset_key,
            annotation_kind=request.annotation_kind,
            metadata=request.metadata,
            created_by=None,
        )
        await db.commit()
        return _text_result(dataset_payload(dataset))
    if name == "behaviorapp.suggest_barnes_calibration":
        request = BarnesMlSuggestionRequest.model_validate(arguments)
        dataset = await ml.suggest_annotations(
            int(arguments["experiment_id"]),
            int(arguments["dataset_id"]),
            algorithm=request.algorithm,
        )
        await db.commit()
        return _text_result(dataset_payload(dataset))
    if name == "behaviorapp.confirm_barnes_calibration":
        request = BarnesMlAnnotationConfirmRequest.model_validate(arguments)
        annotation = await ml.confirm_annotation(
            int(arguments["experiment_id"]),
            int(arguments["annotation_id"]),
            calibration_payload=request.calibration.model_dump(),
            note=request.note,
            confirmed_by=None,
        )
        return _text_result(annotation_payload(annotation))
    if name == "behaviorapp.train_barnes_calibration":
        request = BarnesMlTrainRequest.model_validate(arguments)
        model, job = await ml.create_training_job(
            int(arguments["experiment_id"]),
            dataset_id=request.dataset_id,
            model_key=request.model_key,
            version_label=request.version_label,
            model_type=request.model_type,
            created_by=None,
        )
        await db.commit()
        dispatch_barnes_ml_job(job.id)
        return _text_result({"model": model_payload(model), "job": _job_payload(job)})
    if name == "behaviorapp.evaluate_barnes_calibration":
        request = BarnesMlEvaluateRequest.model_validate(arguments)
        model, job = await ml.create_evaluation_job(
            int(arguments["experiment_id"]),
            model_version_id=request.model_version_id,
            created_by=None,
        )
        await db.commit()
        dispatch_barnes_ml_job(job.id)
        return _text_result({"model": model_payload(model), "job": _job_payload(job)})
    if name == "behaviorapp.publish_barnes_calibration":
        request = BarnesMlPublishRequest.model_validate(arguments)
        model = await ml.publish_model(
            int(arguments["experiment_id"]),
            model_version_id=request.model_version_id,
            published_by=None,
            approval_note=request.approval_note,
        )
        await db.commit()
        return _text_result(model_payload(model))
    if name == "behaviorapp.infer_barnes_calibration":
        request = BarnesMlInferenceRequest.model_validate(arguments)
        run, job = await ml.create_inference_job(
            int(arguments["experiment_id"]),
            model_version_id=request.model_version_id,
            observation_unit_id=request.observation_unit_id,
            created_by=None,
        )
        await db.commit()
        dispatch_barnes_ml_job(job.id)
        return _text_result({"inference": inference_payload(run), "job": _job_payload(job)})
    return _error_result(f"未知工具: {name}")


@router.get("/capabilities", summary="列出 Agent 能力")
async def capabilities(user: User = Depends(get_current_user)):
    return {
        "mode": "standalone" if get_settings().standalone_mode else "server",
        "interfaces": ["REST", "Python SDK", "MCP"],
        "paradigms": ["OF", "NOR", "EPM", "3CT", "BARNES"],
        "mcp_endpoint": "/api/v1/agent/mcp",
        "tools": [tool["name"] for tool in MCP_TOOLS],
    }


@router.post("/mcp", summary="MCP JSON-RPC")
async def mcp(
    request: MCPRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        if request.method == "initialize":
            result = {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "behaviorapp-local", "version": "2.2.0"},
            }
        elif request.method == "tools/list":
            result = {"tools": MCP_TOOLS}
        elif request.method == "tools/call":
                result = await _call_tool(
                    str(request.params.get("name", "")),
                    request.params.get("arguments") or {},
                    db,
                    user,
                )
        else:
            return {
                "jsonrpc": "2.0",
                "id": request.id,
                "error": {"code": -32601, "message": f"Method not found: {request.method}"},
            }
        return {"jsonrpc": "2.0", "id": request.id, "result": result}
    except (KeyError, ValueError) as error:
        return {
            "jsonrpc": "2.0",
            "id": request.id,
            "error": {"code": -32602, "message": str(error)},
        }
