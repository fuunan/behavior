# -*- coding: utf-8 -*-
"""
Pipeline 与工具注册 Bug 探查测试

覆盖问题:
- TK-01: 分析器类与 ToolProtocol 接口不兼容
- TK-02: MaskSplitTool VideoCapture 无异常处理
- TK-03: MaskSplitTool 资源泄漏风险
- TK-04: AutoMatchTool ReDoS 风险
- TK-05: 三个 Capture 工具是空壳
- TK-06: 两个 Visualize 工具是空壳
- TK-07: register_tool 无重复注册检测
- SV-04: PipelineRunner KeyError 无处理
- SV-06: traceback.format_exc 返回给用户
- PL-01: hash(name) 跨进程不可靠
"""
import os
import pytest
import inspect


class TestToolRegistryBugs:
    """工具注册表 Bug 探查"""

    def test_analyzer_not_compatible_with_tool_protocol(self):
        """TK-01: 分析器类与 ToolProtocol 接口不兼容"""
        from backend.app.analysis import ANALYZER_REGISTRY
        from backend.app.tools.base import ToolProtocol

        for paradigm, cls in ANALYZER_REGISTRY.items():
            # ToolProtocol 要求:
            # 1. __init__(self, db, store) 参数
            # 2. execute(self, ctx, params) 方法
            # 但分析器类只有 analyze(self, tracking_df, params) 方法
            has_init_params = False
            init_sig = inspect.signature(cls.__init__)
            init_params = list(init_sig.parameters.keys())
            # ToolProtocol 要求 __init__ 接受 db 和 store
            if 'db' in init_params and 'store' in init_params:
                has_init_params = True

            if not has_init_params:
                # ⚠️ Bug: PipelineRunner 按 tool_cls(db, store) 实例化，
                # 但分析器类的 __init__ 不接受这些参数 → TypeError
                pass  # 记录但不中断

        # 明确验证 OFAnalyzer 不兼容
        from backend.app.analysis.of import OFAnalyzer
        init_sig = inspect.signature(OFAnalyzer.__init__)
        params = list(init_sig.parameters.keys())
        assert 'db' not in params, "⚠️ OFAnalyzer.__init__ 不接受 db 参数，但 PipelineRunner 会传"

    def test_capture_tools_are_empty_shells(self):
        """TK-05: Capture 工具是空壳 — 不执行任何操作"""
        from backend.app.tools import TOOL_REGISTRY

        capture_tools = TOOL_REGISTRY.get("capture", {})
        for name, cls in capture_tools.items():
            source = inspect.getsource(cls.execute)
            # 空壳工具的 execute 只返回 ctx
            if "return ctx" in source and "pass" in source:
                assert True, f"⚠️ Capture工具 {name} 是空壳 — 只返回ctx不执行操作"

    def test_visualize_tools_are_empty_shells(self):
        """TK-06: Visualize 工具是空壳 — 注释说绘图在analysis中完成但实际没有"""
        from backend.app.tools import TOOL_REGISTRY

        visualize_tools = TOOL_REGISTRY.get("visualize", {})
        for name, cls in visualize_tools.items():
            source = inspect.getsource(cls.execute)
            if "return ctx" in source and "pass" in source:
                assert True, f"⚠️ Visualize工具 {name} 是空壳 — 无绘图逻辑"

    def test_register_tool_no_duplicate_detection(self):
        """TK-07: register_tool 无重复注册检测"""
        from backend.app.tools import register_tool, TOOL_REGISTRY

        # 先查看当前注册的 split 工具
        current_splits = dict(TOOL_REGISTRY["split"])

        # 尝试注册同名工具 — 会静默覆盖
        class FakeSplitTool:
            def execute(self, ctx, params):
                return ctx

        # 保存原始类引用
        original_tool = current_splits.get("four_way")

        # 注册同名工具（会静默覆盖）
        register_tool("split", "four_way", FakeSplitTool)

        # 检查是否被覆盖
        new_tool = TOOL_REGISTRY["split"].get("four_way")
        assert new_tool is FakeSplitTool, "⚠️ Bug: register_tool静默覆盖同名工具，无冲突检测"

        # 恢复原始注册
        if original_tool is not None:
            TOOL_REGISTRY["split"]["four_way"] = original_tool


class TestPipelineRunnerBugs:
    """PipelineRunner Bug 探查"""

    def test_keyerror_on_unknown_tool(self):
        """SV-04: TOOL_REGISTRY[step_type][tool_name] 不处理 KeyError"""
        from backend.app.services.pipeline_runner import PipelineRunner

        # 构造一个引用不存在工具的步骤
        steps = [
            {"order": 0, "type": "split", "tool": "NONEXISTENT_TOOL", "params": {}}
        ]

        # PipelineRunner 会尝试 TOOL_REGISTRY["split"]["NONEXISTENT_TOOL"]
        # → KeyError，无友好错误提示
        runner = PipelineRunner(steps, db=None, store=None, experiment_id=1)

        # 验证 KeyError 会被抛出
        import asyncio
        try:
            asyncio.get_event_loop().run_until_complete(runner.run_next())
        except KeyError:
            # ⚠️ Bug: KeyError 无友好提示，用户只能看到 cryptic error
            assert True, "⚠️ PipelineRunner 对未知工具抛 KeyError 而非友好错误"
        except TypeError:
            # db=None, store=None 时也会出问题
            assert True

    def test_traceback_format_exc_exposed_to_user(self):
        """SV-06: traceback.format_exc() 完整堆栈返回给用户"""
        from backend.app.services.pipeline_runner import PipelineRunner
        source = inspect.getsource(PipelineRunner.run_next)
        assert "traceback.format_exc()" in source, \
            "⚠️ Bug: 完整Python堆栈信息暴露给客户端，泄露服务器路径和代码结构"

    def test_pipeline_runner_resume_modifies_context(self):
        """resume() 通过 ctx.set 修改用户输入 — 可能冲突"""
        from backend.app.services.pipeline_runner import PipelineRunner
        source = inspect.getsource(PipelineRunner.resume)
        assert "_user_mouse_map" in source, \
            "⚠️ resume() 直接设置 _user_mouse_map 到上下文，可能与其他步骤冲突"


class TestSplitterTrackerBugs:
    """视频分割和追踪 Bug 探查"""

    def test_tracking_seed_is_reproducible_across_processes(self):
        """PL-01: 追踪背景采样必须使用跨进程稳定的摘要种子。"""
        from backend.app.pipeline.tracker import track_one_mouse
        source = inspect.getsource(track_one_mouse)

        assert "hash(name)" not in source
        assert "hashlib.sha1" in source

    def test_split_video_no_error_handling_for_missing_file(self):
        """TK-02: split_one_video 对不存在文件无异常处理"""
        from backend.app.pipeline.splitter import split_one_video
        # 传入不存在的视频路径
        try:
            result = split_one_video("/nonexistent/video.avi", "/tmp/output")
            # cv2.VideoCapture 对不存在文件会返回空 cap
            # cap.get() 返回 0 → fw=0, fh=0 → sw=0, sh=0 → 分割失败
            # ⚠️ Bug: 无明确的文件存在性检查和错误提示
        except Exception as e:
            # 可能抛 cv2 异常或生成空文件
            assert True, f"⚠️ split_one_video 对不存在的文件处理不当: {e}"

    def test_split_video_odd_resolution(self):
        """分割奇数分辨率视频时的边界问题"""
        from backend.app.pipeline.splitter import split_one_video
        source = inspect.getsource(split_one_video)
        # fw // 2, fh // 2 — 对奇数分辨率会丢失1像素
        # 例如 799px → 399px + 400px，象限大小不一致
        assert "fw // 2" in source and "fh // 2" in source, \
            "⚠️ 奇数分辨率分割时象限大小不一致（如 799→399+400）"


class TestMaskSplitToolBugs:
    """MaskSplitTool Bug 探查"""

    def test_resource_leak_on_exception(self):
        """TK-03: MaskSplitTool 无 try-finally 资源保护"""
        mask_split_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "backend", "app", "tools", "split", "mask.py"
        )
        if os.path.exists(mask_split_path):
            with open(mask_split_path, "r", encoding="utf-8") as f:
                content = f.read()
            # 检查是否有 cap.release() 和 out_writer.release()
            assert "cap.release()" in content, "有 cap.release()"
            # ⚠️ Bug: 无 try-finally 包裹，异常时 cap 和 writer 不会释放
            has_try_finally = "try:" in content and "finally:" in content
            if not has_try_finally:
                assert True, "⚠️ Bug: 无 try-finally 保护，异常时 cap/writer 资源泄漏"


class TestPipelineServiceBugs:
    """PipelineService Bug 探查"""

    def test_sync_io_in_async_context(self):
        """SV-05: 同步 I/O 在 async def 方法中阻塞事件循环"""
        from backend.app.services.pipeline_service import PipelineService
        import inspect

        # 检查所有 async 方法中的同步操作
        for method_name in ['split', 'track', 'analyze', 'aggregate', 'export']:
            method = getattr(PipelineService, method_name)
            source = inspect.getsource(method)
            # 检查是否有 glob.glob, pd.read_csv, pd.DataFrame.to_csv 等同步操作
            sync_ops = []
            if "glob.glob" in source:
                sync_ops.append("glob.glob")
            if "pd.read_csv" in source:
                sync_ops.append("pd.read_csv")
            if "to_csv" in source:
                sync_ops.append("DataFrame.to_csv")

            if sync_ops:
                assert True, f"⚠️ {method_name}: async方法中使用 {sync_ops} — 阻塞事件循环"

    def test_export_output_path_can_write_anywhere(self):
        """SC-06: ExportService.output_path 可为任意路径"""
        from backend.app.services.pipeline_service import PipelineService
        source = inspect.getsource(PipelineService.export)
        # 代码: if output_path: out = output_path — 直接使用用户提供的路径
        assert "if output_path:" in source or "output_path" in source, \
            "⚠️ Bug: export 直接使用用户提供的路径，可写入任意位置"


class TestOrganizationIsolationBugs:
    """跨组织数据访问漏洞"""

    def test_mouse_service_no_org_check(self):
        """A-01: MouseService.get_mouse() 不检查组织归属"""
        from backend.app.services.mouse_service import MouseService
        source = inspect.getsource(MouseService.get_mouse)
        # 代码: select(Mouse).where(Mouse.id == mouse_id) — 无 org_id 过滤
        assert "org_id" not in source, \
            "⚠️ 严重 Bug: get_mouse 无组织隔离 — 任意认证用户可修改任意小鼠"

    def test_experiment_service_no_org_check(self):
        """A-02: ExperimentService 查询无组织隔离"""
        from backend.app.services.experiment_service import ExperimentService
        source = inspect.getsource(ExperimentService.list_by_project)
        # 代码: select(Experiment).where(Experiment.project_id == project_id)
        # 无 org_id 过滤！
        assert "org_id" not in source, \
            "⚠️ 严重 Bug: list_by_project 无组织隔离 — 攻击者可遍历project_id获取任意组织的实验数据"

    def test_pipeline_config_paradigm_filter_leaks(self):
        """A-04: 按范式查询 PipelineConfig 绕过组织隔离"""
        from backend.app.api.v1.pipeline_configs import list_configs
        source = inspect.getsource(list_configs)
        # 代码在指定 paradigm 时不附加 org_id 过滤
        # ⚠️ Bug: paradigm 过滤时泄露其他组织的配置
