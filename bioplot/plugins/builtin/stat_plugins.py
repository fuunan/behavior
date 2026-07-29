"""
内置统计插件 —— 将现有统计方法注册为插件
"""
from bioplot.plugins.base import Plugin
from bioplot.stats import unpaired_ttest, paired_ttest, one_way_anova


class UnpairedTTestPlugin(Plugin):
    name = "独立样本 t 检验"
    version = "0.1.0"
    description = "Welch t 检验 + Cohen's d 效应量"
    category = "stat"

    @classmethod
    def get_stat_method(cls):
        return unpaired_ttest


class PairedTTestPlugin(Plugin):
    name = "配对 t 检验"
    version = "0.1.0"
    description = "配对 t 检验（自身前后对照）"
    category = "stat"

    @classmethod
    def get_stat_method(cls):
        return paired_ttest


class ANOVAOneWayPlugin(Plugin):
    name = "单因素 ANOVA"
    version = "0.1.0"
    description = "Welch ANOVA + η² + Tukey HSD 事后检验"
    category = "stat"

    @classmethod
    def get_stat_method(cls):
        return one_way_anova
