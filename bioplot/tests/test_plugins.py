"""
测试插件系统
"""
from bioplot.plugins.base import Plugin, PluginRegistry


class _MockChartPlugin(Plugin):
    name = "MockChart"
    version = "1.0"
    description = "测试用图表插件"
    category = "chart"


class _MockStatPlugin(Plugin):
    name = "MockStat"
    version = "1.0"
    description = "测试用统计插件"
    category = "stat"


class TestPluginRegistry:
    """PluginRegistry 测试"""

    def test_register_and_get(self):
        reg = PluginRegistry()
        reg.register(_MockChartPlugin)
        assert reg.get("MockChart") is _MockChartPlugin
        assert len(reg.chart_plugins) == 1
        assert len(reg.stat_plugins) == 0

    def test_unregister(self):
        reg = PluginRegistry()
        reg.register(_MockChartPlugin)
        reg.unregister("MockChart")
        assert reg.get("MockChart") is None
        assert len(reg.chart_plugins) == 0

    def test_chart_vs_stat_classification(self):
        reg = PluginRegistry()
        reg.register(_MockChartPlugin)
        reg.register(_MockStatPlugin)
        assert len(reg.chart_plugins) == 1
        assert len(reg.stat_plugins) == 1
        assert reg.chart_plugins[0] is _MockChartPlugin
        assert reg.stat_plugins[0] is _MockStatPlugin

    def test_duplicate_register(self):
        """重复注册同一名称应覆盖"""
        reg = PluginRegistry()
        reg.register(_MockChartPlugin)
        reg.register(_MockChartPlugin)  # 不抛异常
        assert len(reg.chart_plugins) == 1


class TestPluginBase:
    """Plugin 基类测试"""

    def test_default_values(self):
        assert Plugin.name == "unnamed"
        assert Plugin.category == "chart"
        assert Plugin.get_chart_class() is None
        assert Plugin.get_stat_method() is None

    def test_get_chart_class(self):
        """子类可返回图表类"""
        result = _MockChartPlugin.get_chart_class()
        assert result is None  # 默认实现返回 None
