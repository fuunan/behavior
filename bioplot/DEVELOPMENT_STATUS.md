# BioPlot 开发状态文档

> 最后更新：2026-07-18  
> 版本：v0.2.0  
> 用途：新对话继续开发的交接文档

---

## 1. 项目概述

BioPlot 是一个对标 **GraphPad Prism** 的生物医学科研绘图桌面平台。  
技术栈：**Python 3.10+ / PySide6 / Matplotlib / Pandas / NumPy / SciPy**

入口文件：`d:\app\bioplot\main.py`  
一键启动：`d:\app\bioplot\启动BioPlot.bat`

---

## 2. 项目架构

```
bioplot/
├── core/            # 数据管理 + 主题系统
│   ├── data_manager.py    DataManager（多表项目、活动表切换、Qt Signal 通知）
│   ├── table_models.py    ColumnTable（pandas DataFrame 封装，列=组）
│   └── theme_manager.py   ThemeManager（8 种内置色板 + 自动扫描 JSON 主题）
├── plots/           # 6 种图表类型 + 统一数据结构 + 组合排版
│   ├── base_chart.py      BaseChart + ChartConfig（40+ 可配置项，含 individual_jitter）
│   ├── grouped_data.py    GroupedData（标准分组数据结构，全图表共享）★ 核心
│   ├── bar_chart.py       柱状图（单系列/多系列组合柱）
│   ├── scatter_plot.py    散点图 + Pearson 线性回归
│   ├── box_plot.py        箱线图 + 可选 Violin + 蜂群散点
│   ├── line_chart.py      折线图 + 误差带（多系列=颜色+marker区分）
│   ├── dose_response.py   剂量反应曲线（4PL 非线性拟合，Delta 方法 CI）
│   └── layout_composer.py 组合图排版引擎（GridSpec 多图网格布局）★ 新增
├── stats/           # 统计分析
│   ├── base.py            StatsResult + 前提检验（Shapiro-Wilk / Levene）
│   ├── ttest.py           Welch t 检验 + Cohen's d + 配对 t 检验
│   └── anova.py           单因素 Welch ANOVA + eta² + Tukey HSD（含手动备用）
├── ui/              # PySide6 界面层
│   ├── main_window.py     主窗口（菜单栏/工具栏/可停靠面板/图表工厂/groupby）
│   ├── chart_canvas.py    Matplotlib Canvas 封装 + 导航工具栏
│   ├── chart_config_panel.py  图表配置侧边栏
│   ├── chart_panels.py    5 种图表专属参数面板 + dose_response_panel 属性
│   ├── data_table_widget.py  可编辑数据表格（pandas ↔ QTableWidget）
│   ├── style_panel.py     风格参数面板（主题/字体/坐标轴/网格/图例）
│   ├── stats_dialog.py    统计分析对话框（独立样本/配对 t 检验 + ANOVA）
│   ├── stats_result_panel.py  统计结果展示
│   ├── layout_panel.py    组合图排版面板（网格配置 + 实时预览）★ 新增
│   └── theme.py           Qt 全局 QSS 样式表
├── plugins/         # 插件系统 ★ 已完成
│   ├── __init__.py
│   ├── base.py            Plugin 基类 + PluginRegistry 自动发现
│   └── builtin/
│       ├── __init__.py
│       ├── chart_plugins.py   5 种图表内置插件注册
│       └── stat_plugins.py    3 种统计方法内置插件注册
├── tests/           # 单元测试 ★ 新增
│   ├── test_grouped_data.py
│   ├── test_stats.py
│   ├── test_theme.py
│   ├── test_plugins.py
│   └── test_dose_response.py
├── resources/
│   ├── presets/
│   │   ├── nature.json    仿 Nature 期刊风格
│   │   ├── minimal.json   极简学术风
│   │   └── dark.json      深色科技风
│   └── ai_prompt_template.txt
├── pyproject.toml       # 项目元数据 + 依赖声明 ★ 新增
├── requirements.txt     # pip 依赖清单 ★ 新增
└── test_multi_col.csv   # 测试数据
```

---

## 3. 已完成的开发内容

### 3.1 核心数据架构 —— GroupedData ★

所有图表类型共享统一的 `GroupedData` 数据类。

```python
@dataclass
class GroupedData:
    categories: list[str]           # X 轴分组名
    series_labels: list[str]        # 数据系列名
    values: list                    # values[cat_i][series_j] = np.ndarray
    is_wide_format: bool            # 来源标识

    # 工厂方法
    from_wide_format(data, group_names)   # 宽格式（列=组）
    from_groupby(cats, series, values)    # groupby 聚合结果
```

### 3.2 5 种图表类型

| 图表 | 文件 | 多系列 | 误差 | 个体散点 |
|------|------|--------|------|---------|
| 柱状图 | `bar_chart.py` | 组合柱+图例 | SEM/SD/CI95 | jittered (可配置) |
| 散点图 | `scatter_plot.py` | N/A | N/A | 散点本身 |
| 箱线图 | `box_plot.py` | 组合箱+图例 | 箱体分位数 | 蜂群 (可配置) |
| 折线图 | `line_chart.py` | 颜色+marker | 误差带+棒 | jittered (可配置) |
| 剂量反应 | `dose_response.py` | N/A | 95% CI (Delta方法) | N/A |

### 3.3 组合图排版 ★ 新增

- **LayoutComposer** `layout_composer.py`：GridSpec 多图网格排版引擎
- **LayoutPanel** `layout_panel.py`：左右分栏对话框（左侧网格配置 + 右侧实时预览）
- 支持 1~4 行 × 1~4 列自由网格，每个单元格独立配置图表类型和数据源
- 面板字母标签（A/B/C/D...）自动标注，总标题可自定义
- 导出：PDF/PNG/SVG/TIFF
- 入口：工具栏「组合图」按钮 / 菜单「分析 → 组合图排版...」

### 3.4 插件系统 ★ 已实现

- `Plugin` 基类：`name`/`category`/`get_chart_class()`/`get_stat_method()`
- `PluginRegistry`：`discover(package)` 自动扫描注册
- 8 个内置插件：5 种图表 + 3 种统计方法
- 内置插件可通过 `bioplot.plugins.builtin` 自动发现

### 3.5 UI 系统

- **主窗口**：菜单栏(文件/编辑/分析/帮助)、工具栏(新建/导入/刷新/统计/组合图/导出)、中央图表、左侧数据面板、右侧配置面板
- **按列分组**：支持 CSV 导入后自动检测文本分组列并启用 groupby
- **图表专属面板**：QStackedWidget 切换，5 个子面板（含剂量反应 fix_top/fix_bottom）
- **新建项目**：空白表（非 demo 数据）

### 3.6 统计分析

- **StatsDialog**：宽格式 + groupby 双模式，三种方法可选
  - 独立样本 t 检验（Welch）
  - 配对 t 检验（自身前后对照）
  - 单因素 ANOVA + Tukey HSD
- **Tukey HSD**：优先使用 scikit-posthocs，不可用时自动切换手动 Bonferroni 近似
- **显著性标注**：stars / p-value / both 三种模式

### 3.7 主题系统

- `ThemeManager`：8 种内置色板 + 自动扫描 `resources/presets/*.json`
- 支持导入外部 `.bioplot` / `.json` 主题文件
- 色块编辑器：可视化调整调色板

### 3.8 工程化

- `pyproject.toml` + `requirements.txt`：完整依赖声明
- `tests/` 目录：5 个测试文件覆盖 GroupedData / Stats / Theme / Plugin / 4PL 拟合
- CSV 导入保留所有列类型，自动检测文本列并启用 groupby
- 项目打开完整支持多表恢复（含列名顺序和 active_index）

---

## 4. 已知问题（全部已修复 ✓）

所有 12 个已知问题已在 v0.2.0 修复，无遗留。

---

## 5. 后续开发计划

### 5.1 近期（当前架构内补充）

- [x] **修复 CSV 导入**：保留所有列，自动检测文本列并启用 groupby
- [x] **修复项目保存/恢复**：完整支持多表项目序列化
- [x] **暴露配对 t 检验**：StatsDialog 新增配对 t 检验选项
- [x] **连接剂量反应面板**：fix_top/fix_bottom 传入 do_draw()
- [x] **新建项目 = 空白**：一键创建空表
- [x] **置信带改进**：Delta 方法替代简化近似
- [x] **jitter 可配置**：ChartConfig.individual_jitter 统一控制
- [x] **插件系统**：Plugin 基类 + PluginRegistry + 8 个内置插件
- [x] **单元测试**：5 个测试文件
- [x] **依赖管理**：pyproject.toml + requirements.txt
- [x] **主题自动扫描**：glob("*.json") 替代硬编码

### 5.2 中期（功能扩展）

- [ ] **统计模块 multi-series 深化**：groupby 模式下可"选择系列"进行跨系列统计比较
- [ ] **多 Y 轴支持**：不同系列可绑定到左/右 Y 轴
- [ ] **图表导出优化**：UI 中暴露 DPI/格式选择器
- [ ] **热图 (Heatmap)**：基于 GroupedData 新增图表类型
- [ ] **小提琴图独立模式**：作为独立图表类型而非仅叠加到箱线图
- [ ] **数据归一化/变换**：log2、Z-score、% of control 等
- [ ] **组合图增强**：共享坐标轴、单元格间拖拽排序、模板保存

### 5.3 远期（架构升级）

- [ ] **实验设计向导**：对标 Prism 的 New Data Table → 选择数据格式
- [ ] **批处理/脚本模式**：CLI 批量处理 + Python API
- [ ] **单元测试全覆盖**：当前覆盖核心模块，UI 层尚未测试
- [ ] **打包分发**：PyInstaller 生成独立 .exe
- [ ] **第三方插件市场**：PluginRegistry 支持外部路径加载

---

## 6. 关键代码导航

### 6.1 如何添加新图表类型

1. 在 `plots/` 创建 `new_chart.py`，继承 `BaseChart`
2. 实现 `do_draw(self, data: GroupedData, **kwargs)` 方法
3. 在 `plots/__init__.py` 导出
4. 在 `ui/chart_panels.py` 添加专属参数面板（继承 `QGroupBox`，发送 `style_changed` 信号）
5. 在 `ui/main_window.py:_create_chart()` 添加分支
6. 在 `ui/chart_config_panel.py:cmb_chart_type` 添加类型名
7. （可选）在 `plugins/builtin/chart_plugins.py` 注册为插件

### 6.2 组合图排版使用

```python
from bioplot.plots.layout_composer import LayoutConfig, LayoutCell, LayoutComposer

# 构建 2×2 排版
layout = LayoutConfig(rows=2, cols=2, super_title="Figure 1")
layout.cells = [
    [LayoutCell(chart_type="bar", table_name="Table 1", title="A"),
     LayoutCell(chart_type="box", table_name="Table 1", title="B")],
    [LayoutCell(chart_type="line", table_name="Table 2", title="C"),
     LayoutCell(chart_type="scatter", table_name="Table 2", title="D")],
]

composer = LayoutComposer(layout, data_tables, chart_config)
fig = composer.render()
composer.export("figure1.pdf", fmt="pdf", dpi=300)
```

### 6.3 关键信号流

```
参数变更 → style_changed 信号 → _refresh_chart()
                                      ├── _sync_table_to_model()
                                      ├── 构建 GroupedData
                                      ├── 构建 ChartConfig（style_panel + chart_panels）
                                      ├── canvas_fig.clear() + add_subplot(111)
                                      ├── _create_chart(config, gdata, table)
                                      └── canvas.draw_idle()
```

---

## 7. 测试数据

`d:\app\bioplot\test_multi_col.csv`

| 列 | 类型 | 说明 |
|----|------|------|
| Group | str | Control, DrugA, DrugB, DrugC |
| Weight | float | 21.8 ~ 37.2 |
| Height | float | 9.8 ~ 16.0 |
| Response | float | 0.78 ~ 2.31 |
| Dose | float | 0, 5, 10, 20 |

**测试流程**：启动应用 → 导入 test_multi_col.csv → 自动检测 Group 列并启用 groupby → 切换图表类型观察多系列效果

---

## 8. 启动方式

```bash
cd D:\app
python -m bioplot.main
```

或双击 `启动BioPlot.bat`。

依赖包（如缺失会自动安装）：
```
PySide6 matplotlib pandas numpy scipy openpyxl scikit-posthocs
```

---

*本文档供新对话上下文恢复使用，建议每次重大变更后更新。*
