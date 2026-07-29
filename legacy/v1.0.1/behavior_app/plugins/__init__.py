# -*- coding: utf-8 -*-
"""行为学分析插件 — OF/NOR/EPM/3CT"""
from behavior_app.plugins.of_plugin import OFPlugin, OFAnalysisWorker, analyze_one_mouse_of, combine_of_results
from behavior_app.plugins.nor_plugin import NORPlugin, NORAnalysisWorker, analyze_one_mouse_nor, combine_nor_results
from behavior_app.plugins.epm_plugin import EPMPlugin, EPMAnalysisWorker, analyze_one_mouse_epm, combine_epm_results
from behavior_app.plugins.three_chamber_plugin import ThreeChamberAnalysisWorker, analyze_one_mouse_3ct, combine_3ct_results
