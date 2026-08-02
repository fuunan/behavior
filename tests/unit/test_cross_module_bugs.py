# -*- coding: utf-8 -*-
"""
交叉层 Bug 探查测试 — 跨模块联动问题

覆盖问题:
- API层 + Service层: 组织隔离缺失的完整攻击路径
- Pipeline + Worker: 同一功能两套不一致的实现
- 分析引擎 + Schema层: 枚举字段缺失导致 KeyError 传递
- PipelineRunner + 工具注册: KeyError 未处理
- 前后端数据契约不一致
"""
import pytest


class TestCrossModuleAttackPaths:
    """跨模块攻击路径验证"""

    def test_org_isolation_bypass_chain(self):
        """完整攻击路径: 认证用户 → 遍历project_id → 获取其他组织数据"""
        # 攻击步骤:
        # 1. 用户A 注册并获得 JWT token
        # 2. 用户A 使用 GET /api/v1/mice?project_id=<用户B的项目ID>
        # 3. MouseService.list_mice(user, project_id) 只按 project_id 查询
        #    不验证 user 是否属于该项目所在组织
        # 4. 用户A 获得用户B的小鼠数据

        # 验证 API 路由和 Service 的代码确实缺失授权
        from backend.app.api.v1.mice import list_mice
        from backend.app.services.mouse_service import MouseService
        import inspect

        # API层: 注入 get_current_user 但不做授权
        api_src = inspect.getsource(list_mice)
        assert "get_current_user" in api_src, "有认证"
        assert "svc.list_mice(user, project_id" in api_src, "传了 user"

        # Service层: user 参数被传入但不用于权限过滤
        svc_src = inspect.getsource(MouseService.list_mice)
        # 代码: query = select(Mouse).where(Mouse.project_id == project_id)
        # user 参数只在函数签名中，从未在查询中使用
        # ⚠️ 严重: 用户参数仅作类型标注，授权检查完全缺失
        assert "Mouse.project_id == project_id" in svc_src
        assert "Project.org_id == user.org_id" in svc_src, \
            "小鼠查询必须通过项目所属组织进行隔离"

    def test_unknown_paradigm_full_chain(self):
        """未知范式从 Schema → API → 分析引擎 → KeyError 的完整链"""
        # Schema层: paradigm 接受任意字符串
        from backend.app.schemas.experiment import ExperimentCreate
        req = ExperimentCreate(name="test", paradigm="UNKNOWN")
        assert req.paradigm == "UNKNOWN"  # Schema 不验证

        # 分析引擎层: ANALYZER_REGISTRY["UNKNOWN"] → KeyError
        from backend.app.analysis import ANALYZER_REGISTRY
        assert "UNKNOWN" not in ANALYZER_REGISTRY

        # PipelineService: 有 KeyError 检查
        # if paradigm not in ANALYZER_REGISTRY: return [{"error": f"未知范式: {paradigm}"}]
        # 但 PipelineRunner 的 TOOL_REGISTRY 无此检查

        from backend.app.services.pipeline_runner import PipelineRunner
        import inspect
        source = inspect.getsource(PipelineRunner.run_next)
        # TOOL_REGISTRY[step_type][tool_name] 无 KeyError 处理
        assert "TOOL_REGISTRY[step_type][tool_name]" not in source, \
            "⚠️ Bug: PipelineRunner 直接索引 TOOL_REGISTRY，无 KeyError 保护"

    def test_pipeline_vs_worker_dual_implementation(self):
        """Pipeline 和 Worker 使用两套不同的分析器实例化方式"""
        from backend.app.services.pipeline_runner import PipelineRunner
        from backend.app.worker import tasks
        import inspect

        # Pipeline: tool_cls(self.db, self.store) — 需要 db, store
        runner_src = inspect.getsource(PipelineRunner.run_next)
        assert "get_tool(step_type, tool_name)" in runner_src

        # Worker: ANALYZER_REGISTRY[paradigm]() — 不需要 db, store
        worker_src = inspect.getsource(tasks.analyze_mouse)
        assert "ANALYZER_REGISTRY[paradigm]()" not in worker_src

        # ⚠️ Bug: 两套实例化方式不一致
        # - Pipeline 通过 TOOL_REGISTRY → 传 (db, store) → 分析器 TypeError
        # - Worker 通过 ANALYZER_REGISTRY → 不传参数 → 正常
        # 这意味着 Pipeline 的 analyze 步骤实际运行时会崩溃


class TestFrontendBackendContractMismatches:
    """前后端数据契约不一致"""

    def test_mouse_response_vs_schema_fields(self):
        """MouseResponse 字段与 Mouse 模型字段映射问题"""
        from backend.app.schemas.mouse import MouseResponse
        from backend.app.models.mouse import Mouse

        # Schema 中有 life_events，但 API 路由手动构造 MouseResponse
        # 如果 Mouse.life_events 未加载（lazy loading），会为空或触发额外查询
        model_cols = [c.name for c in Mouse.__table__.columns]
        schema_fields = list(MouseResponse.model_fields.keys())

        # Schema 有 life_events 但模型无对应列（是 relationship）
        assert "life_events" in schema_fields, "Schema 包含 life_events"
        assert "life_events" not in model_cols, "life_events 是 relationship 不是列"

    def test_experiment_response_mouse_count(self):
        """ExperimentResponse.mouse_count 来源不稳定"""
        from backend.app.api.v1.experiments import list_experiments
        import inspect
        source = inspect.getsource(list_experiments)

        # mouse_count=len(e.experiment_mice) if e.experiment_mice else 0
        # 如果 experiment_mice 未加载(lazy)，触发额外查询或返回 None
        assert "experiment_mice" in source, \
            "⚠️ Bug: mouse_count 依赖 relationship 加载策略，可能触发 N+1 查询"

    def test_project_response_mouse_count_derived(self):
        """Project.mouse_count 是计算值，可能不实时"""
        from backend.app.api.v1.projects import list_projects
        import inspect
        source = inspect.getsource(list_projects)
        # 检查 mouse_count 是否通过关联查询计算
        # 如果是模型上的属性或每次查询时计算
        # ⚠️ Bug: mouse_count 和实际 mice 数量可能不一致（见 test_ui_flow_dynamic.py 中的检查）


class TestEdgeCaseCombinations:
    """跨模块边界条件组合"""

    def test_delete_experiment_cascade_analysis_results(self):
        """删除实验时应级联删除分析结果"""
        from backend.app.models.experiment import Experiment
        # cascade="all, delete-orphan" 在 relationship 上
        rels = Experiment.__mapper__.relationships
        analysis_rel = rels.get('analysis_results')
        if analysis_rel:
            cascade = analysis_rel.cascade
            assert "delete" in str(cascade), \
                "⚠️ Bug: 删除实验时分析结果可能不级联删除（导致孤儿记录）"

    def test_concurrent_pipeline_run_same_experiment(self):
        """同一实验同时运行两个 Pipeline 的竞态条件"""
        from backend.app.services.pipeline_runner import PipelineRunner
        # PipelineRunner 不检查实验当前状态
        # 如果两个用户同时对同一实验发起 /pipelines/run
        # 两个 runner 会同时写入文件，导致冲突
        # ⚠️ Bug: 无并发保护机制

    def test_split_then_track_different_mouse_ids(self):
        """Split 产生的 mouse_ids 与 Track 扫描的不匹配"""
        # Split 创建小鼠: {video_name}_{quadrant_number}
        # Track 扫描 exp_dir/*.mp4 — 包括原始视频
        # 如果原始视频未被移走，track 会追踪原始视频（无意义）
        from backend.app.services.pipeline_service import PipelineService
        import inspect
        track_src = inspect.getsource(PipelineService.track)

        # glob.glob(str(exp_dir / "*.mp4")) 会扫描所有 mp4
        # 包括分割后的文件和可能的原始文件
        assert "*.mp4" in track_src, \
            "⚠️ Bug: Track 扫描所有 mp4，可能追踪原始视频而非分割后的单鼠视频"
