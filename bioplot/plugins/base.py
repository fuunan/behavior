"""
插件基类 —— 定义插件接口和生命周期
"""

import importlib
import pkgutil
from pathlib import Path
from typing import Type


class Plugin:
    """
    插件基类 —— 所有第三方/内置图表类型和统计方法均继承此类

    子类重写以下类属性即可：
    - name:       插件名称（用于显示和注册）
    - version:    版本号
    - description: 简要描述
    - category:   "chart"（图表类型）或 "stat"（统计方法）
    """

    name: str = "unnamed"
    version: str = "0.1.0"
    description: str = ""
    category: str = "chart"  # chart | stat

    @classmethod
    def get_chart_class(cls):
        """返回该插件提供的图表类（仅 chart 类插件需重写）"""
        return None

    @classmethod
    def get_stat_method(cls):
        """返回该插件提供的统计方法可调用对象（仅 stat 类插件需重写）"""
        return None

    @classmethod
    def on_load(cls):
        """插件加载时回调（注册 UI 菜单等）"""
        pass

    @classmethod
    def on_unload(cls):
        """插件卸载时回调（清理资源）"""
        pass


class PluginRegistry:
    """
    插件注册表 —— 发现、加载、管理所有插件

    用法:
        registry = PluginRegistry()
        registry.discover("bioplot.plugins.builtin")
        registry.discover("my_custom_plugins")
        for chart_plugin in registry.chart_plugins:
            chart_class = chart_plugin.get_chart_class()
    """

    def __init__(self):
        self._plugins: dict[str, Type[Plugin]] = {}
        self._loaded = False

    @property
    def plugins(self) -> dict[str, Type[Plugin]]:
        return dict(self._plugins)

    @property
    def chart_plugins(self) -> list[Type[Plugin]]:
        """返回所有图表类插件"""
        return [p for p in self._plugins.values() if p.category == "chart"]

    @property
    def stat_plugins(self) -> list[Type[Plugin]]:
        """返回所有统计方法插件"""
        return [p for p in self._plugins.values() if p.category == "stat"]

    def discover(self, package_path: str):
        """
        从 Python 包路径发现并加载插件

        Parameters:
        -----------
        package_path : 如 "bioplot.plugins.builtin"
        """
        try:
            package = importlib.import_module(package_path)
        except ImportError:
            return

        pkg_dir = Path(package.__file__).parent if package.__file__ else None
        if pkg_dir is None:
            return

        for _, module_name, is_pkg in pkgutil.iter_modules([str(pkg_dir)]):
            full_name = f"{package_path}.{module_name}"
            try:
                mod = importlib.import_module(full_name)
                # 查找模块中继承 Plugin 的类
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name)
                    if (isinstance(attr, type) and
                            issubclass(attr, Plugin) and
                            attr is not Plugin):
                        self.register(attr)
            except ImportError as e:
                print(f"[PluginRegistry] 加载失败: {full_name} — {e}")

    def register(self, plugin_cls: Type[Plugin]):
        """手动注册一个插件类"""
        if plugin_cls.name in self._plugins:
            print(f"[PluginRegistry] 覆盖已有插件: {plugin_cls.name}")
        self._plugins[plugin_cls.name] = plugin_cls
        plugin_cls.on_load()

    def unregister(self, name: str):
        """注销插件"""
        if name in self._plugins:
            self._plugins[name].on_unload()
            del self._plugins[name]

    def get(self, name: str) -> Type[Plugin] | None:
        return self._plugins.get(name)
