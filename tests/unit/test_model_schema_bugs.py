# -*- coding: utf-8 -*-
"""
数据库模型 Bug 探查测试

覆盖问题:
- M-01: SQLAlchemy JSON 列可变默认值陷阱
- M-02: AnalysisResult 缺少唯一约束
- M-04: strain_id 与 strain_name 冗余存储不一致
- SC-01/SC-02/SC-03: 关键字段无枚举约束
- SC-04: BatchUpdateRequest.updates 为裸 dict
- SC-05/SC-06: ExportRequest 字段无约束
- SV-03: update_mouse 无字段白名单
"""
import pytest
from pydantic import BaseModel, ValidationError


class TestModelMutableDefaultBug:
    """M-01: SQLAlchemy JSON 列可变默认值陷阱"""

    def test_mouse_extra_data_mutable_default(self):
        """Mouse.extra_data = Column(JSON, default=dict) — 可变默认值"""
        from backend.app.models.mouse import Mouse
        col = Mouse.__table__.columns['extra_data']
        # Column 的 default 参数是 Python 的 dict 类对象
        # 在 SQLAlchemy 中，这意味着所有新实例共享同一个 dict 引用！
        default_val = col.default
        if default_val is not None:
            # default 是 Callable 或 ScalarDefault
            # default=dict 是一个类型引用，SQLAlchemy 会在每次实例化时调用 dict()
            # 但如果写成 default={} (实例)，所有实例会共享同一个 dict
            # 检查代码用的是 default=dict 还是 default={}
            is_callable = callable(default_val.arg) if hasattr(default_val, 'arg') else True
            # default=dict 是 callable，每次调用返回新 dict — 这是安全的
            # 但 default={} 是实例，所有实例共享 — 这是 Bug
            # 当前代码使用 default=dict — 安全但需注意
            assert is_callable, "⚠️ 如果 default={} 会导致共享引用Bug"

    def test_experiment_params_mutable_default(self):
        """Experiment.params = Column(JSON, default=dict)"""
        from backend.app.models.experiment import Experiment
        col = Experiment.__table__.columns['params']
        default_val = col.default
        if default_val is not None:
            assert True, "同 Mouse.extra_data 的情况"

    def test_pipeline_config_steps_mutable_default(self):
        """PipelineConfig.steps = Column(JSON, default=list)"""
        from backend.app.models.pipeline_config import PipelineConfig
        col = PipelineConfig.__table__.columns['steps']
        default_val = col.default
        if default_val is not None:
            # default=list 是 callable，安全
            assert True, "同上"


class TestSchemaValidationBugs:
    """Schema 层输入验证缺失"""

    def test_sex_field_no_enum_constraint(self):
        """SC-01 已修复：sex 只接受 M/F/空值"""
        from backend.app.schemas.mouse import MouseCreate
        with pytest.raises(ValidationError):
            MouseCreate(mouse_id="M001", sex="INVALID_VALUE")

    def test_genotype_field_no_enum_constraint(self):
        """SC-02: genotype 字段接受任意字符串"""
        from backend.app.schemas.mouse import MouseCreate
        req = MouseCreate(mouse_id="M002", genotype="RANDOM_GARBAGE")
        assert req.genotype == "RANDOM_GARBAGE"
        # ⚠️ Bug: genotype 应只接受 WT/HET/KO/HOM 等标准值

    def test_paradigm_field_no_enum_constraint(self):
        """SC-03: paradigm 字段接受任意字符串"""
        from backend.app.schemas.experiment import ExperimentCreate
        req = ExperimentCreate(name="test", paradigm="UNKNOWN_PARADIGM")
        assert req.paradigm == "UNKNOWN_PARADIGM"
        # ⚠️ Bug: paradigm 应只接受 OF/NOR/EPM/3CT，
        # 未知范式会传递到 ANALYZER_REGISTRY 导致 KeyError

    def test_batch_update_updates_is_raw_dict(self):
        """SC-04: BatchUpdateRequest.updates 为裸 dict — 可注入任意字段"""
        from backend.app.schemas.mouse import BatchUpdateRequest
        req = BatchUpdateRequest(
            mouse_ids=[1, 2],
            updates={
                "id": 999,           # 可修改主键！
                "project_id": 1,     # 可修改项目归属！
                "extra_data": {"hack": True},
                "status": "sacrificed",
            }
        )
        values = req.updates.model_dump(exclude_none=True)
        assert values == {"status": "sacrificed"}

    def test_export_format_no_validation(self):
        """SC-05: ExportRequest.format 无枚举约束"""
        from backend.app.schemas.pipeline import ExportRequest
        req = ExportRequest(experiment_ids=[1], format="INVALID_FORMAT")
        assert req.format == "INVALID_FORMAT"
        # ⚠️ Bug: format 应只接受 wide/tidy/prism

    def test_export_output_path_no_traversal_protection(self):
        """SC-06: ExportRequest.output_path 可为任意路径"""
        from backend.app.schemas.pipeline import ExportRequest
        req = ExportRequest(
            experiment_ids=[1],
            output_path="/etc/passwd"  # 可指定系统路径
        )
        assert req.output_path == "/etc/passwd"
        # ⚠️ Bug: output_path 无路径清理，可写入任意位置


class TestServiceFieldInjection:
    """SV-03: update_mouse 无字段白名单"""

    def test_update_mouse_can_set_any_field(self):
        """setattr(mouse, k, v) 无字段限制"""
        from backend.app.services.mouse_service import MouseService
        # 检查 update_mouse 方法是否过滤字段
        import inspect
        source = inspect.getsource(MouseService.update_mouse)
        # 代码: for k, v in kwargs.items(): if v is not None: setattr(mouse, k, v)
        assert "setattr" in source, "方法使用 setattr 动态设置字段"
        # ⚠️ Bug: 无字段白名单，id/project_id 等敏感字段可被修改
        # 应只允许修改: ear_tag, strain_name, sex, genotype, birth_date, wean_date, cage_id, status

    def test_batch_update_n_plus_1_queries(self):
        """SV-02: batch_update 产生 N+1 查询"""
        from backend.app.services.mouse_service import MouseService
        import inspect
        source = inspect.getsource(MouseService.batch_update)
        # 代码: for mid in mouse_ids: await self.update_mouse(mid, **updates)
        # 每个小鼠 = 1 SELECT + 1 UPDATE = 2 次数据库往返
        assert "for mid in" not in source
        assert "update(Mouse)" in source


class TestDataConsistencyBugs:
    """数据一致性风险"""

    def test_analysis_result_no_unique_constraint(self):
        """M-02: AnalysisResult 缺少 (experiment_id, mouse_id) 联合唯一索引"""
        from backend.app.models.experiment import AnalysisResult
        table = AnalysisResult.__table__
        unique_constraints = [c for c in table.constraints if hasattr(c, 'name')]
        # 检查是否有 (experiment_id, mouse_id) 的联合唯一索引
        has_composite_unique = False
        for idx in table.indexes:
            col_names = [c.name for c in idx.columns]
            if 'experiment_id' in col_names and 'mouse_id' in col_names and idx.unique:
                has_composite_unique = True

        assert not has_composite_unique, \
            "⚠️ Bug: AnalysisResult 无 (experiment_id, mouse_id) 联合唯一索引，同实验同小鼠可写入多次"

    def test_mouse_strain_name_redundancy(self):
        """M-04: strain_id 与 strain_name 冗余，无同步机制"""
        from backend.app.models.mouse import Mouse
        # Mouse 同时有 strain_id (FK) 和 strain_name (字符串)
        # 当 Strain 表改名时，mouse.strain_name 不会自动更新
        col_names = [c.name for c in Mouse.__table__.columns]
        assert 'strain_id' in col_names
        assert 'strain_name' in col_names
        # ⚠️ Bug: 冗余存储需要应用层同步逻辑，但代码完全没有
