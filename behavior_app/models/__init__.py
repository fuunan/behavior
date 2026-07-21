# -*- coding: utf-8 -*-
"""数据模型层 — 纯 Python，无 Qt 依赖"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Experiment:
    """一次实验"""
    name: str                                    # "OF_20260701"
    type: str                                    # "OF" / "NOR" / "EPM" / "3CT"
    date: str = ""                               # "2026-07-01"
    phases: List[str] = field(default_factory=list)  # 3CT: ["phase1","phase2","phase3"]
    status: Dict[str, bool] = field(default_factory=dict)  # {"split":False, "tracked":False, "analyzed":False}
    files: Dict[str, str] = field(default_factory=dict)    # {"video":"OF_0701/video.mp4", ...}


@dataclass
class Mouse:
    """一只小鼠"""
    mouse_id: str                                # "WT-C1-1"
    path: str = ""                               # 文件夹相对路径
    metadata: Dict[str, str] = field(default_factory=dict)  # {"cage":"C1","sex":"M",...}
    experiments: Dict[str, Experiment] = field(default_factory=dict)


@dataclass
class Project:
    """一个项目"""
    project_dir: str = ""                        # 项目根目录绝对路径
    mice: Dict[str, Mouse] = field(default_factory=dict)     # {mouse_id: Mouse}
    experiment_types: List[str] = field(default_factory=list)  # ["OF","NOR","3CT"]
    experiment_names: List[str] = field(default_factory=list)  # ["OF_20260701","NOR_20260715"]
