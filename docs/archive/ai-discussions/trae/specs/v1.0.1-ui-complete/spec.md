# Spec: v1.0.1 补齐 UI 未完成功能

> **目标版本**: 1.0.1
> **前置版本**: 1.0.0 (核心框架已完成)
> **更新类型**: 修订号 — 功能增强、UI 补齐

---

## Why

v1.0.0 完成了核心架构和数据处理流水线，但以下 UI 功能仍为占位或缺失：
1. 统一标定面板为空占位，交互式 ROI 标定散落在各 plugin 中
2. 鼠房管理缺少详情面板和批量操作
3. 结果面板缺少轻量图表预览

## What Changes

- 统一标定面板接入各范式插件的交互式标定能力（CalibratePanel 从占位升级为桥接层）
- 新建鼠详情面板（双击行展开信息）
- 鼠房管理批量操作（改笼位/改状态/添加生命周期事件）
- 结果面板增加轻量 matplotlib 图表预览（柱状图/箱线图）
- mouse_table 拆分：ColonyTableWidget + ExperimentTableWidget（子类化复用）

---

## Impact

- Affected specs: v1.0.0-ui-colony (延续)
- Affected code:
  - `behavior_app/ui/panels/calibrate_panel.py` — 重写
  - `behavior_app/ui/dialogs/mouse_detail.py` — 新建
  - `behavior_app/ui/mouse_table.py` — 拆分+子类化
  - `behavior_app/ui/main_window.py` — 集成新组件
  - `behavior_app/ui/panels/result_panel.py` — 增加图表

---

## ADDED Requirements

### Requirement 1: 统一标定面板桥接
CalibratePanel SHALL 作为桥接层，根据实验类型范式切换，将用户的交互式标定操作转发到对应 plugin 的 build_calibration_tab() / build_roi_config_tab() 方法。

#### Scenario: 用户选中一只鼠并切换到标定面板
- **WHEN** 用户在行为学实验 Tab 中选中一只已参与实验的小鼠，切换到标定面板
- **THEN** 面板识别该鼠已参与的实验类型（OF/NOR/EPM/3CT），加载对应范式 plugin，显示该 plugin 的标定 UI（QGraphicsView + 可拖拽 ROI）

#### Scenario: 切换实验类型
- **WHEN** 用户在标定面板的下拉框中切换实验类型
- **THEN** 面板切换显示对应范式的标定 UI 和操作提示

### Requirement 2: 鼠详情面板
系统 SHALL 提供 MouseDetailDialog，双击鼠房管理表格行时弹出，展示该鼠的完整信息。

#### Scenario: 双击行打开详情
- **WHEN** 用户在鼠房管理表格中双击某一行
- **THEN** 弹出 MouseDetailDialog，显示：基本信息（品系/基因型/性别/出生日期/笼位）、父母信息、生命周期事件列表、实验历史（实验列表+状态）

#### Scenario: 编辑生命周期事件
- **WHEN** 用户在详情面板中添加/编辑生命周期事件
- **THEN** 系统通过 CommandExecutor 更新 mouse.json，并刷新 UI

### Requirement 3: 鼠房管理批量操作
系统 SHALL 支持多选小鼠后，通过工具栏按钮执行批量操作。

#### Scenario: 批量改笼位
- **WHEN** 用户勾选多只鼠，点击"改笼位"工具栏按钮
- **THEN** 弹出输入框，用户输入新笼位号，所有选中鼠的 cage_id 更新到 mouse.json

#### Scenario: 批量改状态
- **WHEN** 用户勾选多只鼠，点击"改状态"工具栏按钮
- **THEN** 弹出下拉选择（活跃/配种中/已处死/已死亡），所有选中鼠的 status 更新到 mouse.json

#### Scenario: 批量添加生命周期事件
- **WHEN** 用户勾选多只鼠，点击"添加事件"工具栏按钮
- **THEN** 弹出输入框（日期/事件类型/详情），为所有选中鼠添加同一生命周期事件

### Requirement 4: 轻量图表预览
ResultPanel SHALL 在聚合结果表格旁边增加 matplotlib 图表预览区域。

#### Scenario: 查看柱状图
- **WHEN** 用户勾选实验批次并点击"刷新结果"后，再点击"柱状图"按钮
- **THEN** 系统用 matplotlib 绘制分组柱状图（按基因型分组），嵌入 Qt 窗口显示

#### Scenario: 查看箱线图
- **WHEN** 用户勾选实验批次并点击"箱线图"按钮
- **THEN** 系统用 matplotlib 绘制分组箱线图，嵌入 Qt 窗口显示

---

## MODIFIED Requirements

### Requirement: MouseTableWidget 拆分 (修改自 v1.0.0)
MouseTableWidget SHALL 拆分为 ColonyTableWidget 和 ExperimentTableWidget 两个子类，共享基础表格逻辑。原 MouseTableWidget 作为基类保留。

---

## REMOVED Requirements

无移除项。
