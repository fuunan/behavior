# Checklist: v1.0.1 补齐 UI 未完成功能

## MouseDetailDialog
- [x] 双击鼠房管理表格行可弹出 MouseDetailDialog
- [x] 详情面板显示基本信息（品系/基因型/性别/出生日期/笼位/状态）
- [x] 详情面板显示父母信息（父本/母本/窝ID）
- [x] 详情面板显示生命周期事件列表，支持添加和删除
- [x] 详情面板显示实验历史（实验名/类型/状态表格）
- [x] 编辑操作触发 mouse.json 更新并刷新 UI

## 鼠房管理批量操作
- [x] 鼠房管理工具栏出现"改笼位"/"改状态"/"添加事件"按钮
- [x] 勾选鼠后点击"改笼位"可批量更新 cage_id
- [x] 勾选鼠后点击"改状态"可批量更新 status
- [x] 勾选鼠后点击"添加事件"可批量添加生命周期事件
- [x] 批量操作后自动刷新项目视图

## 统一标定面板桥接
- [x] CalibratePanel 显示范式切换下拉 + 对应范式的标定 UI
- [x] 选中已参与实验的鼠时自动识别范式并加载标定 UI
- [x] OF/NOR/EPM/3CT 四种范式的标定 UI 可正常切换
- [x] 保存/加载标定按钮可用

## 结果面板轻量图表
- [x] 结果面板出现"柱状图"和"箱线图"按钮
- [x] 点击"柱状图"显示按基因型分组柱状图
- [x] 点击"箱线图"显示按基因型分组箱线图
- [x] 图表内嵌在 Qt 窗口中（非弹出新窗口）

## MouseTableWidget 拆分
- [x] ColonyTableWidget 继承 MouseTableWidget，鼠房管理列正确
- [x] ExperimentTableWidget 继承 MouseTableWidget，实验列正确
- [x] 鼠房管理 Tab 使用 ColonyTableWidget，行为学 Tab 使用 ExperimentTableWidget
- [x] 双击/复选/编辑保存功能在两个子类中正常工作
