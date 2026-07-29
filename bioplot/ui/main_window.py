"""
BioPlot 主窗口 —— 生物医学数据可视化平台
对标 GraphPad Prism 的工作区布局
"""

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QDockWidget, QMenuBar, QMenu, 
    QToolBar, QFileDialog, QMessageBox, QStatusBar,
    QTabWidget, QListWidget, QListWidgetItem,
    QInputDialog, QLabel, QSizePolicy, QScrollArea,
    QGroupBox, QComboBox, QCheckBox, QPushButton,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction

from bioplot.core import DataManager, ColumnTable, ThemeManager
from bioplot.plots import (
    BarChart, ScatterPlot, BoxPlot, LineChart, DoseResponse,
    ChartConfig, GroupedData, LayoutSnapshot,
)
from bioplot.stats import StatsResult
from bioplot.ui.chart_canvas import ChartPanel
from bioplot.ui.chart_config_panel import ChartConfigPanel
from bioplot.ui.data_table_widget import DataTableWidget
from bioplot.ui.stats_dialog import StatsDialog
from bioplot.ui.stats_result_panel import StatsResultPanel
from bioplot.ui.layout_panel import LayoutPanel
from bioplot.ui.theme import apply_theme

import numpy as np


class MainWindow(QMainWindow):
    """
    BioPlot 主窗口

    布局：
    ┌───────────┬───────────────────┬────────────┐
    │  工具栏    │                   │  图表配置   │
    ├───────────┤    图表画布        │  面板       │
    │  数据表    │                   │  (可停靠)   │
    │  (可停靠)  │                   │            │
    ├───────────┴───────────────────┴────────────┤
    │              状态栏                         │
    └─────────────────────────────────────────────┘
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("BioPlot — 科研绘图平台")
        self.resize(1280, 800)

        # ---- 核心管理器 ----
        self.data_manager = DataManager()
        self.theme_manager = ThemeManager()  # 主题管理器
        self._current_chart: BarChart | None = None
        self._error_type = "SEM"
        self._show_points = True
        self._current_chart_type = "bar"
        self._stats_result: StatsResult | None = None  # 最近一次统计分析结果
        self._sig_label_mode: str = "stars"  # 显著性标注样式
        self._current_gdata: GroupedData | None = None  # 当前图表的 GroupedData
        self._snapshots: list = []  # 组合图快照列表
        self._use_groupby = False  # 按列分组模式开关（在 _refresh_chart 中动态设置）

        # ---- 防抖定时器（P0-2）----
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(300)
        self._debounce_timer.timeout.connect(self._do_refresh_chart)

        # ---- 图表配置缓存（P1-3）----
        self._chart_config_cache: dict[str, dict] = {}

        # ---- 自动保存（P1-8）----
        self._auto_save_timer = QTimer(self)
        self._auto_save_timer.setInterval(300000)  # 5 分钟
        self._auto_save_timer.timeout.connect(self._auto_save)
        self._auto_save_timer.start()

        # ---- 未保存更改标记（P1-8）----
        self._has_unsaved_changes = False

        # ---- 构建 UI ----
        self._create_menu_bar()
        self._create_toolbar()
        self._create_central_area()
        self._create_status_bar()
        self._create_dock_widgets()

        # ---- 信号连接 ----
        self._connect_signals()

        # ---- 默认数据 ----
        self._create_demo_data()

        # ---- 图表右键菜单 ----
        self._setup_chart_context_menu()

    # ========================================
    # 菜单栏
    # ========================================

    def _create_menu_bar(self):
        menubar = self.menuBar()

        # ---- 文件菜单 ----
        file_menu = menubar.addMenu("文件(&F)")

        act_new_project = QAction("新建项目", self)
        act_new_project.triggered.connect(self._on_new_project)
        file_menu.addAction(act_new_project)

        act_open = QAction("打开项目...", self)
        act_open.triggered.connect(self._on_open_project)
        file_menu.addAction(act_open)

        act_save = QAction("保存项目", self)
        act_save.triggered.connect(self._on_save_project)
        file_menu.addAction(act_save)

        file_menu.addSeparator()

        act_import_csv = QAction("导入 CSV/Excel...", self)
        act_import_csv.triggered.connect(self._on_import_file)
        file_menu.addAction(act_import_csv)

        file_menu.addSeparator()

        act_export_chart = QAction("导出图表...", self)
        act_export_chart.triggered.connect(self._on_export_chart)
        file_menu.addAction(act_export_chart)

        act_export_data = QAction("导出数据...", self)
        act_export_data.triggered.connect(self._on_export_data)
        file_menu.addAction(act_export_data)

        file_menu.addSeparator()

        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        # ---- 编辑菜单 ----
        edit_menu = menubar.addMenu("编辑(&E)")

        act_add_replicate = QAction("添加重复行", self)
        act_add_replicate.triggered.connect(self._on_add_replicate)
        edit_menu.addAction(act_add_replicate)

        act_remove_replicate = QAction("删除最后一行", self)
        act_remove_replicate.triggered.connect(self._on_remove_replicate)
        edit_menu.addAction(act_remove_replicate)

        edit_menu.addSeparator()

        act_add_group = QAction("添加分组列", self)
        act_add_group.triggered.connect(self._on_add_group)
        edit_menu.addAction(act_add_group)

        act_remove_group = QAction("删除最后一列", self)
        act_remove_group.triggered.connect(self._on_remove_group)
        edit_menu.addAction(act_remove_group)

        # ---- 分析菜单 ----
        analysis_menu = menubar.addMenu("分析(&A)")

        act_stats = QAction("统计分析...", self)
        act_stats.triggered.connect(self._on_analyze)
        analysis_menu.addAction(act_stats)

        act_layout = QAction("组合图排版...", self)
        act_layout.triggered.connect(self._on_layout_composer)
        analysis_menu.addAction(act_layout)

        analysis_menu.addSeparator()

        act_apply_sig = QAction("应用显著性标注到图表", self)
        act_apply_sig.triggered.connect(self._apply_stats_to_chart)
        analysis_menu.addAction(act_apply_sig)

        analysis_menu.addSeparator()

        # ---- 数据变换子菜单 ----
        transform_menu = analysis_menu.addMenu("数据变换")
        act_log2 = QAction("Log2 变换", self)
        act_log2.triggered.connect(lambda: self._apply_transform("log2"))
        transform_menu.addAction(act_log2)
        act_zscore = QAction("Z-Score 标准化", self)
        act_zscore.triggered.connect(lambda: self._apply_transform("zscore"))
        transform_menu.addAction(act_zscore)
        act_pct = QAction("% of Control", self)
        act_pct.triggered.connect(lambda: self._apply_transform("pct_control"))
        transform_menu.addAction(act_pct)
        act_minmax = QAction("Min-Max 归一化", self)
        act_minmax.triggered.connect(lambda: self._apply_transform("minmax"))
        transform_menu.addAction(act_minmax)

        # ---- 帮助菜单 ----
        help_menu = menubar.addMenu("帮助(&H)")
        act_about = QAction("关于 BioPlot", self)
        act_about.triggered.connect(self._on_about)
        help_menu.addAction(act_about)

    # ========================================
    # 工具栏
    # ========================================

    def _create_toolbar(self):
        toolbar = QToolBar("主工具栏")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        toolbar.addAction(" 新建表 ").triggered.connect(self._on_new_table)
        toolbar.addAction(" 导入 ").triggered.connect(self._on_import_file)
        toolbar.addAction(" 刷新图表 ").triggered.connect(self._do_refresh_chart)
        toolbar.addSeparator()
        toolbar.addAction(" 统计分析 ").triggered.connect(self._on_analyze)
        toolbar.addAction(" 组合图 ").triggered.connect(self._on_layout_composer)
        toolbar.addAction(" 发送到组合图 ").triggered.connect(self._on_send_to_layout)
        toolbar.addAction(" 导出图表 ").triggered.connect(self._on_export_chart)

    # ========================================
    # 中央区域：图表画布
    # ========================================

    def _create_central_area(self):
        """中央区域 = 图表面板"""
        self.chart_panel = ChartPanel(self)
        self.setCentralWidget(self.chart_panel)

    # ========================================
    # 可停靠面板
    # ========================================

    def _create_dock_widgets(self):
        # ---- 左侧：数据表面板 ----
        self.data_dock = QDockWidget("数据表", self)
        self.data_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable |
            QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )

        # 数据区 = 表格列表 + 分组控件 + 当前数据表
        data_container = QWidget()
        data_layout = QVBoxLayout(data_container)
        data_layout.setContentsMargins(4, 4, 4, 4)

        # 表格列表（切换不同数据表）
        self.table_list = QListWidget()
        self.table_list.setMaximumHeight(60)
        self.table_list.currentRowChanged.connect(self._on_table_switched)
        data_layout.addWidget(QLabel("项目数据表:"))
        data_layout.addWidget(self.table_list)

        # ---- 按列分组控件 ----
        gb_group = QGroupBox("按列分组")
        gb_layout = QVBoxLayout(gb_group)

        self.chk_groupby = QCheckBox("启用按列分组（长格式数据 → 自动聚合）")
        self.chk_groupby.toggled.connect(self._on_groupby_toggled)
        gb_layout.addWidget(self.chk_groupby)

        h1 = QHBoxLayout()
        h1.addWidget(QLabel("分组列:"))
        self.cmb_group_col = QComboBox()
        self.cmb_group_col.currentIndexChanged.connect(self._on_groupby_config_changed)
        h1.addWidget(self.cmb_group_col)
        gb_layout.addLayout(h1)

        # 数值列（动态添加/删除）
        gb_layout.addWidget(QLabel("数值列（可增删）:"))
        self._value_cols_layout = QVBoxLayout()
        self._value_cbs: list[QComboBox] = []
        gb_layout.addLayout(self._value_cols_layout)

        # + / - 按钮行
        btn_row = QHBoxLayout()
        btn_add = QPushButton("+ 添加数值列")
        btn_add.clicked.connect(self._on_add_value_col)
        btn_rm = QPushButton("- 移除数值列")
        btn_rm.clicked.connect(self._on_remove_value_col)
        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_rm)
        btn_row.addStretch()
        gb_layout.addLayout(btn_row)

        # 默认添加 1 列
        self._add_value_col_row()

        data_layout.addWidget(gb_group)

        # 数据表格
        self.data_table = DataTableWidget()
        self.data_table.data_changed.connect(self._on_data_changed)
        data_layout.addWidget(self.data_table)

        # 提示标签
        hint = QLabel("提示：双击单元格编辑数据，Tab 键横向导航")
        hint.setObjectName("hint")
        data_layout.addWidget(hint)

        self.data_dock.setWidget(data_container)
        self.addDockWidget(
            Qt.DockWidgetArea.LeftDockWidgetArea, self.data_dock
        )

        # ---- 右侧：图表配置面板 + 统计结果面板 ----
        self.config_dock = QDockWidget("配置 & 分析", self)
        self.config_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable |
            QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )

        # 用 QScrollArea 包裹，防止内容超出
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._right_container = QWidget()
        right_layout = QVBoxLayout(self._right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(4)

        self.config_panel = ChartConfigPanel()
        # 用 ThemeManager 的主题列表填充风格预设下拉框
        self.config_panel.style_panel.populate_themes(self.theme_manager.theme_names, "BioPlot 默认")
        right_layout.addWidget(self.config_panel)

        # 分割线
        sep = QLabel()
        sep.setFixedHeight(2)
        sep.setStyleSheet("background-color: #BDC3C7; margin: 4px 0;")
        right_layout.addWidget(sep)

        self.stats_panel = StatsResultPanel()
        right_layout.addWidget(self.stats_panel)
        right_layout.addStretch()

        scroll.setWidget(self._right_container)
        self.config_dock.setWidget(scroll)
        self.addDockWidget(
            Qt.DockWidgetArea.RightDockWidgetArea, self.config_dock
        )

    # ========================================
    # 状态栏
    # ========================================

    def _create_status_bar(self):
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self._lbl_table_info = QLabel("就绪")
        self.status_bar.addWidget(self._lbl_table_info)

    # ========================================
    # 信号连接
    # ========================================

    def _connect_signals(self):
        # 配置面板（图表类型/数据显示）→ 主窗口
        self.config_panel.chart_type_changed.connect(self._on_chart_type_changed)
        self.config_panel.error_type_changed.connect(self._on_error_type_changed)
        self.config_panel.show_points_changed.connect(self._on_show_points_changed)
        self.config_panel.regression_changed.connect(self._on_regression_changed)
        self.config_panel.violin_changed.connect(self._on_violin_changed)
        self.config_panel.sig_label_mode_changed.connect(self._on_sig_style_changed)
        self.config_panel.config_changed.connect(self._on_config_changed)

        # 风格面板 → 主窗口
        sp = self.config_panel.style_panel
        sp.theme_changed.connect(self._on_theme_changed)
        sp.import_theme_clicked.connect(self._on_import_theme)
        sp.palette_changed.connect(self._on_palette_changed)
        sp.style_changed.connect(self._refresh_style)  # 通用风格参数变更

        # 图表专属面板 → 主窗口（直连，跳过中间转发）
        cp = self.config_panel.chart_panels
        cp.style_changed.connect(self._refresh_chart)

        # 数据管理器 → 主窗口
        self.data_manager.data_changed.connect(self._refresh_chart)
        self.data_manager.table_list_changed.connect(self._refresh_table_list)
        self.data_manager.active_table_changed.connect(
            lambda name: self._update_status(f"活动表: {name}")
        )

    # ========================================
    # 数据操作
    # ========================================

    def _create_demo_data(self):
        """创建示例数据（演示用）"""
        # 表1: 两组对比
        t1 = ColumnTable.from_default(
            name="Example 1",
            groups=("Control", "Treatment"),
            replicates=5,
        )
        demo_data = {
            "Control": [1.2, 1.5, 1.1, 1.8, 1.3],
            "Treatment": [2.3, 2.8, 2.1, 3.0, 2.5],
        }
        t1.df = __import__('pandas').DataFrame(demo_data)

        # 表2: 三组对比（空白演示表）
        t2 = ColumnTable.from_default(
            name="Example 2",
            groups=("Group A", "Group B", "Group C"),
            replicates=5,
        )

        self.data_manager._tables = [t1, t2]
        self.data_manager._active_index = 0

        self._refresh_table_list()
        self._load_active_table()
        self._do_refresh_chart()  # 首次启动立即绘制图表

    def _load_active_table(self):
        """将当前活动表数据加载到表格控件中"""
        table = self.data_manager.active_table
        if table is None:
            return
        self.data_table.load_table(table.df)
        self._update_status(
            f"活动表: {table.name} | {table.n_groups} 组 × {table.n_replicates} 重复"
        )
        # 更新按列分组下拉框（列出所有列名）
        cols = list(table.df.columns)
        self.cmb_group_col.blockSignals(True)
        self.cmb_group_col.clear()
        self.cmb_group_col.addItems(cols)
        self.cmb_group_col.blockSignals(False)
        for cb in self._value_cbs:
            cb.blockSignals(True)
            cur = cb.currentText()
            cb.clear()
            cb.addItems(cols)
            # 默认选中第一个数值列（避免文本列被误当数值列）
            if cur in cols:
                cb.setCurrentText(cur)
            else:
                # 尝试找第一个非文本列
                for c in cols:
                    col_data = table.get_column_data(c)
                    if len(col_data) > 0 and col_data.dtype.kind in ('f', 'i', 'u'):
                        cb.setCurrentText(c)
                        break
            cb.blockSignals(False)

    def _sync_table_to_model(self):
        """将表格控件数据同步回数据模型"""
        table = self.data_manager.active_table
        if table is None:
            return
        df = self.data_table.get_dataframe()
        table.df = df
        table.group_names = list(df.columns)

    # ---- 事件处理 ----

    def _on_data_changed(self):
        """表格数据变化 → 同步模型 → 刷新图表"""
        self._sync_table_to_model()
        self._has_unsaved_changes = True
        self._refresh_chart()
        self._update_status("数据已更新")

    def _on_table_switched(self, index: int):
        if index >= 0:
            self.data_manager.set_active_table(index)
            self._load_active_table()
            self._refresh_chart()

    def _on_new_table(self):
        name, ok = QInputDialog.getText(self, "新建数据表", "表名:")
        if ok and name:
            self.data_manager.add_table(name=name)
            self._load_active_table()

    def _on_add_replicate(self):
        self._sync_table_to_model()
        table = self.data_manager.active_table
        if table:
            table.set_replicates(table.n_replicates + 1)
            self._load_active_table()

    def _on_remove_replicate(self):
        self._sync_table_to_model()
        table = self.data_manager.active_table
        if table and table.n_replicates > 0:
            table.set_replicates(table.n_replicates - 1)
            self._load_active_table()

    def _on_add_group(self):
        self._sync_table_to_model()
        table = self.data_manager.active_table
        if table:
            name, ok = QInputDialog.getText(self, "添加分组", "分组名:")
            if ok and name:
                table.add_group(name)
                self._load_active_table()

    def _on_remove_group(self):
        self._sync_table_to_model()
        table = self.data_manager.active_table
        if table and table.n_groups > 1:
            table.remove_group(table.group_names[-1])
            self._load_active_table()

    # ---- 按列分组 ----

    def _add_value_col_row(self):
        """添加一个数值列下拉框行"""
        idx = len(self._value_cbs) + 1
        row = QHBoxLayout()
        row.addWidget(QLabel(f"数值列 {idx}:"))
        cb = QComboBox()
        cb.currentIndexChanged.connect(self._on_groupby_config_changed)
        # 填充当前表的列名
        table = self.data_manager.active_table
        if table:
            cols = list(table.df.columns)
            cb.addItems(cols)
        row.addWidget(cb)
        row.addStretch()
        self._value_cbs.append(cb)
        self._value_cols_layout.addLayout(row)

    def _on_add_value_col(self):
        self._add_value_col_row()
        self._refresh_chart()

    def _on_remove_value_col(self):
        if len(self._value_cbs) <= 1:
            return  # 至少保留 1 列
        # 移除最后一个数值列
        cb = self._value_cbs.pop()
        # 找到包含该 cb 的布局行并移除
        count = self._value_cols_layout.count()
        if count > 0:
            item = self._value_cols_layout.takeAt(count - 1)
            if item.layout():
                layout = item.layout()
                while layout.count():
                    child = layout.takeAt(0)
                    if child.widget():
                        child.widget().deleteLater()
        cb.deleteLater()
        self._refresh_chart()

    def _on_groupby_toggled(self, checked: bool):
        """启用/禁用按列分组"""
        self.cmb_group_col.setEnabled(checked)
        for cb in self._value_cbs:
            cb.setEnabled(checked)
        # 仅在 combo 就绪且有有效分组/数值列时才刷新
        if (checked and self.cmb_group_col.currentText() and
            any(cb.currentText() for cb in self._value_cbs)):
            self._refresh_chart()

    def _on_groupby_config_changed(self, *_):
        """分组列或数值列变化 → 刷新"""
        if self.chk_groupby.isChecked():
            self._refresh_chart()

    def _get_grouped_data(self, df):
        """
        将长格式 DataFrame 按分组列聚合成宽格式

        返回: (data, names, val_labels)
        - data[i][j] = np.ndarray — 第 i 组第 j 个数值列的值
        - names = 分组名列表
        - val_labels = 数值列名列表
        """
        group_col = self.cmb_group_col.currentText()
        val_cols = [cb.currentText() for cb in self._value_cbs if cb.currentText()]
        if not group_col or not val_cols or group_col not in df.columns:
            return [], [], []

        # 过滤掉非数值列（防止文本列被当作值列导致 float 转换失败）
        numeric_val_cols = []
        for vc in val_cols:
            if vc in df.columns:
                try:
                    df[vc].astype(float)
                    numeric_val_cols.append(vc)
                except (ValueError, TypeError):
                    pass
        if not numeric_val_cols:
            return [], [], []

        grouped = df.groupby(group_col)
        names = list(grouped.groups.keys())
        data = []
        for g in names:
            gdf = grouped.get_group(g)
            group_vals = []
            for vc in numeric_val_cols:
                group_vals.append(gdf[vc].dropna().values)
            data.append(group_vals)

        return data, names, numeric_val_cols

    def _get_grouped_xy(self, df):
        """
        从长格式 DataFrame 提取 X, Y 列（用于 scatter/dose-response）
        返回: (x_data, y_data) 或 (None, None)
        """
        val_cols = [cb.currentText() for cb in self._value_cbs if cb.currentText()]
        if len(val_cols) >= 2:
            v1, v2 = val_cols[0], val_cols[1]
        elif len(val_cols) == 1:
            v1, v2 = val_cols[0], None
        else:
            return None, None

        if v1 not in df.columns:
            return None, None
        x = df[v1].dropna().values

        if v2 and v2 in df.columns:
            y = df[v2].dropna().values
        else:
            y = x
            x = np.arange(len(y))

        return x, y

    def _on_chart_type_changed(self, chart_id: str):
        # 切换前保存当前配置到缓存
        self._chart_config_cache[self._current_chart_type] = {
            'error_type': self._error_type,
            'show_points': self._show_points,
        }
        self._current_chart_type = chart_id
        # 切换后从缓存恢复（如果存在）
        cached = self._chart_config_cache.get(chart_id)
        if cached:
            self._error_type = cached['error_type']
            self._show_points = cached['show_points']
            # 同步 UI（阻断信号避免重复刷新）
            self.config_panel.cmb_error.blockSignals(True)
            err_map = {'SEM': 0, 'SD': 1, 'CI95': 2}
            self.config_panel.cmb_error.setCurrentIndex(err_map.get(self._error_type, 0))
            self.config_panel.cmb_error.blockSignals(False)
            self.config_panel.chk_points.blockSignals(True)
            self.config_panel.chk_points.setChecked(self._show_points)
            self.config_panel.chk_points.blockSignals(False)
        self._refresh_chart()

    def _on_error_type_changed(self, error_type: str):
        self._error_type = error_type
        self._refresh_chart()

    def _on_show_points_changed(self, checked: bool):
        self._show_points = checked
        self._refresh_chart()

    def _on_regression_changed(self, checked: bool):
        """回归线显示切换 → 刷新图表"""
        self._refresh_chart()

    def _on_violin_changed(self, checked: bool):
        """Violin 图显示切换 → 刷新图表"""
        self._refresh_chart()

    def _on_sig_style_changed(self, mode: str):
        """
        显著性标注样式切换
        mode: "stars" / "pvalue" / "both"
        """
        self._sig_label_mode = mode
        # 如果已有统计结果，重新应用标注
        if self._stats_result is not None:
            self._apply_stats_to_chart()

    def _on_config_changed(self, config: ChartConfig):
        """配置面板"立即刷新"按钮触发 → 强制立即绑图"""
        self._do_refresh_chart()

    def _auto_fill_axis_labels(self, config, gdata: GroupedData):
        """根据数据和图表类型自动填充轴标签
        
        规则：Y轴标签跟随数值列名自动更新，除非用户手动输入了自定义标签。
        """
        cp = self.config_panel
        ct = self._current_chart_type

        if self._use_groupby and gdata.series_labels:
            vl = gdata.series_labels
            if ct in ("scatter", "dose_response") and len(vl) >= 2:
                if not cp.x_label_input.currentText().strip() or cp.x_label_input.currentText() == "X":
                    cp.x_label_input.setCurrentText(vl[0])
                if not cp.y_label_input.currentText().strip() or cp.y_label_input.currentText() == "Value":
                    cp.y_label_input.setCurrentText(vl[1])
            else:
                group_name = self.cmb_group_col.currentText()
                if group_name and (not cp.x_label_input.currentText().strip() or cp.x_label_input.currentText() == "X"):
                    cp.x_label_input.setCurrentText(group_name)
                # Y轴：默认/空/匹配数据表中任意列名 → 自动更新为当前数值列名
                if len(vl) >= 1:
                    current_y = cp.y_label_input.currentText().strip()
                    df_cols = list(gdata.series_labels)
                    if hasattr(self, '_groupby_df') and self._groupby_df is not None:
                        df_cols = list(self._groupby_df.columns)
                    if not current_y or current_y == "Value" or current_y in df_cols:
                        cp.y_label_input.setCurrentText(vl[0])
        else:
            # 宽格式
            cats = gdata.categories
            if len(cats) >= 1 and (not cp.x_label_input.currentText().strip() or cp.x_label_input.currentText() == "X"):
                cp.x_label_input.setCurrentText("Group")
            if len(cats) >= 1 and (not cp.y_label_input.currentText().strip() or cp.y_label_input.currentText() == "Value"):
                cp.y_label_input.setCurrentText(cats[0] if len(cats) == 1 else "Value")

        # 同步到 config
        config.x_label = cp.x_label_input.currentText()
        config.y_label = cp.y_label_input.currentText()

    # ========================================
    # 主题

    def _on_theme_changed(self, theme_name: str):
        """切换预设主题（统一入口：ThemeManager 主题 + "自定义"）"""
        sp = self.config_panel.style_panel
        # "自定义"特殊处理：只应用色板，不改变视觉样式
        if theme_name == "自定义":
            from bioplot.core import PALETTES
            colors = PALETTES.get("自定义", sp._color_palette)
            sp.set_theme_palette(colors)
            self._refresh_chart()
            self._update_status("风格: 自定义配色")
            return

        # 从 ThemeManager 获取主题
        theme = self.theme_manager.apply(theme_name)
        if theme is None:
            return
        self._apply_theme_to_chart(theme)

    def _on_import_theme(self):
        """导入外部主题文件"""
        path, _ = QFileDialog.getOpenFileName(
            self, "导入主题", "", "BioPlot 主题 (*.bioplot *.json);;所有文件 (*)"
        )
        if path:
            theme = self.theme_manager.load_from_file(path)
            if theme:
                self._apply_theme_to_chart(theme)
                # 刷新下拉框（可能有新增项）
                sp = self.config_panel.style_panel
                sp.populate_themes(self.theme_manager.theme_names, theme.name)
                self._update_status(f"风格已导入: {theme.name}")
            else:
                QMessageBox.warning(self, "错误", "主题文件格式不正确")

    def _on_palette_changed(self, colors: list):
        """色块自定义颜色 → 注册"自定义"主题 → 刷新图表"""
        from bioplot.core.theme_manager import Theme
        custom_theme = Theme.from_palette("自定义", colors, "用户自定义配色")
        self.theme_manager.add_theme(custom_theme)
        self._refresh_chart()

    def _apply_theme_to_chart(self, theme):
        """将主题应用到当前图表（UI + rcParams 全量同步）"""
        sp = self.config_panel.style_panel
        # 1. 同步 UI 控件（信号被 block 避免重复触发）
        sp.blockSignals(True)
        sp.apply_theme(theme)
        sp.blockSignals(False)
        # 2. 同步 matplotlib rcParams
        self._apply_theme_params(theme)
        # 3. 更新主题下拉框
        sp.cmb_theme.blockSignals(True)
        idx = sp.cmb_theme.findText(theme.name)
        if idx >= 0:
            sp.cmb_theme.setCurrentText(theme.name)
        sp.cmb_theme.blockSignals(False)
        # 4. 刷新图表
        self._refresh_chart()
        self._update_status(f"风格: {theme.name}")

    # ========================================
    # 图表刷新
    # ========================================

    def _refresh_chart(self):
        """
        启动防抖定时器 —— 300ms 内多次参数变更只刷新一次
        工具栏"刷新图表"按钮直接调用 _do_refresh_chart 强制立即刷新
        """
        self._debounce_timer.start()

    def _do_refresh_chart(self):
        """
        核心刷新方法 —— 在 Canvas 的已有 Figure 上重绘图表
        不复用新的 Figure，确保工具栏缩放/平移功能正常
        """
        # 先同步表格控件中的编辑到数据模型
        self._sync_table_to_model()

        table = self.data_manager.active_table
        if table is None or table.is_empty:
            return

        # ---- 数据获取：统一构建 GroupedData（公共聚合层）----
        df = table.df  # 原始 DataFrame
        self._use_groupby = self.chk_groupby.isChecked()

        if self._use_groupby:
            # 长格式 → groupby 聚合 → GroupedData
            self._groupby_df = df  # 存实例变量供 _create_chart 的 scatter/dose 使用
            grouped_data, valid_names, self._val_labels = self._get_grouped_data(df)
            if len(grouped_data) == 0:
                return
            gdata = GroupedData.from_groupby(valid_names, self._val_labels, grouped_data)
        else:
            # 宽格式 → 每列一组 → GroupedData（单系列，仅数值列）
            all_data = table.get_all_data()
            all_names = table.group_names
            # 过滤掉非数值列（文本分组列会导致 np.isnan 报错）
            valid_indices = [
                i for i, d in enumerate(all_data)
                if len(d) > 0 and d.dtype.kind in ('f', 'i', 'u')
            ]
            valid_data = [all_data[i] for i in valid_indices]
            valid_names = [all_names[i] for i in valid_indices]
            gdata = GroupedData.from_wide_format(valid_data, valid_names)

        if gdata.is_empty:
            return

        # 存储当前 GroupedData（统计分析模块会用到）
        self._current_gdata = gdata

        # 色块数量 = max(类别数, 系列数)，确保调色板够用
        self.config_panel.style_panel.update_swatch_count(
            max(gdata.n_categories, gdata.n_series)
        )

        # 从风格面板和图表专属面板构建配置
        sp = self.config_panel.style_panel
        cp = self.config_panel.chart_panels
        config = ChartConfig()  # 初始默认值
        sp.apply_to_config(config)     # 通用参数
        cp.apply_to(config)            # 图表专属参数
        config.title = self.config_panel.title_input.text().strip()  # 图表标题
        config.y_label = self.config_panel.y_label_input.currentText()
        config.x_label = self.config_panel.x_label_input.currentText()

        # 自动填充轴标签（从列名推断）
        self._auto_fill_axis_labels(config, gdata)

        # ---- 关键：复用 Canvas 的 Figure，不替换 ----
        canvas = self.chart_panel.canvas
        canvas_fig = canvas.figure

        # 更新 Figure 尺寸
        canvas_fig.set_size_inches(config.figure_width, config.figure_height)
        canvas_fig.set_facecolor(config.figure_facecolor)
        # 清空旧内容，创建新 Axes
        canvas_fig.clear()
        ax = canvas_fig.add_subplot(111)

        # 生成图表（传入 GroupedData，各图表自主渲染）
        chart = self._create_chart(config, gdata, table)
        if chart:
            self._current_chart = chart

        # 动态计算图表边距（根据轴标签长度）
        x_label = config.x_label or ""
        y_label = config.y_label or ""
        # X 轴标签 → bottom 边距
        x_len = len(x_label)
        if x_len <= 5:
            bottom_margin = 0.12
        elif x_len <= 12:
            bottom_margin = 0.18
        else:
            bottom_margin = 0.25
        # Y 轴标签 → left 边距
        y_len = len(y_label)
        if y_len <= 4:
            left_margin = 0.12
        elif y_len <= 10:
            left_margin = 0.16
        else:
            left_margin = 0.22
        # top 边距：spine_top_visible 时增加
        top_margin = 0.92 if config.spine_top_visible else 0.90
        canvas_fig.subplots_adjust(
            left=left_margin, right=0.95,
            bottom=bottom_margin, top=top_margin,
        )
        canvas.draw_idle()

    # ========================================
    # 风格刷新（style_panel 参数变更时）
    # ========================================

    def _refresh_style(self):
        """风格参数面板任意控件变更 → 应用参数 + 刷新图表"""
        sp = self.config_panel.style_panel
        theme = sp.build_theme()
        self._apply_theme_params(theme)
        self._refresh_chart()

    def _apply_theme_params(self, theme):
        """仅应用 rcParams + Figure 尺寸（不刷新色块 UI 避免循环）"""
        import matplotlib.pyplot as plt
        plt.rcParams.update({
            "font.family": theme.font_family,
            "font.size": theme.font_size,
            "axes.titlesize": theme.title_size,
            "axes.labelsize": theme.label_size,
            "axes.facecolor": theme.axes_facecolor,
            "axes.edgecolor": theme.axes_edgecolor,
            "axes.spines.left": True,
            "axes.spines.bottom": True,
            "axes.spines.top": theme.spine_top_visible,
            "axes.spines.right": theme.spine_right_visible,
            "figure.facecolor": theme.figure_facecolor,
            "figure.dpi": theme.dpi,
            "lines.linewidth": theme.line_width,
            "xtick.direction": theme.tick_direction,
            "ytick.direction": theme.tick_direction,
            "xtick.major.size": theme.tick_length,
            "ytick.major.size": theme.tick_length,
            "grid.linestyle": theme.grid_linestyle,
            "grid.alpha": theme.grid_alpha,
        })

    # ========================================
    # 统计分析
    # ========================================

    def _on_analyze(self):
        """打开统计分析对话框"""
        dlg = StatsDialog(
            self.data_manager, self,
            use_groupby=self._use_groupby,
            gdata=self._current_gdata,
        )
        if dlg.exec() == StatsDialog.DialogCode.Accepted and dlg.stats_result:
            self._stats_result = dlg.stats_result
            self.stats_panel.set_result(dlg.stats_result)
            self._apply_stats_to_chart()
            self._update_status(f"分析完成: {dlg.stats_result.significance}")
        else:
            self.stats_panel.clear()
            self._stats_result = None

    def _apply_stats_to_chart(self):
        """
        将统计分析结果应用到当前图表（叠加显著性标注）
        不在当前图表上重新刷新，防止 gdata 重建导致组名与统计结果不匹配
        """
        if self._stats_result is None or self._current_chart is None:
            return

        gdata = self._current_gdata
        if gdata is None:
            return

        # 从 GroupedData 获取类别名（= X 轴索引对应的名称）
        valid_names = gdata.categories
        result = self._stats_result

        # 根据统计类型生成显著性标注
        if "t-test" in result.method.lower():
            # t 检验：始终显示标注（含 "ns"）
            if len(valid_names) >= 2:
                self._current_chart.add_significance(
                    group_pairs=[(0, 1)],
                    p_values=[result.p_value],
                    label_mode=self._sig_label_mode,
                )

        elif "anova" in result.method.lower() and result.post_hoc:
            # ANOVA：始终显示所有配对比较（含 "ns"）
            pairs = []
            p_values = []
            for ph in result.post_hoc:
                try:
                    i1 = valid_names.index(ph["group1"])
                    i2 = valid_names.index(ph["group2"])
                    pairs.append((i1, i2))
                    p_values.append(ph["p_value"])
                except ValueError:
                    pass

            if pairs:
                self._current_chart.add_significance(
                    group_pairs=pairs,
                    p_values=p_values,
                    label_mode=self._sig_label_mode,
                )

        # 刷新画布以显示标注
        if self._current_chart.fig:
            self._current_chart.fig.canvas.draw_idle()

    def _apply_transform(self, transform_type: str):
        """
        对当前活动表的数值列执行数据变换 (P2-2)
        """
        self._sync_table_to_model()
        table = self.data_manager.active_table
        if table is None or table.is_empty:
            QMessageBox.information(self, "提示", "无数据可变换")
            return

        from bioplot.core.transforms import (
            log2_transform, zscore_transform, percent_of_control, min_max_normalize,
        )
        import numpy as np

        transform_map = {
            "log2": ("Log2 变换", log2_transform),
            "zscore": ("Z-Score 标准化", zscore_transform),
            "pct_control": ("% of Control", percent_of_control),
            "minmax": ("Min-Max 归一化", min_max_normalize),
        }
        label, func = transform_map.get(transform_type, ("", None))
        if func is None:
            return

        # 对每个数值列执行变换
        numeric_cols = table.df.select_dtypes(include=[np.number]).columns
        if len(numeric_cols) == 0:
            QMessageBox.warning(self, "警告", "无数值列可变换")
            return

        transformed = False
        for col in numeric_cols:
            values = table.df[col].dropna().values
            if len(values) > 0:
                try:
                    if transform_type == "pct_control":
                        table.df[col] = func(values, control_value=values[0])
                    else:
                        table.df[col] = func(values)
                    transformed = True
                except Exception as e:
                    QMessageBox.warning(self, "变换失败", f"列 {col}: {e}")
                    return

        if transformed:
            self._load_active_table()
            self._refresh_chart()
            self._update_status(f"数据变换完成: {label}")
            self._has_unsaved_changes = True

    # ========================================
    # 图表工厂
    # ========================================

    def _create_chart(self, config: ChartConfig,
                      gdata: GroupedData, table):
        """
        根据当前图表类型创建并绑图（接收统一的 GroupedData）

        Returns:
        --------
        BaseChart 实例 或 None
        """
        canvas = self.chart_panel.canvas
        canvas_fig = canvas.figure
        canv_ax = canvas_fig.gca() if canvas_fig.axes else canvas_fig.add_subplot(111)

        ct = self._current_chart_type

        # ---- 柱状图 ----
        if ct == "bar":
            chart = BarChart(config)
            chart.set_figure(canvas_fig, canv_ax)
            chart.do_draw(data=gdata, error_type=self._error_type,
                         show_points=self._show_points)
            return chart

        # ---- 散点图 ----
        elif ct == "scatter":
            if self._use_groupby:
                n_vals = len([cb for cb in self._value_cbs if cb.currentText()])
                if n_vals < 2:
                    self._update_status("散点图需要至少 2 个数值列（X 和 Y）")
                    return None
                x_data, y_data = self._get_grouped_xy(self._groupby_df)
                if x_data is None or y_data is None or len(x_data) < 2:
                    self._update_status("散点图数据不足")
                    return None
            else:
                all_data = table.get_all_data()
                valid_indices = [i for i, d in enumerate(all_data) if len(d) > 0]
                valid_data = [all_data[i] for i in valid_indices]
                if len(valid_data) < 2:
                    return None
                x_data, y_data = valid_data[0], valid_data[1]
            chart = ScatterPlot(config)
            chart.set_figure(canvas_fig, canv_ax)
            sp = self.config_panel.chart_panels.regression_panel
            show_reg = sp.chk_regression.isChecked() if sp else True
            chart.do_draw(x_data=x_data, y_data=y_data,
                         show_regression=show_reg, show_ci=show_reg)
            if chart.ax is not None:
                chart.ax.set_xlabel(config.x_label or "X", fontsize=config.label_size)
                chart.ax.set_ylabel(config.y_label or "Y", fontsize=config.label_size)
            return chart

        # ---- 箱线图 ----
        elif ct == "box":
            chart = BoxPlot(config)
            chart.set_figure(canvas_fig, canv_ax)
            vp = self.config_panel.chart_panels.violin_panel
            show_vln = vp.chk_violin.isChecked() if vp else True
            chart.do_draw(data=gdata, show_violin=show_vln,
                         show_points=self._show_points)
            return chart

        # ---- 折线图 ----
        elif ct == "line":
            chart = LineChart(config)
            chart.set_figure(canvas_fig, canv_ax)
            chart.do_draw(data=gdata, error_type=self._error_type,
                         show_points=self._show_points)
            return chart

        # ---- 剂量反应 ----
        elif ct == "dose_response":
            if self._use_groupby:
                n_vals = len([cb for cb in self._value_cbs if cb.currentText()])
                if n_vals < 2:
                    self._update_status("剂量反应需要至少 2 个数值列（剂量 和 响应）")
                    return None
                x_data, y_data = self._get_grouped_xy(self._groupby_df)
                if x_data is None or y_data is None or len(x_data) < 2:
                    return None
            else:
                all_data = table.get_all_data()
                valid_indices = [i for i, d in enumerate(all_data) if len(d) > 0]
                valid_data = [all_data[i] for i in valid_indices]
                if len(valid_data) < 2:
                    return None
                x_data, y_data = valid_data[0], valid_data[1]
            chart = DoseResponse(config)
            chart.set_figure(canvas_fig, canv_ax)
            sp = self.config_panel.chart_panels.regression_panel
            show_reg = sp.chk_regression.isChecked() if sp else True
            # 读取剂量反应面板的 fix_top/fix_bottom 参数
            dp = self.config_panel.chart_panels.dose_response_panel
            if dp:
                fix_top = dp.spin_fix_top.value() if dp.spin_fix_top.value() != 0 else None
                fix_bottom = dp.spin_fix_bottom.value() if dp.spin_fix_bottom.value() != 0 else None
            else:
                fix_top = None
                fix_bottom = None
            chart.do_draw(x_data=x_data, y_data=y_data,
                         y_label=config.y_label or "Response",
                         show_ci=show_reg,
                         fix_top=fix_top, fix_bottom=fix_bottom)
            return chart

        return None

    # ========================================
    # 图表右键菜单 + 剪贴板
    # ========================================

    def _setup_chart_context_menu(self):
        """为图表 Canvas 添加右键菜单"""
        self.chart_panel.canvas.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.chart_panel.canvas.customContextMenuRequested.connect(
            self._on_chart_context_menu
        )

    def _on_chart_context_menu(self, pos):
        """右键菜单处理"""
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        act_copy = menu.addAction("复制图片到剪贴板")
        act_copy_emf = menu.addAction("复制为矢量图 (EMF)")
        act_save = menu.addAction("保存图片...")
        menu.addSeparator()
        act_copy_data = menu.addAction("复制数据到剪贴板")
        act_reset_style = menu.addAction("重置图表样式")
        menu.addSeparator()
        act_export_data = menu.addAction("导出数据...")
        action = menu.exec(self.chart_panel.canvas.mapToGlobal(pos))

        if action == act_copy:
            self._copy_chart_to_clipboard()
        elif action == act_copy_emf:
            self._copy_chart_to_clipboard_emf()
        elif action == act_save:
            self._on_export_chart()
        elif action == act_copy_data:
            self._copy_data_to_clipboard()
        elif action == act_reset_style:
            self._reset_chart_style()
        elif action == act_export_data:
            self._on_export_data()

    def _copy_chart_to_clipboard(self):
        """复制当前图表到系统剪贴板（PNG 格式）"""
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication
        import io

        if self._current_chart is None or self._current_chart.fig is None:
            QMessageBox.information(self, "提示", "请先生成图表")
            return
        try:
            buf = io.BytesIO()
            self._current_chart.fig.savefig(buf, format='png', dpi=150,
                                             bbox_inches='tight')
            buf.seek(0)
            img = QImage()
            img.loadFromData(buf.read())
            QApplication.clipboard().setImage(img)
            self._update_status("图表已复制到剪贴板")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"复制失败: {e}")

    def _copy_chart_to_clipboard_emf(self):
        """复制图表为矢量图 —— 通过 SVG 中转（matplotlib 不直接支持 EMF）"""
        import os
        import tempfile
        if self._current_chart is None or self._current_chart.fig is None:
            QMessageBox.information(self, "提示", "请先生成图表")
            return
        try:
            # 导出 SVG 到临时文件
            tmp = tempfile.NamedTemporaryFile(suffix='.svg', delete=False)
            tmp.close()
            self._current_chart.fig.savefig(tmp.name, format='svg', bbox_inches='tight')

            # 读取 SVG 并复制到剪贴板路径
            svg_content = ""
            with open(tmp.name, 'r', encoding='utf-8') as f:
                svg_content = f.read()
            os.unlink(tmp.name)

            from PySide6.QtWidgets import QApplication
            # 复制 SVG 文本到剪贴板（以便用户在矢量编辑器中粘贴）
            QApplication.clipboard().setText(svg_content)
            self._update_status("矢量图 (SVG) 已复制到剪贴板（可直接粘贴到 Illustrator/Inkscape）")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"矢量复制失败: {e}")

    def _copy_data_to_clipboard(self):
        """复制当前表格数据到剪贴板（TSV 格式）"""
        import io
        table = self.data_manager.active_table
        if table is None or table.df is None:
            QMessageBox.information(self, "提示", "无数据可复制")
            return
        try:
            buf = io.StringIO()
            table.df.to_csv(buf, sep='\t', index=False)
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(buf.getvalue())
            self._update_status("数据已复制到剪贴板")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"复制失败: {e}")

    def _reset_chart_style(self):
        """重置图表样式为默认 ChartConfig"""
        default_config = ChartConfig()
        # 恢复 style_panel 为默认值
        sp = self.config_panel.style_panel
        from bioplot.core.theme_manager import Theme
        default_theme = Theme(name="BioPlot 默认")
        sp.blockSignals(True)
        sp.apply_theme(default_theme)
        # 重置图表专属面板
        cp = self.config_panel.chart_panels
        cp.reset_to_default()
        sp.blockSignals(False)
        self._do_refresh_chart()
        self._update_status("图表样式已重置为默认")

    # 表格列表刷新
    # ========================================

    def _refresh_table_list(self):
        self.table_list.blockSignals(True)
        self.table_list.clear()
        for i, name in enumerate(self.data_manager.table_names):
            item = QListWidgetItem(name)
            self.table_list.addItem(item)
        self.table_list.setCurrentRow(self.data_manager.active_index)
        self.table_list.blockSignals(False)

    # ========================================
    # 状态栏更新
    # ========================================

    def _update_status(self, msg: str):
        """更新状态栏，同时显示图表类型 + 误差类型 + 样本量摘要"""
        # 构建增强状态信息
        ct_map = {"bar": "柱状图", "box": "箱线图", "line": "折线图",
                  "scatter": "散点图", "dose_response": "剂量反应"}
        ct_label = ct_map.get(self._current_chart_type, self._current_chart_type)
        err_label = self._error_type
        # 样本量摘要
        n_summary = ""
        if self._current_gdata is not None and not self._current_gdata.is_empty:
            total_n = 0
            for cat_vals in self._current_gdata.values:
                for series_vals in cat_vals:
                    total_n += len(series_vals)
            cat_names = self._current_gdata.categories[:3]
            cat_short = ", ".join(str(c)[:4] for c in cat_names)
            if len(self._current_gdata.categories) > 3:
                cat_short += "..."
            n_summary = f" | N={total_n} | {cat_short}"
        full_msg = f"{ct_label} | {err_label}{n_summary} | {msg}"
        self._lbl_table_info.setText(full_msg)

    # ========================================
    # 文件操作
    # ========================================

    def _on_new_project(self):
        self.data_manager = DataManager()
        # 创建空白项目（一张空表）
        self.data_manager.add_table(name="Data 1", groups=("Group A", "Group B"), replicates=3)
        self._has_unsaved_changes = False
        self._update_status("新建项目")

    def _on_open_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开项目", "", "BioPlot 项目 (*.bioplot);;所有文件 (*)"
        )
        if path:
            try:
                import json
                import pandas as pd
                with open(path, "r", encoding="utf-8") as f:
                    proj = json.load(f)
                tables_data = proj.get("tables", [])
                if tables_data:
                    tables = []
                    for t in tables_data:
                        df = pd.DataFrame(t["data"])
                        # 还原列名顺序
                        groups = t.get("groups", list(df.columns))
                        df = df[groups] if all(g in df.columns for g in groups) else df
                        table = ColumnTable(name=t["name"], df=df, group_names=groups)
                        tables.append(table)
                    self.data_manager._tables = tables
                    self.data_manager._active_index = proj.get("active_index", 0)
                    self._refresh_table_list()
                    self._load_active_table()
                self._update_status(f"已打开: {path}  |  {len(tables_data)} 个数据表")
            except Exception as e:
                QMessageBox.warning(self, "错误", f"打开失败: {e}")

    def _on_save_project(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "保存项目", "project.bioplot", "BioPlot 项目 (*.bioplot)"
        )
        if path:
            self._sync_table_to_model()
            import json
            data = self.data_manager.to_dict()
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self._has_unsaved_changes = False
            self._update_status(f"已保存: {path}")

    def _on_import_file(self):
        """使用导入预览对话框导入 CSV/Excel 数据 (P1-1)"""
        from bioplot.ui.import_dialog import ImportPreviewDialog
        df, path = ImportPreviewDialog.get_import_data(self)
        if df is not None:
            try:
                # 自动检测列类型：保留所有列（文本列可用于分组/标签）
                numeric_cols = df.select_dtypes(include=[np.number])
                if numeric_cols.empty:
                    QMessageBox.warning(self, "警告", "未找到数值列")
                    return
                # 以数值列为主，但保留全 DataFrame 供 groupby 使用
                table = ColumnTable.from_dataframe(df, name="Imported")
                self.data_manager._tables = [table]
                self.data_manager._active_index = 0
                self._refresh_table_list()
                self._load_active_table()
                # 自动检测文本列，如果存在则自动启用 groupby
                text_cols = [c for c in df.columns if c not in numeric_cols.columns]
                if text_cols:
                    # 先设置分组列和数值列，再启用 groupby（避免文本列被误当数值列）
                    first_text = text_cols[0]
                    idx_g = self.cmb_group_col.findText(first_text)
                    if idx_g >= 0:
                        self.cmb_group_col.setCurrentIndex(idx_g)
                    # 第一个数值列作为默认数值列
                    first_num = list(numeric_cols.columns)[0]
                    if self._value_cbs:
                        idx_v = self._value_cbs[0].findText(first_num)
                        if idx_v >= 0:
                            self._value_cbs[0].setCurrentIndex(idx_v)
                    # 最后再启用 groupby（此时 combo 已就绪）
                    self.chk_groupby.setChecked(True)
                self._update_status(f"已导入: {path}  |  {len(df.columns)} 列 × {len(df)} 行")
                self._has_unsaved_changes = True
                # 导入后强制刷新图表
                self._refresh_chart()
            except Exception as e:
                QMessageBox.warning(self, "导入失败", str(e))

    def _on_export_chart(self):
        if self._current_chart is None:
            QMessageBox.information(self, "提示", "请先生成图表")
            return

        # ---- 导出向导对话框 ----
        from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("导出向导")
        dlg.setMinimumWidth(380)
        layout = QVBoxLayout(dlg)

        # 格式选择
        fmt_layout = QFormLayout()
        cmb_fmt = QComboBox()
        cmb_fmt.addItems(["PDF", "PNG", "SVG", "TIFF", "EPS"])
        cmb_fmt.setCurrentText("PDF")
        fmt_layout.addRow("格式:", cmb_fmt)

        # DPI 选择（PNG/TIFF 时可用）
        cmb_dpi = QComboBox()
        cmb_dpi.addItems(["150", "300", "600", "1200"])
        cmb_dpi.setCurrentText("300")
        fmt_layout.addRow("DPI:", cmb_dpi)

        # 尺寸选择
        cmb_size = QComboBox()
        cmb_size.addItems(["当前尺寸", "2x", "自定义"])
        fmt_layout.addRow("尺寸:", cmb_size)

        # 色彩空间
        cmb_cs = QComboBox()
        cmb_cs.addItems(["RGB", "CMYK（仅 PDF 支持）"])
        fmt_layout.addRow("色彩空间:", cmb_cs)

        layout.addLayout(fmt_layout)

        # 格式变化时更新 DPI 可用性
        def _on_fmt_changed(txt):
            is_raster = txt in ("PNG", "TIFF")
            cmb_dpi.setEnabled(is_raster)
        cmb_fmt.currentTextChanged.connect(_on_fmt_changed)
        _on_fmt_changed(cmb_fmt.currentText())

        # 按钮
        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(dlg.accept)
        btn_box.rejected.connect(dlg.reject)
        layout.addWidget(btn_box)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        # 读取导出参数
        fmt_text = cmb_fmt.currentText()
        fmt_map = {"PDF": "pdf", "PNG": "png", "SVG": "svg", "TIFF": "tiff", "EPS": "eps"}
        fmt = fmt_map.get(fmt_text, "pdf")
        dpi = int(cmb_dpi.currentText())
        size_opt = cmb_size.currentText()

        # 后缀过滤
        ext_filter = f"{fmt_text} (*.{fmt_text.lower()})"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出图表", f"chart.{fmt_text.lower()}", ext_filter
        )
        if not path:
            return

        # 处理尺寸
        fig = self._current_chart.fig
        orig_size = fig.get_size_inches()
        if size_opt == "2x":
            fig.set_size_inches(orig_size[0] * 2, orig_size[1] * 2)
        elif size_opt == "自定义":
            w, ok = QInputDialog.getDouble(self, "自定义宽度", "宽度 (inches):", orig_size[0], 1, 50, 1)
            if ok:
                h, ok2 = QInputDialog.getDouble(self, "自定义高度", "高度 (inches):", orig_size[1], 1, 50, 1)
                if ok2:
                    fig.set_size_inches(w, h)

        try:
            self._current_chart.export(path, fmt=fmt, dpi=dpi)
            self._update_status(f"图表已导出: {path}")
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))
        finally:
            # 恢复原始尺寸
            fig.set_size_inches(*orig_size)

    def _on_export_data(self):
        table = self.data_manager.active_table
        if table is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出数据", "data.csv",
            "CSV (*.csv);;Excel (*.xlsx)"
        )
        if path:
            self._sync_table_to_model()
            if path.endswith('.xlsx'):
                table.df.to_excel(path, index=False)
            else:
                table.df.to_csv(path, index=False)
            self._update_status(f"数据已导出: {path}")

    def _on_layout_composer(self):
        """打开组合图排版对话框"""
        dlg = LayoutPanel(self.data_manager, self.theme_manager, self)
        # 传入已有快照
        dlg.set_snapshots(self._snapshots)
        dlg.exec()

    def _on_capture_snapshot(self):
        """
        拍摄当前图表的渲染状态快照
        捕获：ChartConfig（完整样式）+ GroupedData + 轴标签 + 误差设置
        快照名称自动生成，用户可确认或修改
        """
        if self._current_gdata is None or self._current_gdata.is_empty:
            QMessageBox.information(self, "提示", "请先生成图表后再拍摄快照")
            return

        # 读取当前所有配置参数，构建完整的 ChartConfig
        sp = self.config_panel.style_panel
        cp = self.config_panel.chart_panels
        cfg = ChartConfig()
        sp.apply_to_config(cfg)       # 主题/风格参数
        cp.apply_to(cfg)              # 图表专属参数
        # 轴标签
        cfg.x_label = self.config_panel.x_label_input.currentText()
        cfg.y_label = self.config_panel.y_label_input.currentText()

        # 自动生成快照名称（P2-7）
        ct = self._current_chart_type
        ct_map = {"bar": "柱状图", "box": "箱线图", "line": "折线图",
                  "scatter": "散点图", "dose_response": "剂量反应"}
        auto_caption = f"{ct_map.get(ct, ct)} #{len(self._snapshots) + 1}"

        from PySide6.QtWidgets import QInputDialog
        caption, ok = QInputDialog.getText(
            self, "快照命名", "请输入快照名称:",
            text=auto_caption,
        )
        if not ok or not caption.strip():
            return

        # 创建快照
        gdata = self._current_gdata
        snap = LayoutSnapshot(
            caption=caption.strip(),
            chart_type=ct,
            chart_config=cfg,
            grouped_data=gdata,
            x_label=cfg.x_label,
            y_label=cfg.y_label,
            error_type=self._error_type,
            show_points=self._show_points,
        )

        # 对 XY 型图表补充 x_data / y_data
        if ct in ("scatter", "dose_response"):
            table = self.data_manager.active_table
            if table:
                all_data = table.get_all_data()
                if len(all_data) >= 2:
                    snap.x_data = all_data[0]
                    snap.y_data = all_data[1]

        self._snapshots.append(snap)
        self._update_status(f"快照已保存: {snap.caption}  (共 {len(self._snapshots)} 个)")

    def _on_send_to_layout(self):
        """
        一键发送到组合图：自动拍摄快照 → 打开 LayoutPanel 并填入
        """
        if self._current_gdata is None or self._current_gdata.is_empty:
            QMessageBox.information(self, "提示", "请先生成图表")
            return

        # 自动生成快照名称
        ct = self._current_chart_type
        ct_map = {"bar": "柱状图", "box": "箱线图", "line": "折线图",
                  "scatter": "散点图", "dose_response": "剂量反应"}
        auto_caption = f"{ct_map.get(ct, ct)} #{len(self._snapshots) + 1}"

        # 读取当前配置
        sp = self.config_panel.style_panel
        cp = self.config_panel.chart_panels
        cfg = ChartConfig()
        sp.apply_to_config(cfg)
        cp.apply_to(cfg)
        cfg.x_label = self.config_panel.x_label_input.currentText()
        cfg.y_label = self.config_panel.y_label_input.currentText()

        # 创建快照
        gdata = self._current_gdata
        snap = LayoutSnapshot(
            caption=auto_caption,
            chart_type=ct,
            chart_config=cfg,
            grouped_data=gdata,
            x_label=cfg.x_label,
            y_label=cfg.y_label,
            error_type=self._error_type,
            show_points=self._show_points,
        )
        # XY 型图表补充数据
        if ct in ("scatter", "dose_response"):
            table = self.data_manager.active_table
            if table:
                all_data = table.get_all_data()
                if len(all_data) >= 2:
                    snap.x_data = all_data[0]
                    snap.y_data = all_data[1]

        self._snapshots.append(snap)

        # 打开 LayoutPanel 并传入快照
        dlg = LayoutPanel(self.data_manager, self.theme_manager, self)
        dlg.set_snapshots(self._snapshots)
        dlg.exec()
        self._update_status("已发送到组合图")

    def _on_about(self):
        QMessageBox.about(
            self, "关于 BioPlot",
            "BioPlot v0.3.1 — 科研绘图平台\n\n"
            "专注生物医学数据可视化\n"
            "对标 GraphPad Prism 核心能力\n\n"
            "技术栈: Python + PySide6 + Matplotlib + Pandas"
        )

    # ========================================
    # 生命周期：自动保存/恢复 + 关闭确认
    # ========================================

    def showEvent(self, event):
        """窗口显示时检测自动保存文件，提示恢复"""
        super().showEvent(event)
        import os
        auto_path = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")),
                                 "bioplot_autosave.bioplot")
        if os.path.exists(auto_path):
            reply = QMessageBox.question(
                self, "恢复未保存的工作",
                "检测到上次未保存的工作。是否恢复？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                try:
                    import json
                    with open(auto_path, "r", encoding="utf-8") as f:
                        proj = json.load(f)
                    import pandas as pd
                    from bioplot.core import ColumnTable
                    tables_data = proj.get("tables", [])
                    if tables_data:
                        tables = []
                        for t in tables_data:
                            df = pd.DataFrame(t["data"])
                            groups = t.get("groups", list(df.columns))
                            df = df[groups] if all(g in df.columns for g in groups) else df
                            table = ColumnTable(name=t["name"], df=df, group_names=groups)
                            tables.append(table)
                        self.data_manager._tables = tables
                        self.data_manager._active_index = proj.get("active_index", 0)
                        self._refresh_table_list()
                        self._load_active_table()
                        self._do_refresh_chart()
                    self._update_status("已恢复未保存的工作")
                except Exception as e:
                    QMessageBox.warning(self, "恢复失败", f"无法恢复自动保存: {e}")
            else:
                os.remove(auto_path)

        # 首次启动欢迎提示（任务8.3）
        import os as _os
        appdata = _os.environ.get("APPDATA", _os.path.expanduser("~"))
        welcome_flag = _os.path.join(appdata, "bioplot", "welcome_shown")
        if not _os.path.exists(welcome_flag):
            _os.makedirs(_os.path.dirname(welcome_flag), exist_ok=True)
            QMessageBox.information(
                self, "欢迎使用 BioPlot",
                "欢迎使用 BioPlot！\n"
                "拖拽 CSV/Excel 文件到窗口或使用工具栏导入数据开始绘图。"
            )
            with open(welcome_flag, "w") as f:
                f.write("1")

    def closeEvent(self, event):
        """关闭窗口时检测未保存更改"""
        if self._has_unsaved_changes:
            reply = QMessageBox.question(
                self, "未保存的更改",
                "还有未保存的更改，是否保存后退出？",
                QMessageBox.StandardButton.Save |
                QMessageBox.StandardButton.Discard |
                QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if reply == QMessageBox.StandardButton.Save:
                self._on_save_project()
                if self._has_unsaved_changes:
                    # 用户取消了保存对话框，不关闭
                    event.ignore()
                    return
            elif reply == QMessageBox.StandardButton.Discard:
                pass
            else:
                event.ignore()
                return
        self._cleanup_autosave()
        event.accept()

    def _auto_save(self):
        """自动保存到临时文件（5分钟间隔）"""
        try:
            self._sync_table_to_model()
            import json
            import os
            data = self.data_manager.to_dict()
            auto_path = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")),
                                     "bioplot_autosave.bioplot")
            with open(auto_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass  # 静默失败，自动保存不应干扰用户操作

    def _cleanup_autosave(self):
        """退出时清理自动保存文件"""
        import os
        auto_path = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")),
                                 "bioplot_autosave.bioplot")
        if os.path.exists(auto_path):
            try:
                os.remove(auto_path)
            except Exception:
                pass
