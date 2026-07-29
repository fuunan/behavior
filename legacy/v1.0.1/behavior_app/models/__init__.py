# -*- coding: utf-8 -*-
"""数据模型层 — 纯 Python，无 Qt 依赖

v1.0.0: 新增鼠房管理模型（品系/笼位/繁殖/生命周期）
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import date


# ==================== 鼠房管理模型 ====================

@dataclass
class Strain:
    """品系定义"""
    id: str                              # "C57BL/6"
    full_name: str = ""                  # "C57BL/6J"
    background: str = ""                 # 遗传背景
    type: str = "inbred"                 # inbred / outbred / knockout / transgenic
    coat_color: str = ""                 # 毛色
    notes: str = ""


@dataclass
class Cage:
    """笼位"""
    id: str                              # "Cage-A3"
    room: str = ""                       # 房间号
    rack: str = ""                       # 笼架号
    position: str = ""                   # 位置
    cage_type: str = "IVC"               # IVC / static / metabolic
    status: str = "active"               # active / cleaning / retired
    notes: str = ""


@dataclass
class Litter:
    """一窝仔鼠"""
    id: str                              # "Litter-2026-0415"
    birth_date: str = ""                 # "2026-04-15"
    pup_count: int = 0                   # 仔鼠数量
    wean_date: str = ""                  # 离乳日期
    notes: str = ""


@dataclass
class BreedingPair:
    """配种对"""
    id: str                              # "Pair-001"
    sire: str = ""                       # 父本 mouse_id
    dam: str = ""                        # 母本 mouse_id
    setup_date: str = ""                 # 合笼日期
    strain: str = ""                     # 品系
    status: str = "active"               # active / retired
    litters: List[Litter] = field(default_factory=list)
    notes: str = ""


@dataclass
class LifeEvent:
    """生命周期事件"""
    date: str                            # "2026-04-15"
    event: str                           # "出生" / "离乳" / "基因鉴定" / "进入实验" / "处死"
    detail: str = ""                     # 详细信息


@dataclass
class MouseParents:
    """父母信息"""
    sire: str = ""                       # 父本 mouse_id
    dam: str = ""                        # 母本 mouse_id
    litter_id: str = ""                  # 所属窝 ID


# ==================== 行为学实验模型 ====================

@dataclass
class Experiment:
    """一次行为学实验"""
    name: str                                    # "OF_20260701"
    type: str                                    # "OF" / "NOR" / "EPM" / "3CT"
    date: str = ""                               # "2026-07-01"
    phases: List[str] = field(default_factory=list)  # 3CT: ["phase1","phase2","phase3"]
    status: Dict[str, bool] = field(default_factory=dict)  # {"split":False, "tracked":False, "analyzed":False}
    files: Dict = field(default_factory=dict)    # {"video":"OF_0701/video.mp4", ...}


@dataclass
class Mouse:
    """一只小鼠 — v1.0.0 扩充鼠房管理字段"""
    # 标识
    mouse_id: str                                # "001"
    ear_tag: str = ""                            # 耳标/脚标号

    # 基本信息
    strain: str = ""                             # 品系 ID（关联 Strain.id）
    sex: str = ""                                # "M" / "F"
    genotype: str = ""                           # "WT" / "HET" / "KO" / "HOM"
    birth_date: str = ""                         # "2026-04-15"
    wean_date: str = ""                          # 离乳日期

    # 位置与管理
    cage_id: str = ""                            # 当前笼位 ID（关联 Cage.id）
    parents: MouseParents = field(default_factory=MouseParents)
    status: str = "active"                       # active / breeding / sacrificed / died
    life_events: List[LifeEvent] = field(default_factory=list)

    # 元数据（用户自定义）
    metadata: Dict[str, str] = field(default_factory=dict)

    # 行为学实验
    path: str = ""                               # 文件夹相对路径
    experiments: Dict[str, Experiment] = field(default_factory=dict)

    @property
    def age_days(self) -> Optional[int]:
        """计算年龄（天），无出生日期返回 None"""
        if not self.birth_date:
            return None
        try:
            bd = date.fromisoformat(self.birth_date)
            return (date.today() - bd).days
        except (ValueError, TypeError):
            return None


# ==================== 批次分配 ====================

@dataclass
class BatchAssignment:
    """一次分割分配：raw视频的某个象限 → 某只鼠的某个实验"""
    raw_video: str                               # raw视频路径
    quadrant: int                                # 象限号 1-4
    mouse_id: str                                # 目标鼠
    experiment_name: str                         # 目标实验名


# ==================== 项目 ====================

@dataclass
class Project:
    """一个项目 — v1.0.0"""
    project_dir: str = ""                        # 项目根目录绝对路径

    # 鼠房管理数据
    strains: List[Strain] = field(default_factory=list)
    cages: List[Cage] = field(default_factory=list)
    breeding_pairs: List[BreedingPair] = field(default_factory=list)

    # 鼠列表
    mice: Dict[str, Mouse] = field(default_factory=dict)

    # 行为学实验
    experiment_types: List[str] = field(default_factory=list)  # ["OF","NOR","3CT"]
    experiment_names: List[str] = field(default_factory=list)  # ["OF_20260701","NOR_20260715"]

    # 路径
    raw_dir: str = ""                            # raw/ 目录
    results_dir: str = ""                        # results/ 目录
