"""
BioPlot 综合功能测试脚本
模拟用户操作流程，测试软件各功能模块
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib
matplotlib.use("Agg")  # 无头模式

import numpy as np
import pandas as pd
from datetime import datetime

# 测试结果记录
test_results = []
passed = 0
failed = 0
errors = []

def record_test(module, test_name, status, details=""):
    global passed, failed
    result = {
        "module": module,
        "test_name": test_name,
        "status": status,
        "details": details,
        "timestamp": datetime.now().strftime("%H:%M:%S")
    }
    test_results.append(result)
    if status == "PASS":
        passed += 1
    else:
        failed += 1
        errors.append(f"[{module}] {test_name}: {details}")
    print(f"  [{status}] {test_name}")

def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

# ================================================================
# 1. 数据模型测试
# ================================================================
section("1. 数据模型 (GroupedData)")

try:
    from bioplot.plots.grouped_data import GroupedData
    
    # 测试1: 宽格式数据创建
    data1 = np.array([1.2, 2.3, 3.1, 2.8, 3.5])
    data2 = np.array([4.2, 5.1, 4.8, 5.5, 6.0])
    gdata = GroupedData.from_wide_format([data1, data2], ["Control", "Treatment"])
    record_test("DataModel", "宽格式数据创建", "PASS", f"组数: {gdata.n_groups}, 组名: {gdata.group_names}")
    
    # 测试2: 获取组数据
    group_data = gdata.get_group("Control")
    assert len(group_data) == 5
    record_test("DataModel", "获取单组数据", "PASS")
    
    # 测试3: 描述性统计
    stats = gdata.group_stats("Control")
    assert "mean" in stats
    assert "std" in stats
    assert "n" in stats
    record_test("DataModel", "描述性统计计算", "PASS", f"均值={stats['mean']:.2f}, SD={stats['std']:.2f}")
    
    # 测试4: 多系列数据
    gdata_multi = GroupedData.from_groupby(
        ["Ctrl", "Drug"],
        ["Weight", "Height"],
        [
            [np.array([20, 21, 22]), np.array([10, 11, 12])],
            [np.array([25, 26, 27]), np.array([13, 14, 15])],
        ],
    )
    assert gdata_multi.n_series == 2
    record_test("DataModel", "多系列数据创建", "PASS", f"系列数: {gdata_multi.n_series}")
    
    # 测试5: 空数据处理
    gdata_empty = GroupedData.from_wide_format([], [])
    record_test("DataModel", "空数据处理", "PASS")
    
except Exception as e:
    record_test("DataModel", "数据模型测试", "FAIL", str(e))

# ================================================================
# 2. 柱状图测试
# ================================================================
section("2. 柱状图 (Bar Chart)")

try:
    from bioplot.plots.bar_chart import BarChart
    from bioplot.plots.base_chart import ChartConfig
    
    config = ChartConfig()
    chart = BarChart(config)
    
    # 测试1: 基础柱状图
    fig = chart.draw(data=gdata, error_type="SEM", show_points=True)
    assert fig is not None
    record_test("BarChart", "基础柱状图+SEM误差棒+散点", "PASS")
    chart.clear()
    
    # 测试2: SD误差
    fig = chart.draw(data=gdata, error_type="SD", show_points=False)
    assert fig is not None
    record_test("BarChart", "SD误差棒模式", "PASS")
    chart.clear()
    
    # 测试3: 95%置信区间
    fig = chart.draw(data=gdata, error_type="CI95")
    assert fig is not None
    record_test("BarChart", "95%置信区间误差", "PASS")
    chart.clear()
    
    # 测试4: 多系列柱状图
    fig = chart.draw(data=gdata_multi, error_type="SEM", show_points=True)
    assert fig is not None
    record_test("BarChart", "多系列柱状图", "PASS")
    chart.clear()
    
    # 测试5: 单组数据
    gdata_single = GroupedData.from_wide_format([np.array([1,2,3,4,5])], ["Only"])
    fig = chart.draw(data=gdata_single)
    assert fig is not None
    record_test("BarChart", "单组数据柱状图", "PASS")
    chart.clear()
    
except Exception as e:
    record_test("BarChart", "柱状图测试", "FAIL", str(e))

# ================================================================
# 3. 箱线图测试
# ================================================================
section("3. 箱线图 (Box Plot)")

try:
    from bioplot.plots.box_plot import BoxPlot
    
    chart = BoxPlot(ChartConfig())
    
    # 测试1: 基础箱线图
    fig = chart.draw(data=gdata, show_violin=False, show_points=True)
    assert fig is not None
    record_test("BoxPlot", "基础箱线图+散点", "PASS")
    chart.clear()
    
    # 测试2: 小提琴叠加
    fig = chart.draw(data=gdata, show_violin=True, show_points=False)
    assert fig is not None
    record_test("BoxPlot", "小提琴图叠加模式", "PASS")
    chart.clear()
    
    # 测试3: 多系列箱线图
    fig = chart.draw(data=gdata_multi, show_points=True)
    assert fig is not None
    record_test("BoxPlot", "多系列箱线图", "PASS")
    chart.clear()
    
except Exception as e:
    record_test("BoxPlot", "箱线图测试", "FAIL", str(e))

# ================================================================
# 4. 散点图测试
# ================================================================
section("4. 散点图 (Scatter Plot)")

try:
    from bioplot.plots.scatter_plot import ScatterPlot
    
    chart = ScatterPlot(ChartConfig())
    np.random.seed(42)
    x = np.linspace(0, 10, 30)
    y = 2 * x + 1 + np.random.normal(0, 1.5, 30)
    
    # 测试1: 线性回归+置信带
    fig = chart.draw(x_data=x, y_data=y, show_regression=True, show_ci=True)
    assert fig is not None
    record_test("ScatterPlot", "线性回归+95%置信带", "PASS")
    chart.clear()
    
    # 测试2: 纯散点
    fig = chart.draw(x_data=x, y_data=y, show_regression=False, show_ci=False)
    assert fig is not None
    record_test("ScatterPlot", "纯散点模式", "PASS")
    chart.clear()
    
    # 测试3: 少数据点
    x_small = np.array([1.0, 2.0])
    y_small = np.array([3.0, 4.0])
    fig = chart.draw(x_data=x_small, y_data=y_small)
    assert fig is not None
    record_test("ScatterPlot", "极少数据点处理", "PASS")
    chart.clear()
    
    # 测试4: 零方差X值
    x_zero = np.array([5.0, 5.0, 5.0, 5.0])
    y_zero = np.array([1.0, 2.0, 3.0, 4.0])
    fig = chart.draw(x_data=x_zero, y_data=y_zero)
    assert fig is not None
    record_test("ScatterPlot", "零方差X值处理", "PASS")
    chart.clear()
    
except Exception as e:
    record_test("ScatterPlot", "散点图测试", "FAIL", str(e))

# ================================================================
# 5. 折线图测试
# ================================================================
section("5. 折线图 (Line Chart)")

try:
    from bioplot.plots.line_chart import LineChart
    
    chart = LineChart(ChartConfig())
    
    # 测试1: 基础折线图
    fig = chart.draw(data=gdata, error_type="SEM", show_points=True)
    assert fig is not None
    record_test("LineChart", "基础折线图+误差带+散点", "PASS")
    chart.clear()
    
    # 测试2: 多系列折线图
    fig = chart.draw(data=gdata_multi, error_type="SD", show_points=True)
    assert fig is not None
    record_test("LineChart", "多系列折线图", "PASS")
    chart.clear()
    
    # 测试3: 无散点模式
    fig = chart.draw(data=gdata, show_points=False)
    assert fig is not None
    record_test("LineChart", "无散点纯折线模式", "PASS")
    chart.clear()
    
except Exception as e:
    record_test("LineChart", "折线图测试", "FAIL", str(e))

# ================================================================
# 6. 剂量反应曲线测试
# ================================================================
section("6. 剂量反应曲线 (Dose-Response)")

try:
    from bioplot.plots.dose_response import DoseResponse
    
    chart = DoseResponse(ChartConfig())
    
    # 生成模拟剂量反应数据
    np.random.seed(42)
    dose = np.logspace(-8, -4, 12)
    response = 0.1 + 0.9 / (1 + 10 ** (-(np.log10(dose) + 6)))
    response += np.random.normal(0, 0.03, len(dose))
    
    # 测试1: 4PL拟合
    fig = chart.draw(x_data=dose, y_data=response)
    assert fig is not None
    record_test("DoseResponse", "4参数Logistic拟合", "PASS")
    chart.clear()
    
    # 测试2: 固定上下限
    fig = chart.draw(x_data=dose, y_data=response, fix_top=1.0, fix_bottom=0.0)
    assert fig is not None
    record_test("DoseResponse", "固定上下限拟合", "PASS")
    chart.clear()
    
    # 测试3: 少数据点处理
    dose_small = np.array([1e-8, 1e-6, 1e-4])
    resp_small = np.array([0.1, 0.5, 0.9])
    fig = chart.draw(x_data=dose_small, y_data=resp_small)
    assert fig is not None
    record_test("DoseResponse", "少数据点降级处理", "PASS")
    chart.clear()
    
except Exception as e:
    record_test("DoseResponse", "剂量反应测试", "FAIL", str(e))

# ================================================================
# 7. 统计分析测试
# ================================================================
section("7. 统计分析功能")

try:
    from bioplot.stats.ttest import unpaired_ttest, paired_ttest
    from bioplot.stats.anova import one_way_anova
    from bioplot.stats.nonparametric import mann_whitney_u, wilcoxon_signed_rank, kruskal_wallis
    
    np.random.seed(42)
    
    # 测试1: 独立样本t检验 - 显著差异
    data_a = np.random.normal(10, 2, 15)
    data_b = np.random.normal(15, 2, 15)
    result = unpaired_ttest(data_a, data_b, "Group A", "Group B")
    assert result.p_value < 0.001
    record_test("Stats", "独立样本t检验(显著)", "PASS", 
                f"t={result.t_statistic:.2f}, p={result.p_value:.4f}, {result.significance}")
    
    # 测试2: 独立样本t检验 - 无差异
    data_c = np.random.normal(10, 2, 15)
    data_d = np.random.normal(10.5, 2, 15)
    result = unpaired_ttest(data_c, data_d)
    record_test("Stats", "独立样本t检验(无差异)", "PASS", f"p={result.p_value:.4f}")
    
    # 测试3: 配对t检验
    before = np.random.normal(100, 10, 20)
    after = before + np.random.normal(-15, 5, 20)
    result = paired_ttest(before, after, "Before", "After")
    assert result.p_value < 0.001
    record_test("Stats", "配对t检验", "PASS", f"p={result.p_value:.4f}")
    
    # 测试4: 单因素ANOVA
    groups = [
        np.random.normal(10, 2, 12),
        np.random.normal(15, 2, 12),
        np.random.normal(20, 2, 12),
    ]
    result = one_way_anova(groups, ["Low", "Mid", "High"])
    assert result.p_value < 0.001
    has_posthoc = result.post_hoc is not None and len(result.post_hoc) > 0
    record_test("Stats", "单因素ANOVA+事后检验", "PASS", 
                f"F={result.f_statistic:.2f}, p={result.p_value:.4f}, 事后检验={'有' if has_posthoc else '无'}")
    
    # 测试5: Mann-Whitney U检验
    result = mann_whitney_u(data_a, data_b, "A", "B")
    assert result.p_value < 0.001
    record_test("Stats", "Mann-Whitney U检验", "PASS", f"p={result.p_value:.4f}")
    
    # 测试6: Wilcoxon符号秩检验
    result = wilcoxon_signed_rank(before, after, "Before", "After")
    assert result.p_value < 0.001
    record_test("Stats", "Wilcoxon符号秩检验", "PASS", f"p={result.p_value:.4f}")
    
    # 测试7: Kruskal-Wallis检验
    result = kruskal_wallis(groups, ["Low", "Mid", "High"])
    assert result.p_value < 0.001
    record_test("Stats", "Kruskal-Wallis检验", "PASS", f"H={result.h_statistic:.2f}, p={result.p_value:.4f}")
    
    # 测试8: 小样本处理
    result = unpaired_ttest(np.array([1.0]), np.array([2.0]))
    assert np.isnan(result.p_value)
    record_test("Stats", "小样本边界处理", "PASS")
    
except Exception as e:
    record_test("Stats", "统计分析测试", "FAIL", str(e))

# ================================================================
# 8. 数据变换测试
# ================================================================
section("8. 数据变换功能")

try:
    from bioplot.core.transforms import TransformEngine
    
    engine = TransformEngine()
    test_data = np.array([1.0, 2.0, 4.0, 8.0, 16.0])
    
    # 测试1: Log2变换
    result = engine.log2_transform(test_data)
    assert np.allclose(result, [0, 1, 2, 3, 4])
    record_test("Transforms", "Log2变换", "PASS")
    
    # 测试2: Z-Score标准化
    result = engine.zscore_transform(test_data)
    assert abs(np.mean(result)) < 0.01
    assert abs(np.std(result) - 1.0) < 0.01
    record_test("Transforms", "Z-Score标准化", "PASS", f"均值={np.mean(result):.4f}, SD={np.std(result):.4f}")
    
    # 测试3: 相对对照组百分比
    result = engine.percent_of_control(test_data, control_mean=test_data[0])
    assert result[0] == 100.0
    record_test("Transforms", "相对对照组百分比", "PASS", f"首值={result[0]}%")
    
    # 测试4: Min-Max归一化
    result = engine.minmax_transform(test_data)
    assert result.min() == 0.0
    assert result.max() == 1.0
    record_test("Transforms", "Min-Max归一化", "PASS", f"范围=[{result.min()}, {result.max()}]")
    
    # 测试5: 可用变换列表
    transforms = engine.available_transforms
    assert len(transforms) >= 4
    record_test("Transforms", "变换注册列表", "PASS", f"共{len(transforms)}种变换")
    
except Exception as e:
    record_test("Transforms", "数据变换测试", "FAIL", str(e))

# ================================================================
# 9. 主题系统测试
# ================================================================
section("9. 主题与样式系统")

try:
    from bioplot.core.theme_manager import ThemeManager
    
    tm = ThemeManager()
    
    # 测试1: 获取所有主题
    themes = tm.get_all_themes()
    assert len(themes) >= 6
    record_test("Theme", "主题列表加载", "PASS", f"共{len(themes)}个主题: {', '.join(themes[:3])}...")
    
    # 测试2: 获取默认主题
    default = tm.get_theme("default")
    assert default is not None
    assert "colors" in default
    record_test("Theme", "默认主题配置", "PASS", f"色板颜色数: {len(default['colors'])}")
    
    # 测试3: 期刊主题
    for journal in ["nature", "science", "cell"]:
        theme = tm.get_theme(journal)
        if theme:
            record_test("Theme", f"{journal.upper()}期刊主题", "PASS")
        else:
            record_test("Theme", f"{journal.upper()}期刊主题", "FAIL", "主题不存在")
    
    # 测试4: 色板获取
    palette = tm.get_palette("default")
    assert len(palette) >= 5
    record_test("Theme", "色板获取", "PASS", f"{len(palette)}种颜色")
    
except Exception as e:
    record_test("Theme", "主题系统测试", "FAIL", str(e))

# ================================================================
# 10. 组合图排版测试
# ================================================================
section("10. 组合图排版 (Layout Composer)")

try:
    from bioplot.plots.layout_composer import LayoutComposer
    
    composer = LayoutComposer()
    
    # 创建多个图表快照
    chart1 = BarChart(ChartConfig())
    fig1 = chart1.draw(data=gdata, error_type="SEM")
    
    chart2 = BoxPlot(ChartConfig())
    fig2 = chart2.draw(data=gdata, show_violin=True)
    
    chart3 = ScatterPlot(ChartConfig())
    fig3 = chart3.draw(x_data=x, y_data=y, show_regression=True)
    
    # 测试1: 添加快照
    composer.add_snapshot(fig1, "Bar Chart")
    composer.add_snapshot(fig2, "Box Plot")
    composer.add_snapshot(fig3, "Scatter Plot")
    assert len(composer.snapshots) == 3
    record_test("Layout", "添加图表快照", "PASS", f"快照数: {len(composer.snapshots)}")
    
    # 测试2: 自动网格布局
    fig_layout = composer.compose_grid(cols=2)
    assert fig_layout is not None
    record_test("Layout", "自动网格布局(2列)", "PASS")
    
    # 测试3: 快照命名
    names = [s.name for s in composer.snapshots]
    record_test("Layout", "快照命名管理", "PASS", f"名称: {names}")
    
    chart1.clear()
    chart2.clear()
    chart3.clear()
    
except Exception as e:
    record_test("Layout", "组合图测试", "FAIL", str(e))

# ================================================================
# 11. 数据管理测试
# ================================================================
section("11. 数据管理功能")

try:
    from bioplot.core.data_manager import DataManager
    
    dm = DataManager()
    
    # 测试1: 创建数据集
    df = pd.DataFrame({
        "Group": ["A"]*5 + ["B"]*5,
        "Value": [1,2,3,4,5,6,7,8,9,10]
    })
    ds_id = dm.create_dataset("test_data", df)
    assert ds_id is not None
    record_test("DataManager", "创建数据集", "PASS", f"ID: {ds_id}")
    
    # 测试2: 获取数据集
    dataset = dm.get_dataset(ds_id)
    assert dataset is not None
    assert len(dataset.data) == 10
    record_test("DataManager", "获取数据集", "PASS", f"行数: {len(dataset.data)}")
    
    # 测试3: 数据集列表
    datasets = dm.list_datasets()
    assert len(datasets) >= 1
    record_test("DataManager", "数据集列表", "PASS", f"共{len(datasets)}个数据集")
    
    # 测试4: 删除数据集
    dm.delete_dataset(ds_id)
    datasets_after = dm.list_datasets()
    record_test("DataManager", "删除数据集", "PASS")
    
except Exception as e:
    record_test("DataManager", "数据管理测试", "FAIL", str(e))

# ================================================================
# 12. CSV导入测试
# ================================================================
section("12. CSV数据导入")

try:
    # 读取测试CSV
    test_csv = os.path.join(os.path.dirname(__file__), "test_indicator.csv")
    if os.path.exists(test_csv):
        df = pd.read_csv(test_csv)
        record_test("Import", "CSV文件读取", "PASS", f"形状: {df.shape}, 列: {list(df.columns[:5])}...")
        
        # 测试列类型检测
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        text_cols = df.select_dtypes(include=['object']).columns.tolist()
        record_test("Import", "列类型自动检测", "PASS", 
                    f"数值列{len(numeric_cols)}个, 文本列{len(text_cols)}个")
    else:
        record_test("Import", "CSV文件读取", "SKIP", "测试文件不存在")
    
except Exception as e:
    record_test("Import", "CSV导入测试", "FAIL", str(e))

# ================================================================
# 测试总结
# ================================================================
section("测试总结")

total = passed + failed
print(f"\n总测试数: {total}")
print(f"通过: {passed} ✅")
print(f"失败: {failed} ❌")
print(f"通过率: {passed/total*100:.1f}%")

if errors:
    print(f"\n失败详情:")
    for err in errors:
        print(f"  - {err}")

print(f"\n测试完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

# 保存测试结果
output_file = os.path.join(os.path.dirname(__file__), "test_report.txt")
with open(output_file, "w", encoding="utf-8") as f:
    f.write("BioPlot 功能测试报告\n")
    f.write("="*60 + "\n\n")
    f.write(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    f.write(f"总测试数: {total}\n")
    f.write(f"通过: {passed}\n")
    f.write(f"失败: {failed}\n")
    f.write(f"通过率: {passed/total*100:.1f}%\n\n")
    
    f.write("详细结果:\n")
    f.write("-"*60 + "\n")
    for r in test_results:
        f.write(f"[{r['module']:12s}] {r['test_name']:30s} {r['status']:4s} {r['details']}\n")
    
    if errors:
        f.write("\n失败详情:\n")
        f.write("-"*60 + "\n")
        for err in errors:
            f.write(f"  - {err}\n")

print(f"\n测试报告已保存至: {output_file}")
