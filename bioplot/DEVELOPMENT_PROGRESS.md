# BioPlot 开发进度

> 对标产品：GraphPad Prism 10  
> 技术栈：Python + PySide6 + Matplotlib + Pandas + SciPy

---

## 版本历史

| 版本 | 日期 | 里程碑 |
|------|------|--------|
| v0.1.0 | 2026-06 | 初始原型：5 种图表类型 + 基础统计 |
| v0.2.0 | 2026-07 | 组合图排版 + GroupedData 数据模型 + 插件系统 |
| v0.3.1 | 2026-07-19 | 回归修复：6 个新问题 + 测试补充 + UI 完善 |

---

## v0.3.0 更新内容

### P0 级 — 阻断性问题修复（2/2 完成）

| 需求 | 描述 | 状态 |
|------|------|------|
| P0-1 | 数据编辑撤销/恢复（Ctrl+Z/Ctrl+Y）| ✅ 已完成 |
| P0-2 | 参数变更防抖自动刷新（300ms） | ✅ 已完成 |

### P1 级 — 高频摩擦点解决（8/8 完成）

| 需求 | 描述 | 状态 |
|------|------|------|
| P1-1 | CSV 导入预览对话框（编码/分隔符/列类型检测） | ✅ 已完成 |
| P1-2 | groupby 智能推荐列（自动检测文本列→分组列） | ✅ 已完成 |
| P1-3 | 图表类型切换保留配置缓存 | ✅ 已完成 |
| P1-4 | 组合图"一键发送"工作流（快照自动命名） | ✅ 已完成 |
| P1-5 | 显著性标注智能定位（图例避让） | ✅ 已完成 |
| P1-6 | 动态图表边距（根据标签长度自适应） | ✅ 已完成 |
| P1-7 | 统一导出向导 + EMF 矢量剪贴板 | ✅ 已完成 |
| P1-8 | 项目自动保存/恢复（5分钟间隔） | ✅ 已完成 |

### P2 级 — 体验优化项（10/10 完成）

| 需求 | 描述 | 状态 |
|------|------|------|
| P2-1 | 主题应用所见即所得（控件即时同步） | ✅ 已完成 |
| P2-2 | 色板编辑增强（hex 值输入） | ✅ 已完成 |
| P2-3 | 数据表格编辑增强（NaN 高亮/追加行） | ✅ 已完成 |
| P2-4 | 图表右键菜单增强（复制数据/重置样式） | ✅ 已完成 |
| P2-5 | 状态栏信息增强（图表类型/误差/样本量） | ✅ 已完成 |
| P2-6 | 内置帮助/引导提示 + 版本号更新 | ✅ 已完成 |
| P2-7 | 快照自动命名（`{图类型} #{序号}`） | ✅ 已完成 |
| P2-8 | 剂量反应拟合失败输出错误原因 | ✅ v0.2.x 已修复 |
| P2-9 | 多系列统计支持 | ✅ 已完成 |
| P2-10 | 期刊风格主题包（Nature/Science/Cell/PLOS/Lancet/CSH） | ✅ 已完成 |

### 功能缺口补齐（3/7 完成）

| 功能 | 描述 | 状态 |
|------|------|------|
| 非参数检验 | Mann-Whitney U / Wilcoxon / Kruskal-Wallis | ✅ 已完成 |
| 数据变换 | log2 / Z-score / % of Control / Min-Max | ✅ 已完成 |
| 多重比较扩展 | Dunn 事后检验（含 Bonferroni 校正） | ✅ 已完成 |
| 两因素 ANOVA | 含交互效应分析 | 📋 计划中 |
| 重复测量 ANOVA | 动物行为实验核心需求 | 📋 计划中 |
| 生存分析 | Kaplan-Meier + Log-rank | 📋 计划中 |
| 实验设计向导 | New Data Table 引导式录入 | 📋 计划中 |

### 已知 Bug 修复（v0.2.x 遗留）

| 编号 | 描述 | 状态 |
|------|------|------|
| P0-1 | test 断言 `["Data"]` → `["Value"]` | ✅ 已修复 |
| P0-2 | `_four_param_logistic` int64 负幂崩溃 | ✅ 已修复 |
| P0-3 | `ScatterPlot` 全零方差除零 | ✅ 已修复 |
| P0-4 | `_four_param_logistic` 空数组防护 | ✅ 已修复 |
| P1 | 拟合异常日志输出 `traceback.print_exc` | ✅ 已修复 |
| P1 | `ChartPanel.set_figure` Figure 内存泄漏 | ✅ 已修复 |
| P1 | `BarChart` 多系列模式 n= 标注 | ✅ 已修复 |
| P1 | `StatsChecker.check_normality` 键名改为实际组名 | ✅ 已修复 |
| P1 | `_CellWidget.to_cell()` 魔术字符串移除 | ✅ 已修复 |
| P2 | `_use_groupby` 属性提前初始化 | ✅ 已修复 |
| P2 | "ES50" → "EC50" 注释修正 | ✅ 已修复 |
| P2 | `_PALETTES` 废弃提示 | ✅ 已修复 |
| P2 | `LineChart` `clip_on=False` → `True` | ✅ 已修复 |
| P2 | `add_significance` 输入长度校验 | ✅ 已修复 |

---

## 当前状态

### 已实现图表类型（5 + 1 组合图）

- [x] 柱状图 (Bar Chart) — 单/多系列 + 误差棒 + 个体散点
- [x] 散点图 (Scatter Plot) — 线性回归 + Pearson/Spearman + 置信带
- [x] 箱线图 (Box Plot) — 可选 Violin 叠加
- [x] 折线图 (Line Chart) — 多系列 + 误差带 + 个体散点
- [x] 剂量反应 (Dose-Response) — 4PL 拟合 + EC50 标注 + 95% CI
- [x] 组合图排版 (Layout Composer) — 快照/手动/图片三模式

### 已实现统计方法（6 + 事后检验）

- [x] 独立样本 t 检验
- [x] 配对 t 检验
- [x] 单因素 Welch ANOVA
- [x] Mann-Whitney U 检验
- [x] Wilcoxon 符号秩检验
- [x] Kruskal-Wallis 检验
- [x] Tukey HSD 事后检验
- [x] Dunn 事后检验（非参数）

### v0.3.1 回归修复

| 编号 | 描述 | 状态 |
|------|------|------|
| P0-1 | ScatterPlot linregress 零方差崩溃 | ✅ 已修复 |
| P1-1 | test_4pl_function 断言逻辑错误 | ✅ 已修复 |
| P1-2 | Wilcoxon 测试数据不充分 | ✅ 已修复 |
| P1-3 | test_theme 期望值更新 | ✅ 已修复 |
| P2-2 | transforms 注册到 UI 菜单 | ✅ 已修复 |
| 7.3 | UNDO_STACK 大小限制 (50) | ✅ 已修复 |
| 7.4 | import_dialog nrows 截断修复 | ✅ 已修复 |

### 测试覆盖增强

| 模块 | 测试 | 状态 |
|------|------|------|
| `stats/nonparametric.py` | TestNonParametric (4 个测试) | ✅ v0.3.1 新增 |
| `tests/test_dose_response.py` | 断言逻辑修正 | ✅ v0.3.1 修复 |
| `tests/test_theme.py` | 期望值更新 | ✅ v0.3.1 修复 |

### 已实现数据变换

- [x] Log2 变换
- [x] Z-Score 标准化
- [x] 相对对照组百分比
- [x] Min-Max 归一化

### 架构概览

```
bioplot/
├── core/           # 数据管理 + 表格模型 + 主题 + 变换
│   ├── data_manager.py
│   ├── table_models.py
│   ├── theme_manager.py   # 主题系统（10 个预设）
│   └── transforms.py      # 数据变换工具（v0.3.0 新增）
├── plots/          # 5 种图表 + 组合图引擎
│   ├── base_chart.py      # 基类 + ChartConfig
│   ├── grouped_data.py    # 统一数据模型
│   ├── bar_chart.py
│   ├── scatter_plot.py
│   ├── box_plot.py
│   ├── line_chart.py
│   ├── dose_response.py
│   └── layout_composer.py
├── stats/          # 6 种检验 + 事后检验
│   ├── base.py
│   ├── ttest.py
│   ├── anova.py
│   └── nonparametric.py  # v0.3.0 新增
├── ui/             # PySide6 界面
│   ├── main_window.py    # 主窗口（防抖/缓存/自动保存）
│   ├── chart_canvas.py
│   ├── chart_config_panel.py
│   ├── style_panel.py    # 色板 hex 输入 + 主题预览
│   ├── import_dialog.py  # v0.3.0 新增
│   ├── stats_dialog.py   # 含非参数检验选项
│   ├── data_table_widget.py  # Undo/Redo + NaN 高亮
│   └── ...
├── plugins/        # 插件系统
├── tests/          # 单元测试（36 个）
└── resources/      # JSON 主题预设
```

---

## 下一阶段计划（v0.4.0）

| 优先级 | 功能 | 说明 |
|--------|------|------|
| 高 | 两因素 ANOVA | 含交互效应分析 + 事后检验 |
| 高 | 重复测量 ANOVA | 动物行为实验刚需 |
| 中 | 生存分析 | Kaplan-Meier 曲线 + Log-rank 检验 |
| 中 | 实验设计向导 | 引导式数据录入（对标 Prism New Data Table） |
| 中 | 相关性矩阵 | Pearson/Spearman 热图 |
| 低 | 数据清理工具 | 异常值排除 + 缺失值插补 |
| 低 | PPTX 导出 | 科研用户常用报告工具 |
| 低 | PyInstaller 打包 | 一键 EXE 分发 |
