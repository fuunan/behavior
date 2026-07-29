"""
图表配置面板 —— 对标 GraphPad Prism 的 Format Graph 对话框
右侧侧边栏：图表类型 + 专属参数 + 通用风格面板
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QComboBox, QCheckBox, QPushButton, QLineEdit,
)
from PySide6.QtCore import Qt, Signal
from bioplot.plots.base_chart import ChartConfig
from bioplot.ui.style_panel import StylePanel
from bioplot.ui.chart_panels import ChartSpecificPanels


class ChartConfigPanel(QWidget):
    """
    图表配置面板

    布局：
    1. 图表类型
    2. 误差棒类型 + 数据显示（通用）
    3. 显著性标注 + Y 轴标签
    4. 图表专属参数面板（按类型切换）
    5. 通用风格参数面板
    6. 刷新按钮
    """

    chart_type_changed = Signal(str)
    error_type_changed = Signal(str)
    show_points_changed = Signal(bool)
    sig_label_mode_changed = Signal(str)
    regression_changed = Signal(bool)
    violin_changed = Signal(bool)
    config_changed = Signal(ChartConfig)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._config = ChartConfig()
        self._setup_ui()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(8)

        # ---- 标题 ----
        title = QLabel("图表配置")
        title.setObjectName("section_title")
        main_layout.addWidget(title)

        # ---- 图表类型 ----
        chart_group = QGroupBox("图表类型")
        cl = QVBoxLayout(chart_group)
        self.cmb_chart_type = QComboBox()
        self.cmb_chart_type.addItems([
            "柱状图 (Bar)", "散点图 (Scatter)", "箱线图 (Box)",
            "折线图 (Line)", "剂量反应 (Dose-Response)",
        ])
        self.cmb_chart_type.currentTextChanged.connect(self._on_type_changed)
        cl.addWidget(QLabel("选择类型:"))
        cl.addWidget(self.cmb_chart_type)
        main_layout.addWidget(chart_group)

        # ---- 误差棒 ----
        self._error_group = QGroupBox("误差棒")
        el = QVBoxLayout(self._error_group)
        self.cmb_error = QComboBox()
        self.cmb_error.addItems(["SEM (标准误)", "SD (标准差)", "CI95 (95%置信区间)"])
        self.cmb_error.currentIndexChanged.connect(self._on_error_changed)
        el.addWidget(QLabel("误差类型:"))
        el.addWidget(self.cmb_error)
        main_layout.addWidget(self._error_group)

        # ---- 数据显示 ----
        data_group = QGroupBox("数据显示")
        dl = QVBoxLayout(data_group)
        self.chk_points = QCheckBox("叠加个体数据点")
        self.chk_points.setChecked(True)
        self.chk_points.toggled.connect(self._on_points_toggled)
        dl.addWidget(self.chk_points)
        main_layout.addWidget(data_group)

        # ---- 显著性标注 ----
        sig_group = QGroupBox("显著性标注")
        sl = QVBoxLayout(sig_group)
        self.cmb_sig_style = QComboBox()
        self.cmb_sig_style.addItems(["星号 (* / ** / ***)", "精确 p 值", "星号 + p 值"])
        self.cmb_sig_style.currentIndexChanged.connect(self._on_sig_style_changed)
        sl.addWidget(QLabel("标注样式:"))
        sl.addWidget(self.cmb_sig_style)
        main_layout.addWidget(sig_group)

        # ---- 轴标签 ----
        axis_label_group = QGroupBox("标题 & 轴标签")
        al = QVBoxLayout(axis_label_group)
        al.addWidget(QLabel("标题:"))
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("图表标题（可选）")
        self.title_input.textChanged.connect(self._emit_config)
        al.addWidget(self.title_input)
        al.addWidget(QLabel("X 轴:"))
        self.x_label_input = QComboBox()
        self.x_label_input.setEditable(True)
        self.x_label_input.setCurrentText("X")
        al.addWidget(self.x_label_input)
        al.addWidget(QLabel("Y 轴:"))
        self.y_label_input = QComboBox()
        self.y_label_input.setEditable(True)
        self.y_label_input.setCurrentText("Value")
        al.addWidget(self.y_label_input)
        main_layout.addWidget(axis_label_group)

        # ---- 分割线 ----
        sep = QLabel()
        sep.setFixedHeight(2)
        sep.setStyleSheet("background-color: #BDC3C7; margin: 4px 0;")
        main_layout.addWidget(sep)

        # ---- 图表专属参数面板（按类型动态切换）----
        self.chart_panels = ChartSpecificPanels()
        main_layout.addWidget(self.chart_panels)

        # 转发子面板专用信号
        if self.chart_panels.regression_panel:
            self.chart_panels.regression_panel.regression_changed.connect(
                self.regression_changed.emit)
        if self.chart_panels.violin_panel:
            self.chart_panels.violin_panel.violin_changed.connect(
                self.violin_changed.emit)

        # ---- 通用风格面板 ----
        self.style_panel = StylePanel()
        main_layout.addWidget(self.style_panel)

        # ---- 刷新（保留手动触发入口，样式弱化） ----
        btn_layout = QHBoxLayout()
        self.btn_apply = QPushButton("立即刷新")
        self.btn_apply.setFixedWidth(80)
        self.btn_apply.setStyleSheet(
            "QPushButton { font-size: 11px; padding: 2px 6px;"
            " color: #7F8C8D; border: 1px solid #BDC3C7; border-radius: 3px;"
            " background: #ECF0F1; }"
            "QPushButton:hover { background: #D5DBDB; color: #2C3E50; }")
        self.btn_apply.clicked.connect(self._emit_config)
        btn_layout.addWidget(self.btn_apply)

        hint_label = QLabel("参数即时生效（300ms 防抖）")
        hint_label.setStyleSheet("color: #95A5A6; font-size: 10px;")
        btn_layout.addWidget(hint_label)
        btn_layout.addStretch()
        main_layout.addLayout(btn_layout)

    # ---- 事件处理 ----

    def _on_type_changed(self, text: str):
        type_map = {
            "柱状图": "bar", "散点图": "scatter",
            "箱线图": "box", "折线图": "line", "剂量": "dose_response",
        }
        chart_id = None
        for key, val in type_map.items():
            if key in text:
                chart_id = val
                self.chart_type_changed.emit(val)
                break
        self._update_visibility(chart_id)
        # 切换图表专属参数面板
        if chart_id:
            self.chart_panels.switch_to(chart_id)

    def _update_visibility(self, chart_id: str | None):
        if chart_id is None:
            return
        pts_visible = chart_id in {"bar", "box", "line"}
        err_visible = chart_id in {"bar", "line"}
        self.chk_points.setVisible(pts_visible)
        self._error_group.setVisible(err_visible)

    def _on_sig_style_changed(self, idx: int):
        self.sig_label_mode_changed.emit({0: "stars", 1: "pvalue", 2: "both"}[idx])

    def _on_error_changed(self, idx: int):
        self.error_type_changed.emit({0: "SEM", 1: "SD", 2: "CI95"}[idx])

    def _on_points_toggled(self, checked: bool):
        self.show_points_changed.emit(checked)

    def _emit_config(self):
        self.config_changed.emit(self._config)
