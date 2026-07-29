# Spec: v1.0.0 鼠房管理 + 行为分析 UI 接通

> **目标版本**: 1.0.0
> **前置版本**: 0.3.4 (代码已部分重构为 1.0.0 架构)
> **更新类型**: 主版本架构重写

---

## 一、目标

将 BehaviorApp 从"行为学分析工具"升级为"鼠房管理 + 行为学实验分析 + 结果存储"的综合平台。

### 核心能力

1. **鼠房管理**：品系、笼位、繁殖、生命周期、库存盘点
2. **行为学实验**：分割→追踪→标定→分析→结果汇总，完整流水线
3. **鼠与实验的串联**：以实验批次为节点，从 raw 视频批处理到各鼠结果独立存储
4. **跨批次自由组合**：勾选任意批次，按基因型/性别筛选，聚合结果
5. **轻量绘图预览**：柱状图/箱线图/散点图快速查看趋势
6. **导出统计格式**：一键导出 GraphPad/SPSS/R 可读 CSV

---

## 二、数据模型

### 2.1 项目目录结构

```
MyProject/
├── raw/                           # 原始合并视频（临时）
├── colony/
│   ├── strains.json               # 品系定义
│   ├── cages.json                 # 笼位清单
│   └── breeding.json              # 配种+繁殖记录
├── results/                       # 跨鼠汇总（可重建）
├── 001-WT-M/                      # 鼠文件夹
│   ├── mouse.json                 # 完整数据
│   └── {实验名}/
│       ├── video.mp4
│       ├── tracking.csv
│       ├── background.png
│       ├── calibration.json
│       └── analyzed/
│           ├── all.csv / sep.csv
│           ├── route.png / heatmap.png
│           └── indicator.csv
└── 002-KO-F/
```

### 2.2 mouse.json 扩充

```json
{
  "mouse_id": "001",
  "ear_tag": "L01",
  "strain": "C57BL/6",
  "sex": "M",
  "genotype": "WT",
  "birth_date": "2026-04-15",
  "wean_date": "2026-05-10",
  "cage_id": "Cage-A3",
  "parents": {"sire": "Sire-B2", "dam": "Dam-C1", "litter_id": "Litter-2026-0415"},
  "status": "active",
  "life_events": [
    {"date": "2026-04-15", "event": "出生"},
    {"date": "2026-05-10", "event": "离乳"}
  ],
  "metadata": {"treatment": "Saline", "notes": ""},
  "experiments": {
    "3CT_0722": {
      "type": "3CT",
      "date": "2026-07-22",
      "status": {"split": true, "tracked": true, "analyzed": true}
    }
  }
}
```

### 2.3 colony/ JSON 文件

- `strains.json`: {strains: [{id, full_name, background, type, coat_color, notes}]}
- `cages.json`: {cages: [{id, room, rack, position, type, status}]}
- `breeding.json`: {pairs: [{id, sire, dam, setup_date, strain, status, litters: [{id, birth_date, pup_count, wean_date}]}]}

---

## 三、UI 架构

### 3.1 整体布局

```
┌─ 顶部 Tab ──────────────────────────────────────┐
│ [鼠房管理]  [行为学实验]                          │
├──────────────────────────────────────────────────┤
│  工具栏（根据 Tab 动态切换）                      │
├──────────────────────────────────────────────────┤
│  主视图（表格 / 详情 / 看板）                     │
├──────────────────────────────────────────────────┤
│  底栏操作面板（QDockWidget + QStackedWidget）     │
└──────────────────────────────────────────────────┘
```

### 3.2 Tab1: 鼠房管理

表格列: checkbox, 耳标, 名称, 品系, 基因型, 性别, 笼位, 年龄, 状态, 实验数
筛选: 品系/基因型/性别/状态/笼位 下拉
批量操作: 改笼位/改状态/添加生命周期事件/[去做实验→切Tab2]
双击展开: 鼠详情面板（基本信息 + 生命周期 + 实验历史）
底栏: 库存看板（各品系基因型数量统计）

### 3.3 Tab2: 行为学实验

保持现有 1.0.0 设计：表格主视图 + 底栏操作面板
表格: checkbox, 名称, 笼号, 性别, 基因型, 处理, 动态实验列
操作面板: 分割/追踪/分析/标定/结果 5 个子面板

### 3.4 操作面板 5 页

| 面板 | 功能 |
|------|------|
| 分割 | 选 raw 视频 + 象限分配表 → 分割到鼠文件夹 |
| 追踪 | 选鼠+实验 → 逐鼠进度条追踪 |
| 分析 | 选鼠+实验+范式 → 逐鼠进度条分析 |
| 标定 | 统一 ROI 绘制，按范式切换绘制模式 |
| 结果 | 跨批次聚合表 + 轻量绘图 + 导出 |

---

## 四、CommandExecutor API

```python
class CommandExecutor:
    create_batch(project_dir, mouse_ids, exp_name, paradigm)
    split_and_assign(project_dir, raw_videos, assignments, exp_name)
    run_tracking(project_dir, mouse_ids, exp_name)
    run_analysis(project_dir, mouse_ids, exp_name, paradigm, params)
    aggregate(project_dir, exp_names, filters)
    export(project_dir, exp_names, export_path, format='prism')
```

UI 面板直接调用 CommandExecutor，预留 Agent 入口。

---

## 五、受影响范围

| 层级 | 文件 | 变更 |
|------|------|------|
| 模型 | models/__init__.py | 扩充 Mouse/Project，新增 Strain/Cage/BreedingPair/Litter |
| 模型 | models/mouse.py, experiment.py, project.py | 从 __init__.py 拆分 |
| 核心 | core/scanner.py | 适配 colony/ + 新字段 |
| 核心 | core/commands.py | 新建 CommandExecutor |
| UI | ui/main_window.py | 顶部 Tab + 工具栏动态切换 |
| UI | ui/mouse_table.py | 拆分：MouseTableWidget → ColonyTableWidget + ExperimentTableWidget |
| UI | ui/operation_panel.py | 占位 QLabel → 真实面板 |
| UI | ui/panels/split_panel.py | 象限分配表 + 分割逻辑 |
| UI | ui/panels/track_panel.py | 逐鼠追踪进度 |
| UI | ui/panels/analyze_panel.py | 逐鼠分析进度 |
| UI | ui/panels/calibrate_panel.py | 统一标定 UI |
| UI | ui/panels/result_panel.py | 跨批次聚合+绘图+导出 |
| UI | ui/dialogs/mouse_detail.py | 新建：鼠详情面板 |
| UI | ui/widgets/ | 新建：库存看板、轻量绘图 |
| 清理 | doc/prompt/ | 删除 |
| 清理 | .ai/versions/CURRENT.md | 更新到 v1.0.0 |
