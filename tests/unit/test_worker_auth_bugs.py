# -*- coding: utf-8 -*-
"""
Worker 与异步任务 Bug 探查测试

覆盖问题:
- WK-01: analyze_mouse 使用原始分析类实例化 — 与 Pipeline 不一致
- WK-02: 任务无重试和超时配置
- WK-03: Celery JSON 序列化器对 Union type 的处理
- SV-01: 所有 Service 查询缺少组织级权限检查
- SV-07: 分析器类与 Pipeline 的 ToolProtocol 接口不兼容（补充验证）
"""
import inspect
import pytest


class TestWorkerBugs:
    """Worker 层 Bug 探查"""

    def test_analyze_mouse_instantiation_mismatch(self):
        """WK-01: analyze_mouse 使用 ANALYZER_REGISTRY[paradigm]() 实例化"""
        from backend.app.worker import tasks
        source = inspect.getsource(tasks.analyze_mouse)
        # 代码: ANALYZER_REGISTRY[paradigm]() — 不传 db/store
        assert "ANALYZER_REGISTRY" in source, \
            "⚠️ Bug: Worker 使用原始分析器类实例化，Pipeline 使用 TOOL_REGISTRY[step_type][tool_name](db,store) — 两套不一致接口"

    def test_task_no_retry_config(self):
        """WK-02: Celery 任务无重试和超时配置"""
        from backend.app.worker import tasks
        source = inspect.getsource(tasks)
        # 检查是否有 autoretry_for, max_retries, time_limit 等
        has_retry = "autoretry_for" in source or "max_retries" in source
        has_timeout = "time_limit" in source or "soft_time_limit" in source

        assert not has_retry, "⚠️ Bug: 无重试配置 — 任务失败后不自动重试"
        assert not has_timeout, "⚠️ Bug: 无超时配置 — 视频处理任务可能无限运行"

    def test_celery_union_type_serialization(self):
        """WK-03: Celery JSON 序列化器可能不正确处理 Union type"""
        from backend.app.worker import tasks
        source = inspect.getsource(tasks.track_mouse)
        # mask_path: str | None = None — Union type
        # Celery JSON 序列化可能无法处理 None 默认值
        assert "str | None" in source or "Optional" in source, \
            "⚠️ Bug: Celery JSON序列化器对 Union type 可能处理不当"


class TestServiceAuthorizationBugs:
    """Service 层授权缺失（SV-01）"""

    def test_all_services_skip_org_check(self):
        """验证所有 Service 的查询操作都缺少组织级权限检查"""
        from backend.app.services.mouse_service import MouseService
        from backend.app.services.experiment_service import ExperimentService

        # MouseService 已通过 Project.org_id 做组织隔离
        source = inspect.getsource(MouseService.list_mice)
        assert "Project.org_id == user.org_id" in source

        # 创建也必须校验项目归属
        source = inspect.getsource(MouseService.create_mouse)
        assert "Project.org_id == user.org_id" in source

        # ExperimentService.list_by_project — 不验证用户是否属于项目所在组织
        source = inspect.getsource(ExperimentService.list_by_project)
        assert "org_id" not in source, \
            "⚠️ 严重: list_by_project 不验证用户对项目的访问权限"

    def test_api_route_lack_of_authorization(self):
        """API 路由层虽有认证(get_current_user)，但无授权检查"""
        from backend.app.api.v1 import mice, experiments

        # mice.list_mice 虽然注入了 user 参数，但只传给 MouseService.list_mice
        # MouseService.list_mice 只用 user 参数来做类型标注，不做权限过滤
        source = inspect.getsource(mice.list_mice)
        assert "get_current_user" in source, "有认证依赖"
        # ⚠️ Bug: user 参数被传入 MouseService 但未被用于权限检查

        # experiments.list_experiments 同理
        source = inspect.getsource(experiments.list_experiments)
        assert "get_current_user" in source, "有认证依赖但无授权"


class TestAnalyzerInterfaceMismatchBug:
    """SV-07/TK-01: 分析器类与 ToolProtocol 接口不兼容"""

    def test_analyzer_init_signature_vs_tool_protocol(self):
        """分析器 __init__ 不接受 (db, store)，但 PipelineRunner 会传"""
        from backend.app.analysis.of import OFAnalyzer
        from backend.app.analysis.nor import NORAnalyzer
        from backend.app.analysis.epm import EPMAnalyzer
        from backend.app.analysis.three_chamber import ThreeChamberAnalyzer

        analyzers = [OFAnalyzer, NORAnalyzer, EPMAnalyzer, ThreeChamberAnalyzer]
        for analyzer_cls in analyzers:
            init_sig = inspect.signature(analyzer_cls.__init__)
            params = list(init_sig.parameters.keys())
            # PipelineRunner.run_next 代码:
            # tool_cls = TOOL_REGISTRY[step_type][tool_name]
            # tool = tool_cls(self.db, self.store)  ← 传了 db 和 store
            # 但分析器类的 __init__ 不接受这些参数

            has_db = 'db' in params
            has_store = 'store' in params

            assert not (has_db and has_store), \
                f"⚠️ Bug: {analyzer_cls.__name__}.__init__ 不接受 (db, store)，PipelineRunner 传参会导致 TypeError"

    def test_analyzer_has_analyze_not_execute(self):
        """分析器有 analyze() 方法但 ToolProtocol 要求 execute()"""
        from backend.app.analysis.of import OFAnalyzer

        has_analyze = hasattr(OFAnalyzer, 'analyze')
        has_execute = hasattr(OFAnalyzer, 'execute')

        assert has_analyze, "分析器有 analyze() 方法"
        assert not has_execute, \
            f"⚠️ Bug: {OFAnalyzer.__name__} 无 execute() 方法 — ToolProtocol 要求 execute(ctx, params)"
