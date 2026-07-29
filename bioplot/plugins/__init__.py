"""
插件系统 —— 可扩展的图表类型和统计方法
每个插件是一个 Python 包，包含 Plugin 子类
"""
from .base import Plugin, PluginRegistry

__all__ = ["Plugin", "PluginRegistry"]
