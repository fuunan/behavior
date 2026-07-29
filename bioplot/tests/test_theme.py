"""
测试主题管理器
"""
from bioplot.core.theme_manager import ThemeManager, Theme


class TestThemeManager:
    """ThemeManager 测试"""

    def test_loads_all_themes(self):
        """应加载全部 8 个内置色板 + 3 个 JSON 主题"""
        tm = ThemeManager()
        names = tm.theme_names
        assert "BioPlot 默认" in names
        assert "Nature Wong (色盲友好)" in names
        assert "灰度学术" in names
        # 应至少有 11 个主题（8 内置 + JSON 文件主题）
        assert len(names) >= 11

    def test_apply_and_get(self):
        tm = ThemeManager()
        theme = tm.apply("BioPlot 默认")
        assert theme is not None
        assert theme.name == "BioPlot 默认"
        assert tm.current.name == "BioPlot 默认"

    def test_apply_nonexistent(self):
        tm = ThemeManager()
        result = tm.apply("不存在的主题")
        assert result is None

    def test_add_custom_theme(self):
        tm = ThemeManager()
        custom = Theme(name="Custom", is_palette_only=True,
                       data_palette=["#FF0000", "#00FF00"])
        tm.add_theme(custom)
        assert "Custom" in tm.theme_names
        assert tm.get("Custom") is custom


class TestTheme:
    """Theme 数据类测试"""

    def test_default_values(self):
        t = Theme()
        assert len(t.data_palette) == 8
        assert t.font_family == "sans-serif"
        assert not t.spine_top_visible
        assert not t.spine_right_visible

    def test_clone(self):
        t = Theme(name="Original", font_size=16)
        c = t.clone()
        assert c.name == "Original"
        assert c.font_size == 16
        # 修改克隆不影响原对象
        c.font_size = 20
        assert t.font_size == 16

    def test_from_palette(self):
        t = Theme.from_palette("Test", ["#AAA", "#BBB"], "测试")
        assert t.name == "Test"
        assert t.is_palette_only
        assert t.data_palette == ["#AAA", "#BBB"]

    def test_to_dict_and_back(self):
        t = Theme(name="Test", font_size=14, line_width=3.0)
        d = t.to_dict()
        t2 = Theme.from_dict(d)
        assert t2.name == "Test"
        assert t2.font_size == 14
        assert t2.line_width == 3.0
