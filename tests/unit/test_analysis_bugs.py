# -*- coding: utf-8 -*-
"""
分析引擎 Bug 探查测试

覆盖问题:
- AN-01: total_min=0 导致除零崩溃
- AN-02: 空 DataFrame / 单帧数据崩溃
- AN-03: ThreeChamber _classify_chamber 逻辑缺陷
- AN-04: EPM 距离跳变阈值硬编码
- AN-06: NOR iterrows() 性能问题
"""
import numpy as np
import pandas as pd
import pytest
from backend.app.analysis.of import OFAnalyzer
from backend.app.analysis.nor import NORAnalyzer
from backend.app.analysis.epm import EPMAnalyzer
from backend.app.analysis.three_chamber import ThreeChamberAnalyzer, _classify_chamber


class TestOFAnalyzerBugs:
    """OF (旷场) 分析器 Bug 探查"""

    @pytest.fixture
    def analyzer(self):
        return OFAnalyzer()

    @pytest.fixture
    def normal_tracking_df(self):
        """正常追踪数据"""
        np.random.seed(42)
        n = 3000  # 10分钟@30fps=18000帧，用3000帧测试
        xs = np.random.uniform(100, 500, n)
        ys = np.random.uniform(100, 500, n)
        return pd.DataFrame({"Frame": range(n), "X": xs, "Y": ys})

    def test_zero_total_min_division_error(self, analyzer, normal_tracking_df):
        """AN-01: total_min=0 导致除零崩溃"""
        params = {"name": "test_mouse", "total_min": 0}
        try:
            result = analyzer.analyze(normal_tracking_df, params)
            # 如果代码有保护，freq 应有安全值
            assert result.indicators is not None or result.errors, \
                "⚠️ total_min=0 时 freq=len(df)/(0*60) 会除零崩溃"
        except ZeroDivisionError:
            pytest.fail("⚠️ 严重 Bug: total_min=0 导致 ZeroDivisionError 崩溃")

    def test_negative_total_min(self, analyzer, normal_tracking_df):
        """total_min 为负数时计算结果无效"""
        params = {"name": "test_mouse", "total_min": -5}
        try:
            result = analyzer.analyze(normal_tracking_df, params)
            freq = len(normal_tracking_df) / (-5 * 60)
            # 频率变为负数，所有时间指标都是负值
            if result.indicators:
                assert result.indicators.get("center_time", 0) < 0, \
                    "⚠️ Bug: total_min为负数时指标值为负（无意义）"
        except ZeroDivisionError:
            pass

    def test_single_frame_tracking_data(self, analyzer):
        """AN-02: 单帧数据 — iloc[1:] 为空表导致计算异常"""
        df = pd.DataFrame({"Frame": [0], "X": [200], "Y": [200]})
        params = {"name": "single_frame", "total_min": 10}
        try:
            result = analyzer.analyze(df, params)
            # dv = df.iloc[1:] 返回空 DataFrame
            # dv['actual_dist'].sum() = 0.0 (可接受)
            # dv['velocity'].mean() 对空表返回 NaN
            if result.indicators:
                velocity = result.indicators.get("velocity")
                assert velocity is not None, "velocity 应有值"
                # NaN 检查
                if velocity is not None and not isinstance(velocity, str):
                    assert not np.isnan(velocity) if isinstance(velocity, float) else True, \
                        "⚠️ Bug: 单帧数据 velocity 为 NaN"
        except Exception as e:
            pytest.fail(f"⚠️ 单帧数据导致异常: {e}")

    def test_empty_dataframe(self, analyzer):
        """AN-02: 空 DataFrame — 各种操作可能崩溃"""
        df = pd.DataFrame({"Frame": [], "X": [], "Y": []})
        params = {"name": "empty_mouse", "total_min": 10}
        try:
            result = analyzer.analyze(df, params)
            # 空表的 percentile、groupby 等操作可能返回 NaN 或空
            # np.percentile 对空数组返回 NaN
            if result.indicators:
                assert True, "空数据产生了结果（可能含NaN）"
        except (ValueError, IndexError) as e:
            pytest.fail(f"⚠️ Bug: 空 DataFrame 导致异常: {e}")

    def test_missing_xy_columns(self, analyzer):
        """缺少 X/Y 列应返回错误"""
        df = pd.DataFrame({"Frame": range(10), "A": range(10)})
        params = {"name": "no_xy", "total_min": 10}
        result = analyzer.analyze(df, params)
        assert len(result.errors) > 0, "缺少 X/Y 列应返回错误"
        assert "X/Y" in result.errors[0]

    def test_extremely_large_tracking_data(self, analyzer):
        """大数据集性能测试 (关联 AN-06)"""
        n = 100000  # 约 55 分钟 @ 30fps
        xs = np.random.uniform(100, 500, n)
        ys = np.random.uniform(100, 500, n)
        df = pd.DataFrame({"Frame": range(n), "X": xs, "Y": ys})
        params = {"name": "big_data", "total_min": 55}

        import time
        t0 = time.time()
        result = analyzer.analyze(df, params)
        elapsed = time.time() - t0

        # OF 使用向量化操作，应能在几秒内完成
        assert elapsed < 10, f"⚠️ OF 100k帧耗时 {elapsed:.1f}s — 向量化操作应更快"
        assert result.indicators is not None

    def test_all_same_position(self, analyzer):
        """所有帧位置相同 — 完全静止的小鼠"""
        df = pd.DataFrame({
            "Frame": range(100),
            "X": [200.0] * 100,
            "Y": [300.0] * 100
        })
        params = {"name": "still_mouse", "total_min": 10}
        result = analyzer.analyze(df, params)
        assert result.indicators is not None
        # 全静止: total_dist 应为 0 或极小
        total_dist = result.indicators.get("total_dist", 0)
        assert total_dist < 1.0, f"全静止小鼠 total_dist={total_dist} 应接近0"


class TestNORAnalyzerBugs:
    """NOR (新物体识别) 分析器 Bug 探查"""

    @pytest.fixture
    def analyzer(self):
        return NORAnalyzer()

    @pytest.fixture
    def normal_tracking_df(self):
        np.random.seed(42)
        n = 9000
        xs = np.random.uniform(50, 350, n)
        ys = np.random.uniform(50, 350, n)
        return pd.DataFrame({"Frame": range(n), "X": xs, "Y": ys})

    @pytest.fixture
    def nor_params(self):
        return {
            "name": "nor_mouse",
            "total_min": 5,
            "roi_config": {
                "old_object": {"cx": 150, "cy": 200, "r": 30},
                "new_object": {"cx": 250, "cy": 200, "r": 30},
                "pixel2cm": 0.1,
            }
        }

    def test_zero_total_min_division_error(self, analyzer, normal_tracking_df, nor_params):
        """AN-01: total_min=0 导致除零"""
        nor_params["total_min"] = 0
        try:
            result = analyzer.analyze(normal_tracking_df, nor_params)
            # 如果代码无保护，freq 会无穷大或崩溃
        except ZeroDivisionError:
            pytest.fail("⚠️ 严重 Bug: NOR total_min=0 导致 ZeroDivisionError")

    def test_missing_roi_config(self, analyzer, normal_tracking_df):
        """缺少 roi_config 应返回错误"""
        params = {"name": "no_roi", "total_min": 5}
        result = analyzer.analyze(normal_tracking_df, params)
        assert len(result.errors) > 0, "缺少 roi_config 应返回错误"
        assert "roi_config" in result.errors[0]

    def test_overlapping_object_circles(self, analyzer, normal_tracking_df, nor_params):
        """物体区域重叠时的处理"""
        # 让两个物体极度重叠
        nor_params["roi_config"]["old_object"]["cx"] = 150
        nor_params["roi_config"]["new_object"]["cx"] = 150  # 完全重叠
        nor_params["roi_config"]["old_object"]["cy"] = 200
        nor_params["roi_config"]["new_object"]["cy"] = 200

        result = analyzer.analyze(normal_tracking_df, nor_params)
        # 重叠区域会根据距离分类（d_old < d_new → familiar），但两者完全重叠时
        # 所有帧都会被判为 'familiar' 或 'novel'，没有 periphery
        assert result.indicators is not None

    def test_iterrows_performance_problem(self, analyzer):
        """AN-06: NOR iterrows() 对大数据集性能极差"""
        n = 18000  # 10分钟@30fps
        xs = np.random.uniform(50, 350, n)
        ys = np.random.uniform(50, 350, n)
        df = pd.DataFrame({"Frame": range(n), "X": xs, "Y": ys})
        params = {
            "name": "big_nor",
            "total_min": 10,
            "roi_config": {
                "old_object": {"cx": 150, "cy": 200, "r": 30},
                "new_object": {"cx": 250, "cy": 200, "r": 30},
                "pixel2cm": 0.1,
            }
        }
        import time
        t0 = time.time()
        result = analyzer.analyze(df, params)
        elapsed = time.time() - t0
        # iterrows 对 18000 行通常需要 5-30秒
        # 向量化操作应在 <1秒完成
        assert elapsed < 60, f"⚠️ NOR 18k帧 iterrows耗时 {elapsed:.1f}s — 应改用向量化"


class TestEPMAnalyzerBugs:
    """EPM (高架十字迷宫) 分析器 Bug 探查"""

    @pytest.fixture
    def analyzer(self):
        return EPMAnalyzer()

    @pytest.fixture
    def epm_tracking_df(self):
        np.random.seed(42)
        n = 9000
        xs = np.random.uniform(100, 400, n)
        ys = np.random.uniform(100, 400, n)
        return pd.DataFrame({"Frame": range(n), "X": xs, "Y": ys})

    @pytest.fixture
    def epm_params(self):
        return {
            "name": "epm_mouse",
            "total_min": 5,
            "roi_config": {
                "open_arms": [
                    {"x1": 100, "y1": 150, "x2": 200, "y2": 250},
                    {"x1": 300, "y1": 150, "x2": 400, "y2": 250},
                ],
                "close_arms": [
                    {"x1": 200, "y1": 100, "x2": 300, "y2": 150},
                    {"x1": 200, "y1": 250, "x2": 300, "y2": 300},
                ],
                "pixel2cm": 0.1,
            }
        }

    def test_zero_total_min_handling(self, analyzer, epm_tracking_df, epm_params):
        """AN-01: EPM 中 total_min=0 有保护（但其他分析器没有）"""
        epm_params["total_min"] = 0
        result = analyzer.analyze(epm_tracking_df, epm_params)
        # EPM 有 `if total_min > 0 else 1.0` 保护
        assert result.indicators is not None, "EPM 应有 total_min=0 保护"
        # ⚠️ 但 OF 和 NOR 没有这个保护！不一致

    def test_no_roi_config_defaults_to_center(self, analyzer, epm_tracking_df):
        """无 ROI 配置时，所有帧被判为中心区域"""
        params = {"name": "no_roi", "total_min": 5}
        result = analyzer.analyze(epm_tracking_df, params)
        # 无 ROI → open_polys=[], close_polys=[] → 所有帧判定 'center'
        assert result.indicators is not None
        center_time = result.indicators.get("center_time", 0)
        open_time = result.indicators.get("open_time", 0)
        close_time = result.indicators.get("close_time", 0)
        # ⚠️ Bug: center_time 应占总时间的 100%
        assert center_time > 0, "无ROI时应全部为center区域"

    def test_hardcoded_jump_threshold_80px(self, analyzer):
        """AN-04: 80像素跳跃阈值对不同分辨率不适用"""
        # 模拟低分辨率视频 (200x200)
        n = 500
        xs = np.random.uniform(0, 200, n)
        ys = np.random.uniform(0, 200, n)
        # 在低分辨率中，80像素相当于画面的40%，阈值过大
        # 正常的小鼠移动也可能超过80像素
        df = pd.DataFrame({"Frame": range(n), "X": xs, "Y": ys})
        params = {"name": "low_res", "total_min": 5}
        result = analyzer.analyze(df, params)
        # ⚠️ Bug: 硬编码80像素对低分辨率视频过于宽松，
        # 对高分辨率视频(4K)又过于严格

    def test_consecutive_bad_frames_o_n2(self, analyzer):
        """AN-05: 连续坏帧修复的 O(n^2) 风险"""
        # 构造大量连续异常帧
        n = 10000
        xs = np.full(n, 200.0)
        ys = np.full(n, 300.0)
        # 每隔5帧插入一个大跳变（>80像素）
        for i in range(1, n, 5):
            xs[i] = 200 + 100  # jump > 80
            ys[i] = 300 + 100

        df = pd.DataFrame({"Frame": range(n), "X": xs, "Y": ys})
        params = {"name": "many_jumps", "total_min": 5}

        import time
        t0 = time.time()
        result = analyzer.analyze(df, params)
        elapsed = time.time() - t0
        # O(n^2) 风险: 2000个连续坏帧会导致大量 while 循环
        assert elapsed < 30, f"⚠️ EPM 异常帧修复耗时 {elapsed:.1f}s — 可能有O(n^2)问题"


class TestThreeChamberAnalyzerBugs:
    """3CT (三箱社交) 分析器 Bug 探查"""

    def test_classify_chamber_center_logic_bug(self):
        """AN-03: _classify_chamber 中心腔室判定逻辑缺陷"""
        # 正常配置: left在左, right在右，中间有间隙
        left_rect = {"x1": 0, "y1": 0, "x2": 100, "y2": 200}
        right_rect = {"x1": 150, "y1": 0, "x2": 250, "y2": 200}

        # 中心腔室应在 x: 100~150, y: 0~200
        result = _classify_chamber(125, 100, left_rect, right_rect)
        assert result == "center", "正常配置中心判定应正确"

        # ⚠️ 颠倒配置: left在右, right在左
        swapped_left = {"x1": 150, "y1": 0, "x2": 250, "y2": 200}
        swapped_right = {"x1": 0, "y1": 0, "x2": 100, "y2": 200}

        # 代码中:
        # cx1 = min(left_rect['x2'], right_rect['x2']) = min(250, 100) = 100
        # cx2 = max(left_rect['x1'], right_rect['x1']) = max(150, 0) = 150
        # cx1 < cx2 → 100 < 150 → True → 中心区域 x: 100~150
        # 但此时 left_rect 覆盖 x: 150~250, right_rect 覆盖 x: 0~100
        # 中心区域应该是 x: 100~150（逻辑碰巧正确但不稳定）

        result_swapped = _classify_chamber(125, 100, swapped_left, swapped_right)
        # ⚠️ Bug: 颠倒时中心判定结果取决于重叠区域的计算方式
        # cx1 = min(250, 100) = 100, cx2 = max(150, 0) = 150
        # 中心判定 x:100~150 — 与正常配置一致，但这是因为 min/max 碰巧正确

    def test_classify_chamber_overlapping_rects(self):
        """AN-03: 重叠矩形时中心判定完全错误"""
        # 两个腔室部分重叠
        left_rect = {"x1": 0, "y1": 0, "x2": 150, "y2": 200}  # x0~150
        right_rect = {"x1": 100, "y1": 0, "x2": 250, "y2": 200}  # x100~250

        # cx1 = min(left['x2'], right['x2']) = min(150, 250) = 150
        # cx2 = max(left['x1'], right['x1']) = max(0, 100) = 100
        # cx1=150 > cx2=100 → cx1 < cx2 条件不满足 → 无中心区域！
        # ⚠️ Bug: 重叠矩形时完全没有中心腔室，所有点都是 outside

        # 中心点 (125, 100) 本应在重叠区域或中心腔室
        result = _classify_chamber(125, 100, left_rect, right_rect)
        # 125 在 left(0~150) 和 right(100~250) 中 → in_left=True
        # in_left 判定优先 → 返回 'left'
        assert result == "left", "⚠️ Bug: 重叠区域中的点被归入left而非center"

    def test_classify_chamber_identical_rects(self):
        """两个完全相同的矩形 — 无中心区域"""
        rect = {"x1": 0, "y1": 0, "x2": 200, "y2": 200}

        # cx1 = min(200, 200) = 200
        # cx2 = max(0, 0) = 0
        # cx1 > cx2 → 无中心 → 全部 outside 或 left/right
        # ⚠️ Bug: 完全相同矩形时所有在矩形内的点优先判为 left
        result = _classify_chamber(100, 100, rect, rect)
        assert result == "left", "⚠️ Bug: 完全相同矩形时无中心判定"

    def test_missing_roi_config(self):
        """缺少 roi_config 应返回错误"""
        analyzer = ThreeChamberAnalyzer()
        df = pd.DataFrame({"X": [100], "Y": [100]})
        params = {"name": "no_roi"}
        result = analyzer.analyze(df, params)
        assert len(result.errors) > 0

    def test_empty_phase_data(self):
        """缺失 phase 数据应填0而非崩溃"""
        analyzer = ThreeChamberAnalyzer()
        params = {
            "name": "missing_phase",
            "total_min": 10,
            "roi_config": {
                "left_rect": {"x1": 0, "y1": 0, "x2": 100, "y2": 200},
                "right_rect": {"x1": 150, "y1": 0, "x2": 250, "y2": 200},
                "social_side": "left",
            }
        }
        # 只有 phase2，其他缺失
        tracking_data = {
            "phase2": pd.DataFrame({
                "X": np.random.uniform(0, 250, 100),
                "Y": np.random.uniform(0, 200, 100)
            })
        }
        result = analyzer.analyze(tracking_data, params)
        assert result.indicators is not None
        # P1 和 P3 指标应为 0
        assert result.indicators.get("P1_total_dist", -1) == 0.0
        assert result.indicators.get("P3_total_dist", -1) == 0.0
