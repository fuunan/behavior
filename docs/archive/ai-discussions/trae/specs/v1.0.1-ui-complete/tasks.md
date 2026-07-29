# Tasks: v1.0.1 补齐 UI 未完成功能

## Task 1: 鼠详情面板 (MouseDetailDialog)
- [x] 新建 `behavior_app/ui/dialogs/mouse_detail.py`
  - `MouseDetailDialog(QDialog)` — 展示鼠完整信息
  - 信息分区：基本信息区 / 父母信息区 / 生命周期事件列表 / 实验历史表格
  - 生命周期事件支持添加/删除（通过 CommandExecutor 保存）
  - 实验历史显示实验名/类型/状态

## Task 2: 鼠房管理批量操作
- [x] 修改 `behavior_app/ui/main_window.py`
  - 在鼠房管理工具栏增加：`改笼位`、`改状态`、`添加事件` 按钮
  - `_batch_change_cage()` — 弹出输入框 → 调用 `CommandExecutor.batch_update_mice(updates)`
  - `_batch_change_status()` — 弹出下拉选择 → 更新 `__status`
  - `_batch_add_life_event()` — 弹出日期/事件输入框 → 添加 `__add_life_event`
  - 双击表格行 → 打开 MouseDetailDialog
  - 操作完成后自动 `refresh_project()`

## Task 3: 统一标定面板桥接
- [x] 重写 `behavior_app/ui/panels/calibrate_panel.py`
  - CalibratePanel 内部用一个 QStackedWidget 嵌入各范式 plugin 的标定 UI
  - 通过范式下拉切换时，动态创建/显示对应 plugin 的 build_calibration_tab()
  - 选中鼠时，自动检测该鼠已参与的实验类型并设置范式
  - 保存/加载标定通过 plugin 的原有方法

## Task 4: 结果面板轻量图表预览
- [x] 修改 `behavior_app/ui/panels/result_panel.py`
  - 增加"柱状图"和"箱线图"按钮
  - 使用 `matplotlib.backends.backend_qtagg.FigureCanvasQTAgg` 嵌入 Qt
  - 柱状图：按基因型分组的均值 ± SEM 柱状图
  - 箱线图：按基因型分组的分组箱线图
  - 图表嵌入到结果面板的 QSplitter 中（上表格下图表）

## Task 5: MouseTableWidget 拆分
- [x] 修改 `behavior_app/ui/mouse_table.py`
  - MouseTableWidget 保留为基类（通用表格逻辑：checkbox/selection/cell_changed/cellClicked）
  - `ColonyTableWidget(MouseTableWidget)` — 鼠房管理专用列
  - `ExperimentTableWidget(MouseTableWidget)` — 行为学实验专用列
  - `main_window.py` 中 `_populate_colony_table()` 改用 `ColonyTableWidget.set_data()`

# Task Dependencies
- Task 2 (批量操作) 依赖于 Task 5 完成后的 ColonyTableWidget 拆分
- Task 1 (详情面板) 独立，可与 Task 5 并行
- Task 3 (标定面板) 独立
- Task 4 (图表预览) 独立
- 建议执行顺序：Task 5 → Task 2 → Task 1（并行 Task 3, Task 4）
