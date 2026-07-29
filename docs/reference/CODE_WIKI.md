# BehaviorApp v1.0.0 — Code Wiki

> **动物行为学分析平台** — 鼠房管理 + 行为学实验分析 + 结果存储的综合平台
>
> 更新日期：2026-07-23 | 当前版本：1.0.0 | 上一版本：0.3.4

---

## 目录

1. [项目概述](#1-项目概述)
2. [整体架构](#2-整体架构)
3. [目录结构](#3-目录结构)
4. [模块详解](#4-模块详解)
   - [4.1 入口层 (main.py / app.py)](#41-入口层)
   - [4.2 核心逻辑层 (core/)](#42-核心逻辑层)
   - [4.3 数据模型层 (models/)](#43-数据模型层)
   - [4.4 范式分析插件层 (plugins/)](#44-范式分析插件层)
   - [4.5 用户界面层 (ui/)](#45-用户界面层)
   - [4.6 后台工作线程层 (workers/)](#46-后台工作线程层)
5. [依赖关系图](#5-依赖关系图)
6. [项目运行方式](#6-项目运行方式)
7. [关键技术点](#7-关键技术点)

---

## 1. 项目概述

BehaviorApp 是一个用于**实验鼠行为学研究**的桌面数据分析工具，主要服务于生物医学和神经科学领域的实验室。v1.0.0 将应用从单纯的"行为学分析工具"升级为"鼠房管理 + 行为学实验分析 + 结果存储"的综合平台。

### 核心功能

| 功能模块 | 说明 |
|----------|------|
| **鼠房管理** | 品系(Strain)、笼位(Cage)、配种对(BreedingPair)、窝(Litter)、生命周期(LifeEvent) 管理 |
| **行为学实验分析** | 支持 4 种行为学范式：旷场(OF)、新物体识别(NOR)、十字高架(EPM)、三箱社交(3CT) |
| **视频处理流水线** | 分割 → 追踪 → 标定 → 分析 → 结果聚合，完整的数据处理链路 |
| **交互式标定** | 拖拽式 ROI 区域绘制（矩形/圆形/多边形），逐只微调与批量应用 |
| **跨批次聚合导出** | 勾选任意实验批次，聚合结果并支持 CSV/Tidy/Prism 多格式导出 |

### 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| GUI | PySide6 (Qt6) | 桌面界面框架 |
| 视频处理 | OpenCV 4.8+ | 视频读写、背景建模、运动检测 |
| 数据分析 | pandas / numpy / scipy | 轨迹分析、统计计算、热力图 |
| 计算几何 | shapely | EPM 区域判定（多边形包含检测） |
| 打包 | PyInstaller | Windows 可执行文件分发 |

---

## 2. 整体架构

### 2.1 分层架构

```
┌─────────────────────────────────────────────────────────────┐
│                    入口层 (main.py / app.py)                 │
├─────────────────────────────────────────────────────────────┤
│                    UI 层 (ui/) [PySide6]                     │
│  ┌──────────────┐  ┌────────────────┐  ┌─────────────────┐ │
│  │ MainWindow   │  │ OperationPanel │  │ MouseTableWidget│ │
│  │ (双Tab+工具栏)│  │ (5个子面板切换) │  │ (数据表格+复选) │ │
│  └──────────────┘  └────────────────┘  └─────────────────┘ │
│  ┌──────────────┐  ┌────────────────┐                       │
│  │ calibration/ │  │    dialogs/    │                       │
│  │ (各范式标定) │  │ (弹窗/对话框)  │                       │
│  └──────────────┘  └────────────────┘                       │
├─────────────────────────────────────────────────────────────┤
│                  Worker 层 (workers/) [QThread]              │
│  SplitWorker | MaskSplitWorker | TrackWorker | BatchProcessor│
├───────────────────────┬─────────────────────────────────────┤
│  Plugins [含Qt UI]    │  Core 层 [纯Python, 零Qt依赖]       │
│  OF / NOR / EPM / 3CT │  Scanner | Commands | Tracker       │
│                       │  Splitter | Aggregator | FileUtils   │
│                       │  Metadata                           │
├───────────────────────┴─────────────────────────────────────┤
│                   Models 层 (models/) [dataclass, 纯Python]  │
│  Project | Mouse | Experiment | Strain | Cage | ...          │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 架构约束（红线）

1. `core/` 和 `models/` **禁止 import PySide6**，必须是纯 Python
2. `plugins/` 包含 Qt UI 代码（MovableRect、MovableCircle 等交互式控件），允许 import PySide6
3. `ui/` 标准 GUI 层，允许 import PySide6
4. 前后端通过**文件系统**和**JSON 文件**进行数据同步，`mouse.json` 是每只鼠的数据中枢

### 2.3 数据流

```
项目文件夹 (文件系统即数据库)
  │
  ├── colony/          ← 品系/笼位/繁殖 JSON 配置
  │   ├── strains.json
  │   ├── cages.json
  │   └── breeding.json
  │
  ├── raw/             ← 原始视频（四象限拼合）
  │   └── *.mp4
  │
  ├── {mouse_id}/      ← 每只鼠一个文件夹
  │   ├── mouse.json   ← 鼠房管理 + 实验状态（数据中枢）
  │   └── {exp_name}/  ← 每个实验一个子文件夹
  │       ├── video.mp4
  │       ├── tracking.csv
  │       ├── background.png
  │       ├── calibration.json
  │       └── analyzed/
  │           ├── {name}_all.csv     ← 单只鼠分析结果
  │           ├── {name}_sep.csv     ← 分区域统计
  │           ├── {name}_route.png   ← 轨迹图
  │           ├── {name}_heatmap.png ← 热力图
  │           └── indicator.csv      ← 合并结果
  │
  └── results/         ← 跨批次聚合结果
      └── combined_{exp1}_vs_{exp2}.csv
```

### 2.4 实验处理流水线

```
原始视频 (raw/) 
  → 【分割 Split】→ 各鼠文件夹/video.mp4
  → 【标定 Calibrate】→ calibration.json (ROI区域配置)
  → 【追踪 Track】→ tracking.csv + background.png
  → 【分析 Analyze】→ analyzed/_all.csv + _route.png + _heatmap.png
  → 【聚合 Aggregate】→ results/combined.csv (跨小鼠/跨批次)
  → 【导出 Export】→ CSV / Tidy / GraphPad Prism 格式
```

---

## 3. 目录结构

```
BehaviorApp/
├── main.py                             # 程序入口（调 app.main()）
├── pyproject.toml                      # 项目配置与依赖声明
├── run.bat                             # Windows 一键运行脚本
│
├── behavior_app/                       # 主包
│   ├── __init__.py                     # 包版本标识
│   ├── app.py                          # QApplication + MainWindow 启动
│   │
│   ├── core/                           # 核心逻辑层（纯 Python）
│   │   ├── __init__.py                 # 导出 Scanner, Aggregator, Commands
│   │   ├── scanner.py                  # 项目扫描器
│   │   ├── commands.py                 # 统一命令层 API
│   │   ├── aggregator.py               # 结果聚合器
│   │   ├── splitter.py                 # 视频四分象限分割
│   │   ├── tracker.py                  # 小鼠追踪（背景差分算法）
│   │   ├── file_utils.py               # 文件工具（中文路径/文件名解析/视频裁剪）
│   │   └── metadata.py                 # 文件名元数据检测与提取
│   │
│   ├── models/                         # 数据模型层（纯 Python dataclass）
│   │   ├── __init__.py                 # 全部模型定义
│   │   ├── mouse.py                    # 重导出 Mouse/MouseParents/LifeEvent
│   │   ├── experiment.py               # 重导出 Experiment/BatchAssignment
│   │   └── project.py                  # 重导出 Project/Strain/Cage/BreedingPair/Litter
│   │
│   ├── plugins/                        # 行为学范式插件（含 Qt UI）
│   │   ├── __init__.py                 # 插件注册表
│   │   ├── of_plugin.py                # 旷场 (Open Field)
│   │   ├── nor_plugin.py               # 新物体识别 (NOR)
│   │   ├── epm_plugin.py               # 十字高架 (EPM)
│   │   └── three_chamber_plugin.py     # 三箱社交 (3CT)
│   │
│   ├── ui/                             # 用户界面层
│   │   ├── __init__.py
│   │   ├── main_window.py              # 主窗口（双 Tab + 工具栏 + 操作面板）
│   │   ├── mouse_table.py              # 小鼠数据表格组件
│   │   ├── operation_panel.py          # 操作面板容器（QStackedWidget）
│   │   ├── panels/                     # 操作子面板
│   │   │   ├── split_panel.py          # 分割面板
│   │   │   ├── track_panel.py          # 追踪面板
│   │   │   ├── analyze_panel.py        # 分析面板
│   │   │   ├── calibrate_panel.py      # 标定面板
│   │   │   └── result_panel.py         # 结果聚合/导出面板
│   │   ├── calibration/                # 各范式标定控件
│   │   │   ├── calib_base.py           # 标定基类
│   │   │   ├── calib_of.py             # OF 标定
│   │   │   ├── calib_nor.py            # NOR 标定
│   │   │   ├── calib_epm.py            # EPM 标定
│   │   │   └── calib_3ct.py            # 3CT 标定
│   │   └── dialogs/                    # 对话框
│   │       ├── import_old.py           # 导入旧版数据
│   │       ├── mouse_edit.py           # 小鼠信息编辑
│   │       └── pattern_verify.py       # 文件名模式验证
│   │
│   └── workers/                        # 后台工作线程（QThread）
│       ├── __init__.py
│       ├── split_worker.py             # 视频分割线程
│       ├── mask_split_worker.py        # 手绘掩膜截取线程
│       ├── track_worker.py             # 追踪线程
│       └── batch_processor.py          # 批量处理器
│
├── legacy/                             # 旧版代码存档
│   └── v0.3.0.1/                       # v0.3.0.1 完整备份
│
├── doc/                                # 文档
│   ├── test_scripts/                   # 测试脚本（v0.3.x 用）
│   └── versions_update_guide/          # 各版本更新指南
│
└── .ai/                                # Agent 开发框架配置
    ├── config.yaml                     # 项目配置
    ├── rules/                          # 开发规范
    ├── agents/                         # Agent Prompt 模板
    ├── specs/active/                   # 当前活跃 Spec
    └── versions/CURRENT.md             # 当前版本说明
```

---

## 4. 模块详解

### 4.1 入口层

#### main.py
[main.py](file:///e:/数据/animal behave/BehaviorApp/main.py)

程序启动入口，调用 `behavior_app.app.main()`。旧版 v0.3.x 入口保留作为 `main_legacy.py`。

```python
import sys
from behavior_app.app import main
if __name__ == "__main__":
    sys.exit(main())
```

#### app.py
[app.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/app.py)

创建 `QApplication` 和 `MainWindow`，显示窗口后进入事件循环。

**关键函数**: `main()` — 创建 Qt 应用实例，初始化主窗口

---

### 4.2 核心逻辑层 (core/)

**约束**: 纯 Python，禁止 import PySide6。

#### 4.2.1 scanner.py — 项目扫描器
[scanner.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/core/scanner.py)

**核心类**: `ProjectScanner`

项目的数据中枢扫描器，从文件系统重建所有数据结构。文件系统是唯一真相源。

| 方法 | 说明 |
|------|------|
| `scan(project_dir)` | 完整扫描项目目录，返回 `Project` 实例 |
| `scan_dict(project_dir)` | **兼容旧版**，返回 dict 格式（供 `MouseTableWidget.set_data()` 使用） |
| `_scan_mouse(mouse_dir, folder_name)` | 扫描单只鼠文件夹：读 `mouse.json` + 实验子目录 |
| `_scan_exp_files(exp_dir)` | 扫描实验目录中的已知文件（video/mp4, tracking csv, background.png, calibration.json） |
| `_check_exp_status(exp_dir)` | 检测实验处理状态（split/tracked/calibrated/analyzed） |
| `read_mouse_json(mouse_dir)` | 读取 `mouse.json`，兼容旧版字段 |
| `write_mouse_json(mouse_dir, data)` | 写入 `mouse.json` |
| `add_experiment(mouse_dir, exp_name, exp_type)` | 为小鼠新增实验子文件夹 + 更新 `mouse.json` |
| `_read_strains(colony_dir)` | 读取 `colony/strains.json` |
| `_read_cages(colony_dir)` | 读取 `colony/cages.json` |
| `_read_breeding(colony_dir)` | 读取 `colony/breeding.json` |
| `write_colony_json(colony_dir, filename, data_dict)` | 写入 colony JSON 文件 |

#### 4.2.2 commands.py — 统一命令层
[commands.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/core/commands.py)

**核心类**: `CommandExecutor`

UI 面板和未来 Agent 入口共用的统一命令层 API。所有操作通过此 API 执行，确保数据一致性和文件系统同步。

| 方法 | 说明 |
|------|------|
| `__init__(project_dir)` | 绑定项目目录 |
| `init_project()` | 初始化项目目录结构（raw/colony/results） |
| `refresh()` | 重新扫描项目 |
| `add_mouse(mouse_id, **kwargs)` | 添加新鼠 |
| `update_mouse(mouse_id, updates)` | 更新鼠字段 |
| `add_life_event(mouse_id, date, event, detail)` | 添加生命周期事件 |
| `batch_update_mice(updates_by_mouse)` | 批量更新多只鼠 |
| `create_batch(mouse_ids, experiment_name, paradigm)` | 创建实验批次 |
| `split_and_assign(assignments, experiment_name)` | 分割并分配到各鼠文件夹 |
| `run_tracking(mouse_ids, experiment_name)` | 执行追踪 |
| `run_analysis(mouse_ids, experiment_name, paradigm, params)` | 执行分析（4种范式分发） |
| `aggregate(experiment_names, filters)` | 跨批次聚合结果 |
| `export(experiment_names, export_path, format)` | 导出（prism/wide/tidy） |

#### 4.2.3 splitter.py — 视频四分象限分割
[splitter.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/core/splitter.py)

**核心函数**: `split_one_video(video_path, output_dir)`

将一帧包含 4 个小鼠象限的原始视频分割为 4 个独立视频文件。

- 4 个象限：左上(1)、右上(2)、左下(3)、右下(4)
- 自动运动检测：跳过无鼠活动（空腔室）的象限
- 输出 `{原文件名}_{象限号}.mp4`
- 返回: `(mouse_ids, output_paths, skip_info)`

**辅助函数**: `_quadrant_has_motion()` — 检测指定象限是否有运动（老鼠活动），采用 `absdiff > 5` 像素变化 + 75分位数阈值判断

#### 4.2.4 tracker.py — 小鼠追踪
[tracker.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/core/tracker.py)

**核心函数**: `track_one_mouse(video_path, bg_dir, csv_dir, mask_path=None)`

基于**背景差分算法**追踪单只小鼠的位置。

**算法流程**:
1. 随机采样 100 帧取均值生成背景图 → 保存为 PNG
2. 逐帧背景差分 + 灰度阈值(50) + 腐蚀膨胀形态学处理
3. 轮廓过滤（面积 ≤ 2000） + 加权评分选点（面积 × 灰度均值）
4. 输出 `{name}.csv`（Frame, X, Y 三列）
5. 支持二值掩膜限定追踪范围（EPM 十字掩膜）

**关键特性**: 使用视频名哈希作为随机种子 → 同一视频每次追踪结果可复现

#### 4.2.5 file_utils.py — 文件工具
[file_utils.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/core/file_utils.py)

| 函数 | 说明 |
|------|------|
| `imread_cn(path)` | 中文路径安全读取图像（绕过 OpenCV imread） |
| `imwrite_cn(path, img)` | 中文路径安全写入图像 |
| `parse_filename(filename)` | 解析 OF/NOR 原始视频文件名（组号/范围/新旧物体/日期） |
| `find_file_recursive(base_dir, filename)` | 递归查找文件 |
| `trim_video(src, dst, trim_start, trim_end)` | 裁剪视频开头/结尾 |
| `crop_region_video(...)` | 按指定形状裁剪视频（矩形/圆形/多边形），形状区域外置黑 |
| `merge_metadata(df, metadata_csv)` | 将小鼠元数据合并到分析结果 DataFrame |

#### 4.2.6 metadata.py — 元数据工具
[metadata.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/core/metadata.py)

| 函数 | 说明 |
|------|------|
| `auto_detect_meta(filename)` | 从文件名自动识别编号/基因型/性别/阶段 |
| `detect_filename_pattern(filenames)` | 分析文件名列表，检测命名模式（分隔符/段/分类） |
| `classify_segment(values)` | 分类一个位置（编号/基因型/性别/阶段/固定文本/其他） |
| `extract_by_pattern(filenames, segments, delimiter)` | 按确认后的模式提取结构化数据 |

#### 4.2.7 aggregator.py — 结果聚合器
[aggregator.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/core/aggregator.py)

**核心类**: `IndicatorAggregator`

| 方法 | 说明 |
|------|------|
| `aggregate(project_dir, experiment_name)` | 遍历所有鼠的 `analyzed/*_all.csv`，聚合为 `indicator_{exp}.csv` |

---

### 4.3 数据模型层 (models/)

[models/\_\_init\_\_.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/models/__init__.py)

**约束**: 纯 Python dataclass，零 Qt 依赖。

#### 鼠房管理模型

| 类 | 关键字段 | 说明 |
|----|---------|------|
| `Strain` | id, full_name, background, type, coat_color | 品系定义 |
| `Cage` | id, room, rack, position, cage_type, status | 笼位信息 |
| `BreedingPair` | id, sire, dam, setup_date, strain, litters[] | 配种对（含窝列表） |
| `Litter` | id, birth_date, pup_count, wean_date | 一窝仔鼠 |
| `LifeEvent` | date, event, detail | 生命周期事件 |
| `MouseParents` | sire, dam, litter_id | 父母信息 |

#### 行为学模型

| 类 | 关键字段 | 说明 |
|----|---------|------|
| `Mouse` | mouse_id, ear_tag, strain, sex, genotype, birth_date, cage_id, parents, status, life_events[], experiments{} | 一只小鼠的完整信息 |
| `Experiment` | name, type, date, phases[], status{}, files{} | 一次行为学实验 |
| `BatchAssignment` | raw_video, quadrant, mouse_id, experiment_name | 视频分割批次分配 |
| `Project` | project_dir, strains[], cages[], breeding_pairs[], mice{}, experiment_types[], experiment_names[] | 完整的项目数据 |

---

### 4.4 范式分析插件层 (plugins/)

每个插件是一个 Python 类 + 独立的分析函数 + QThread 工作线程。

#### 4.4.1 OFPlugin — 旷场 (Open Field)
[of_plugin.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/plugins/of_plugin.py)

**范式说明**: 测试啮齿动物在开放场地的自发活动和焦虑样行为。

**核心分析函数**: `analyze_one_mouse_of(csv_path, bg_path, save_dir, total_min, arena_width_cm, roi_config)`

**分析逻辑**:
1. Arena 边界判定（优先标定 → 回退轨迹 1/99 分位）
2. Center = 内 50% 矩形（inner 50% rectangle）
3. 逐帧标记 center/periphery
4. 计算距离、速度（p2cm 换算）
5. 输出指标：total_dist, velocity, velocity_mov, immobility_time, center_time, periphery_time, center_dist, center_entries
6. 绘制轨迹图（center 紫色/periphery 红色）和热力图

**交互式控件**: `MovableRect` — 可拖拽+四角缩放+方向键微移的矩形

#### 4.4.2 NORPlugin — 新物体识别 (NOR)
[nor_plugin.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/plugins/nor_plugin.py)

**范式说明**: 测试小鼠对新/旧物体的辨别能力，评估认知功能。

**核心分析函数**: `analyze_one_mouse_nor(csv_path, bg_path, roi_config, save_dir, total_min)`

**分析逻辑**:
1. 用旧物体圈(roi_old)和新物体圈(roi_new)标记探索区
2. 逐帧标记 familiar/novel/periphery
3. 计算辨别指数 DI = (T_novel - T_familiar) / T_total
4. 计算偏好指数 PI = T_novel / T_total × 100%
5. 自动物体检测函数 `detect_roi_from_background()` 支持两种方法：
   - **方法 A**: HoughCircles 圆检测
   - **方法 B**: 自适应阈值 + 轮廓检测 + 最小外接圆直径

**交互式控件**: `MovableCircle` — 可拖拽+Ctrl滚轮缩放+方向键微移的圆圈（双层：内圈=物体，外圈=探索区）

**AI 辅助**: 支持"训练模型" → 从多只鼠的标定聚合均值/标准差 → 预测新鼠的物体位置

#### 4.4.3 EPMPlugin — 十字高架 (EPM)
[epm_plugin.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/plugins/epm_plugin.py)

**范式说明**: 测试啮齿动物焦虑水平（趋暗避高）。

**核心分析函数**: `analyze_one_mouse_epm(csv_path, bg_path, save_dir, total_min, roi_config)`

**分析逻辑**:
1. 开臂(open_arms)和闭臂(close_arms)分别绘制多个矩形
2. 中心区域自动由开闭臂交叉范围推算
3. 使用 shapely Polygon 进行质心包含判定
4. 去噪：帧间跳跃 >80px 的异常点用线性插值修复
5. 逐帧标记 open/close/center
6. 输出指标：open_time, close_time, center_time, open_entries, close_entries, open_pct

**特殊功能**: 标定完成后自动生成十字掩膜（用于追踪时排除干扰区域）

#### 4.4.4 3CT — 三箱社交
[three_chamber_plugin.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/plugins/three_chamber_plugin.py)

**范式说明**: 三箱社交实验，测试小鼠社交能力和社交新颖性偏好。

**核心分析函数**: `analyze_one_mouse_3ct(phase_csvs, bg_path, roi, analyzed_dir, total_min)`

**三个阶段**:
1. Phase1: 适应期（两侧空笼）
2. Phase2: 社交偏好期（左/右有陌生鼠 Stranger1）
3. Phase3: 社交新颖性偏好期（另一侧有陌生鼠 Stranger2）

**关键函数**: `_classify_chamber()` — 腔室判定（left/center/right），`_classify_interaction_zone()` — 社交交互区判定，`_compute_phase_metrics()` — 单阶段全量指标计算

---

### 4.5 用户界面层 (ui/)

#### 4.5.1 MainWindow — 主窗口
[main_window.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/main_window.py)

**核心类**: `MainWindow(QMainWindow)`

**布局结构**:
- **顶部**: QTabBar 双 Tab 切换（"鼠房管理" / "行为学实验"）+ 动态 QToolBar
- **中央**: QStackedWidget 双页视图
  - Tab 0: 鼠房管理表格 (`MouseTableWidget`) + 库存看板
  - Tab 1: 行为学实验表格 (`MouseTableWidget`) + 5 个操作按钮
- **底部**: QDockWidget 操作面板 (`OperationPanel`)

**关键方法**:
| 方法 | 说明 |
|------|------|
| `_load_project(project_dir)` | 加载/刷新项目，扫描文件系统，更新所有视图 |
| `_open_project()` | 打开已有项目 |
| `_new_project()` | 新建项目（初始化目录结构） |
| `_add_mouse()` | 添加单只鼠 |
| `_batch_add_mice()` | 批量录入 |
| `_goto_experiment()` | 从鼠房管理跳转到实验 Tab |
| `_apply_colony_filter()` | 应用品系/基因型/状态筛选 |

#### 4.5.2 MouseTableWidget — 小鼠表格
[mouse_table.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/mouse_table.py)

**核心类**: `MouseTableWidget(QWidget)`

**功能**:
- 鼠房管理 Tab: 显示耳标、名称、品系、基因型、性别、笼位、年龄、状态、实验数
- 行为学实验 Tab: 显示名称、笼号、性别、基因型、处理 + 实验状态列
- 实验状态可视化：待分析(橙色) / 已分割(蓝色) / 已完成(绿色)
- 元数据列**可编辑**，变更自动保存到 `mouse.json`
- 复选框多选

#### 4.5.3 OperationPanel — 操作面板
[operation_panel.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/operation_panel.py)

**核心类**: `OperationPanel(QWidget)`

使用 QStackedWidget 在 5 个子面板间切换：
- `SplitPanel` — 视频分割（raw → 各鼠文件夹）
- `TrackPanel` — 小鼠追踪（video → tracking.csv）
- `AnalyzePanel` — 行为学分析（tracking.csv → 指标）
- `CalibratePanel` — ROI 标定（暂未实现，各范式插件自行处理）
- `ResultPanel` — 结果聚合与导出

#### 4.5.4 calibration/ — 标定控件
各范式的交互式 ROI 标定控件，均继承自 calib_base.py。

| 文件 | 说明 |
|------|------|
| [calib_base.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/calibration/calib_base.py) | 标定基类 |
| [calib_of.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/calibration/calib_of.py) | OF 标定：Arena 矩形 + 比例尺 |
| [calib_nor.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/calibration/calib_nor.py) | NOR 标定：双物体圈 + Arena 矩形 |
| [calib_epm.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/calibration/calib_epm.py) | EPM 标定：多开臂/闭臂矩形 |
| [calib_3ct.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/calibration/calib_3ct.py) | 3CT 标定：腔室区域 + 交互区 |

#### 4.5.5 dialogs/ — 对话框

| 文件 | 说明 |
|------|------|
| [import_old.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/dialogs/import_old.py) | 导入旧版数据 |
| [mouse_edit.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/dialogs/mouse_edit.py) | 小鼠信息编辑对话框 |
| [pattern_verify.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/ui/dialogs/pattern_verify.py) | 文件名模式验证对话框 |

---

### 4.6 后台工作线程层 (workers/)

所有 worker 继承 `QThread`，通过 `Signal` 与 UI 层通信（进度、完成通知）。

#### 4.6.1 SplitWorker — 视频分割
[split_worker.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/workers/split_worker.py)

`SplitWorker(raw_dir, output_dir, trim_start, trim_end)`

**流程**: raw 目录中所有视频 → 可选裁剪开头/结尾 → 四分象限分割 → 输出到 output_dir

**Signals**:
- `progress(int, int, str)` — (当前, 总数, 消息)
- `finished(list)` — 完成，返回 mouse_ids 列表

#### 4.6.2 MaskSplitWorker — 手绘掩膜截取
[mask_split_worker.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/workers/mask_split_worker.py)

`MaskSplitWorker(raw_dir, output_dir, mask_rect, mask_shape, mask_data, trim_start, trim_end)`

**流程**: raw 视频 → 裁剪时间 → 按形状区域裁剪（矩形/圆形/多边形），区域外置黑

#### 4.6.3 TrackWorker — 追踪
[track_worker.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/workers/track_worker.py)

`TrackWorker(video_dir, bg_dir, csv_dir, mask_dir)`

**流程**: 遍历所有视频 → 逐视频调用 `track_one_mouse()` → 输出 CSV + 背景图

**子目录镜像**: 保持输入视频的子目录结构，输出端创建对应子目录

#### 4.6.4 BatchProcessor — 批量处理器
[batch_processor.py](file:///e:/数据/animal behave/BehaviorApp/behavior_app/workers/batch_processor.py)

`BatchProcessor(mice, experiment_name, project_dir)`

管理批量处理的队列和进度，支持 cancel 取消。

| 方法 | 说明 |
|------|------|
| `run_split(raw_video_dir)` | 逐鼠分割 |
| `run_track()` | 逐鼠追踪 |
| `run_analyze(behavior_type, total_min)` | 逐鼠分析（4种范式分发） |

---

## 5. 依赖关系图

### 5.1 模块间导入关系

```
main.py
  └→ app.py
       └→ behavior_app.ui.main_window
            ├→ behavior_app.core.scanner (ProjectScanner)
            ├→ behavior_app.core.commands (CommandExecutor)
            ├→ behavior_app.ui.mouse_table (MouseTableWidget)
            └→ behavior_app.ui.operation_panel
                 └→ behavior_app.ui.panels.*

behavior_app.core.commands
  ├→ behavior_app.core.scanner (ProjectScanner)
  ├→ behavior_app.core.splitter (split_one_video)
  ├→ behavior_app.core.tracker (track_one_mouse)
  ├→ behavior_app.core.aggregator (IndicatorAggregator)
  ├→ behavior_app.models (BatchAssignment)
  └→ behavior_app.plugins.* (OF, NOR, EPM, 3CT 分析函数)

behavior_app.plugins.of_plugin (OF)
  └→ behavior_app.core.file_utils (imread_cn, imwrite_cn, find_file_recursive)

behavior_app.plugins.nor_plugin (NOR)
  └→ behavior_app.core.file_utils

behavior_app.plugins.epm_plugin (EPM)
  └→ behavior_app.core.file_utils
  └→ shapely.geometry (Point, Polygon)

behavior_app.workers.*
  └→ behavior_app.core.splitter / tracker / file_utils

behavior_app.models.__init__
  (独立，无内部依赖)
```

### 5.2 外部依赖

```toml
[project]
dependencies = [
    "pyside6>=6.5",       # Qt6 Python 绑定
    "opencv-python>=4.8", # 计算机视觉（视频读写、图像处理）
    "pandas",             # 数据分析（CSV 读写、统计）
    "numpy",              # 数值计算（数组运算、百分位）
    "scipy",              # 科学计算（高斯滤波、聚类）
]
```

**额外隐式依赖**: `shapely` (EPM 多边形几何运算，未在 pyproject.toml 中声明)

---

## 6. 项目运行方式

### 6.1 环境要求

- Python >= 3.10
- Windows 操作系统（含中文路径支持）

### 6.2 安装依赖

```bash
# 克隆或定位到项目目录
cd BehaviorApp

# 安装核心依赖
pip install pyside6 opencv-python pandas numpy scipy shapely

# 或使用 pyproject.toml
pip install -e .
```

### 6.3 启动应用

```bash
python main.py
```

或使用 Windows 批处理：

```bash
run.bat
```

### 6.4 打包为 exe

使用 PyInstaller 打包：

```bash
pyinstaller --name BehaviorApp --windowed --add-data "behavior_app;behavior_app" main.py
```

### 6.5 典型使用流程

1. **打开/新建项目** → 选择项目文件夹（自动初始化 `raw/`、`colony/`、`results/` 目录）
2. **鼠房管理 Tab**：
   - 添加小鼠（单只/批量录入）
   - 编辑品系、基因型、性别、笼位、出生日期等信息
   - 查看库存看板
3. **行为学实验 Tab**：
   - 选中要进行实验的小鼠 → 点击"去做实验"
   - **分割**: 选择 raw 视频 → 分配象限 → 自动分割到各鼠文件夹
   - **追踪**: 选中小鼠 → 逐鼠追踪（生成 tracking.csv + background.png）
   - **标定**: 逐只绘制 ROI 区域（Arena框/物体圈/开闭臂框等）
   - **分析**: 设置参数 → 运行分析（生成指标 CSV + 轨迹图 + 热力图）
   - **结果**: 勾选实验批次 → 跨批次聚合 → 导出 CSV/Tidy/Prism

---

## 7. 关键技术点

### 7.1 文件系统即数据库

不依赖任何数据库引擎，所有数据以 JSON 文件和目录结构存储：

- `colony/` 存储品系、笼位、繁殖数据
- 每只鼠一个文件夹，`mouse.json` 是数据中枢
- 实验状态通过文件存在性推断（video.mp4 存在 → 已分割，tracking.csv 存在 → 已追踪）

### 7.2 旧版兼容性

- `ProjectScanner.scan_dict()` 返回 dict 格式，兼容 `MouseTableWidget.set_data()` 接口
- `read_mouse_json()` 自动填充 v1.0.0 新字段的默认值，兼容旧版 `mouse.json`
- `legacy/v0.3.0.1/` 保留旧版完整代码

### 7.3 中文路径处理

OpenCV 的 `cv2.imread()` 不支持中文路径，项目使用 `imread_cn()` / `imwrite_cn()` 绕过：

```python
def imread_cn(path):
    with open(path, 'rb') as f:
        return cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_COLOR)
```

### 7.4 交互式 ROI 标定

所有范式的 ROI 控件均基于 `QGraphicsView/QGraphicsScene` 实现：

- **MovableRect**: 可拖拽+四角缩放+方向键微移（Shift 加速）
- **MovableCircle**: 可拖拽+Ctrl滚轮缩放+方向键微移
- 多只鼠标定支持批量应用（"应用到全部"）
- EPM 标定完成后自动生成十字掩膜

### 7.5 种子可复现追踪

追踪算法使用视频名哈希作为随机种子，保证同一视频每次追踪结果一致：

```python
rng = np.random.RandomState(abs(hash(name)) % (2**31))
```

### 7.6 Agent 开发框架 (.ai/)

项目采用 `.ai/` 目录的 Agent 三层架构：

- `agents/` — PM/Dev/QA 三个 Agent 的 Prompt 模板
- `rules/` — 分层约束（红线/技术栈/测试）
- `specs/active/` — 当前活跃的 Spec 和 Plan
- `versions/CURRENT.md` — 版本变更记录

---

> *文档由 Code Wiki 自动生成，基于 BehaviorApp v1.0.0 源码分析。*
