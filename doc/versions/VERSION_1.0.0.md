# 项目版本报告 v1.0.0

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 1.0.0
> **上一版本**: 0.3.4
> **报告日期**: 2026-07-20
> **更新类型**: 底层架构完全重写（文件系统数据库 + 表格主视图）

---

## 一、版本概述

v1.0.0 是 BehaviorApp 的里程碑版本。核心转变：**从"处理步骤中心"变为"小鼠中心"**。

```
旧: Tab1 Split → Tab2 Track → Tab3 Analyze（按步骤组织）
新: 表格主视图 + 底栏操作面板（按小鼠组织）
```

**三个关键决策**：
1. **文件系统即数据库** — 每只鼠一个文件夹（`WT-C1-1/OF_0701/video.mp4`），不维护 JSON 注册表
2. **表格主视图** — 一行一只鼠，实验为动态列，状态格可点击
3. **底栏操作面板** — 分割/追踪/分析/标定/结果统一在底部滑出

0.3.x 所有功能设计（文件管理表格、metadata去重、动态模式识别、多文件夹追踪、Flow修复）均已整合到 1.0.0 架构中。

---

## 二、用户收益

- **小鼠即文件夹**：数据一目了然，任意工具都可直接打开
- **表格总览**：所有鼠的所有实验，一个表格看清状态
- **断点续跑**：随时关闭重开，状态完整保留
- **旧版兼容**：1.0.0 不覆盖旧版，两个版本可并行运行

---

## 三、受影响范围

| 层 | 文件数 | 说明 |
|----|--------|------|
| 骨架 + 数据层 | ~12 | `behavior_app/` 包结构 + models + core |
| Worker 层 | 5 | 从 `common_workers.py` 拆分 |
| 插件层 | 5 | 从根目录移入 `plugins/`，递归 glob 改造 |
| UI 层 | ~18 | 全新：QMainWindow + 表格 + 面板 + 对话框 + 标定骨架 |
| 测试 | 4 | 占位文件 |

---

## 四、项目文件架构

```
BehaviorApp/
├── main.py                    # 旧版入口（保留不动）
├── main_v1.py                 # ★ 1.0.0 入口
├── pyproject.toml             # ★ 打包配置
│
├── behavior_app/              # ★ 主包
│   ├── app.py                 # QApplication + MainWindow 入口
│   ├── models/                # 数据类（纯 Python）
│   │   └── __init__.py        # Experiment, Mouse, Project dataclasses
│   ├── core/                  # 核心逻辑（纯函数，无 Qt）
│   │   ├── scanner.py         # ProjectScanner — 扫描项目文件夹
│   │   ├── aggregator.py      # IndicatorAggregator — 聚合结果
│   │   ├── splitter.py        # split_one_video + _quadrant_has_motion
│   │   ├── tracker.py         # track_one_mouse
│   │   ├── metadata.py        # auto_detect_meta + 模式检测
│   │   └── file_utils.py      # find_file_recursive + trim_video 等
│   ├── workers/               # QThread 子类
│   │   ├── split_worker.py
│   │   ├── mask_split_worker.py
│   │   ├── track_worker.py
│   │   └── batch_processor.py # ★ 新增：批量编排
│   ├── plugins/               # 分析插件
│   │   ├── of_plugin.py
│   │   ├── nor_plugin.py
│   │   ├── epm_plugin.py
│   │   └── three_chamber_plugin.py
│   └── ui/                    # UI 层
│       ├── main_window.py     # QMainWindow + 工具栏
│       ├── mouse_table.py     # MouseTableWidget
│       ├── operation_panel.py # QDockWidget 容器
│       ├── panels/            # 5 个操作面板
│       ├── dialogs/           # 3 个对话框
│       └── calibration/       # 5 个标定骨架
│
├── tests/                     # ★ 测试目录
└── doc/                       # 文档（不变）
```

---

## 五、分层依赖规则

```
ui/ → models/ → core/
  │       │        │
  ├───────┴── workers/ ←──┤
  │                    │
  └────────── plugins/ ←┘
```

- `core/` 和 `plugins/` **禁止** import `PySide6` 或 `ui/`
- `workers/` 可 import `PySide6.QtCore`，禁止 import `ui/`
- `models/` 纯 Python，被所有层 import
- `ui/` 可 import 任何模块

---

## 六、文件系统数据模型

```
MyProject/
├── WT-C1-1/                   # 小鼠文件夹
│   ├── mouse.json             # metadata + 处理状态
│   ├── OF_20260701/           # 旷场实验
│   │   ├── video.mp4
│   │   ├── tracking.csv
│   │   ├── background.png
│   │   ├── calibration.json
│   │   └── analyzed/
│   └── 3CT_20260720/          # 三箱实验（多阶段）
│       ├── phase1/
│       ├── phase2/
│       └── phase3/
├── KO-C1-1/
│   └── mouse.json
└── indicator_OF_20260701.csv   # 自动聚合
```

---

## 七、兼容性

| 场景 | 行为 |
|------|------|
| 旧版 main.py | 保留不动，可继续运行 |
| 新版 main_v1.py | 独立入口，使用新包结构 |
| 旧项目导入 | ImportOldDialog 骨架已建，逻辑待实现 |
| 旧插件 | 从 behavior_app.plugins 导入路径 |


## 八、更新日志

```
v1.0.0 (2026-07-20)
  - [arch] 文件系统数据模型：一鼠一文件夹
  - [arch] models/ 三 dataclass：Project, Mouse, Experiment
  - [arch] core/ 六模块：scanner, splitter, tracker, metadata, file_utils, aggregator
  - [arch] workers/ 四 Worker + BatchProcessor
  - [arch] plugins/ 四插件移入 + import 路径重写
  - [arch] ui/ 全新：MainWindow + MouseTable + OperationPanel + 5面板 + 3对话框
  - [arch] 分层依赖规则：core/plugins 禁止 PySide6
  - [feat] main_v1.py 入口（旧 main.py 保留）
  - [feat] pyproject.toml 打包配置
```

---

*本文档随项目迭代持续更新。*
