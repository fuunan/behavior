"""
图表专属参数面板 —— 每种图表类型独立的控件集合

架构：
- ChartSpecificPanels：QStackedWidget 容器，按图表类型切换子面板
- BarPanel / ScatterPanel / BoxPanel / LinePanel / DoseResponsePanel：各图表专属
- 每个子面板提供 apply_to(cfg) / sync_from(cfg) 用于与 ChartConfig 双向同步
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QComboBox, QCheckBox, QDoubleSpinBox, QSpinBox,
    QStackedWidget,
)
from PySide6.QtCore import Qt, Signal


# ================================================================
# 柱状图面板
# ================================================================

class BarPanel(QWidget):
    style_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        grp = QGroupBox("柱状图专属")
        g = QVBoxLayout(grp)

        # 误差棒端帽
        self.spin_err_cap = QDoubleSpinBox()
        self.spin_err_cap.setRange(0.0, 10.0); self.spin_err_cap.setSingleStep(0.5)
        self.spin_err_cap.setValue(3.0); self.spin_err_cap.setSuffix(" pt")
        self.spin_err_cap.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("误差棒端帽:", self.spin_err_cap))

        self.spin_err_lw = QDoubleSpinBox()
        self.spin_err_lw.setRange(0.5, 4.0); self.spin_err_lw.setSingleStep(0.5)
        self.spin_err_lw.setValue(1.0); self.spin_err_lw.setSuffix(" pt")
        self.spin_err_lw.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("误差棒线宽:", self.spin_err_lw))

        # 个体数据点
        self.spin_indiv_alpha = QDoubleSpinBox()
        self.spin_indiv_alpha.setRange(0.05, 0.8); self.spin_indiv_alpha.setSingleStep(0.05)
        self.spin_indiv_alpha.setValue(0.3)
        self.spin_indiv_alpha.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点透明度:", self.spin_indiv_alpha))

        # 柱体边宽
        self.spin_marker_ew = QDoubleSpinBox()
        self.spin_marker_ew.setRange(0.0, 3.0); self.spin_marker_ew.setSingleStep(0.5)
        self.spin_marker_ew.setValue(0.8); self.spin_marker_ew.setSuffix(" pt")
        self.spin_marker_ew.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("柱体边宽:", self.spin_marker_ew))

        lay.addWidget(grp)

    def apply_to(self, cfg):
        cfg.error_cap_size = self.spin_err_cap.value()
        cfg.error_line_width = self.spin_err_lw.value()
        cfg.individual_alpha = self.spin_indiv_alpha.value()
        cfg.marker_edge_width = self.spin_marker_ew.value()

    def sync_from(self, cfg):
        self.spin_err_cap.setValue(cfg.error_cap_size)
        self.spin_err_lw.setValue(cfg.error_line_width)
        self.spin_indiv_alpha.setValue(cfg.individual_alpha)
        self.spin_marker_ew.setValue(cfg.marker_edge_width)

    @staticmethod
    def _h(label, w): return _h_layout(label, w)


# ================================================================
# 散点图面板
# ================================================================

class ScatterPanel(QWidget):
    style_changed = Signal()
    regression_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        grp = QGroupBox("散点图专属")
        g = QVBoxLayout(grp)

        # 回归线
        self.chk_regression = QCheckBox("显示回归线 + 置信带")
        self.chk_regression.setChecked(True)
        self.chk_regression.toggled.connect(self.regression_changed.emit)
        g.addWidget(self.chk_regression)

        # 散点标记
        self.spin_marker_size = QSpinBox()
        self.spin_marker_size.setRange(10, 200); self.spin_marker_size.setValue(40)
        self.spin_marker_size.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点大小:", self.spin_marker_size))

        self.spin_marker_ew = QDoubleSpinBox()
        self.spin_marker_ew.setRange(0.0, 3.0); self.spin_marker_ew.setSingleStep(0.5)
        self.spin_marker_ew.setValue(0.5); self.spin_marker_ew.setSuffix(" pt")
        self.spin_marker_ew.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点边宽:", self.spin_marker_ew))

        # 散点透明度
        self.spin_scatter_alpha = QDoubleSpinBox()
        self.spin_scatter_alpha.setRange(0.1, 1.0); self.spin_scatter_alpha.setSingleStep(0.1)
        self.spin_scatter_alpha.setValue(0.8)
        self.spin_scatter_alpha.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点透明度:", self.spin_scatter_alpha))

        lay.addWidget(grp)

    def apply_to(self, cfg):
        cfg.marker_size = self.spin_marker_size.value()
        cfg.marker_edge_width = self.spin_marker_ew.value()
        cfg.scatter_alpha = self.spin_scatter_alpha.value()

    def sync_from(self, cfg):
        self.spin_marker_size.setValue(cfg.marker_size)
        self.spin_marker_ew.setValue(cfg.marker_edge_width)
        self.spin_scatter_alpha.setValue(cfg.scatter_alpha)

    @staticmethod
    def _h(label, w): return _h_layout(label, w)


# ================================================================
# 箱线图面板
# ================================================================

class BoxPanel(QWidget):
    style_changed = Signal()
    violin_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        grp = QGroupBox("箱线图专属")
        g = QVBoxLayout(grp)

        self.chk_violin = QCheckBox("叠加 Violin 图")
        self.chk_violin.setChecked(True)
        self.chk_violin.toggled.connect(self.violin_changed.emit)
        g.addWidget(self.chk_violin)

        self.chk_outliers = QCheckBox("显示异常值")
        self.chk_outliers.setChecked(True)
        self.chk_outliers.toggled.connect(lambda: self.style_changed.emit())
        g.addWidget(self.chk_outliers)

        self.spin_indiv_alpha = QDoubleSpinBox()
        self.spin_indiv_alpha.setRange(0.05, 0.8); self.spin_indiv_alpha.setSingleStep(0.05)
        self.spin_indiv_alpha.setValue(0.3)
        self.spin_indiv_alpha.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点透明度:", self.spin_indiv_alpha))

        lay.addWidget(grp)

    def apply_to(self, cfg):
        cfg.individual_alpha = self.spin_indiv_alpha.value()

    def sync_from(self, cfg):
        self.spin_indiv_alpha.setValue(cfg.individual_alpha)

    @staticmethod
    def _h(label, w): return _h_layout(label, w)


# ================================================================
# 折线图面板
# ================================================================

class LinePanel(QWidget):
    style_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        grp = QGroupBox("折线图专属")
        g = QVBoxLayout(grp)

        # 误差带
        self.spin_err_cap = QDoubleSpinBox()
        self.spin_err_cap.setRange(0.0, 10.0); self.spin_err_cap.setSingleStep(0.5)
        self.spin_err_cap.setValue(3.0); self.spin_err_cap.setSuffix(" pt")
        self.spin_err_cap.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("误差棒端帽:", self.spin_err_cap))

        self.spin_err_lw = QDoubleSpinBox()
        self.spin_err_lw.setRange(0.5, 4.0); self.spin_err_lw.setSingleStep(0.5)
        self.spin_err_lw.setValue(1.0); self.spin_err_lw.setSuffix(" pt")
        self.spin_err_lw.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("误差棒线宽:", self.spin_err_lw))

        # 个体轨迹
        self.spin_indiv_lw = QDoubleSpinBox()
        self.spin_indiv_lw.setRange(0.1, 3.0); self.spin_indiv_lw.setSingleStep(0.1)
        self.spin_indiv_lw.setValue(0.8); self.spin_indiv_lw.setSuffix(" pt")
        self.spin_indiv_lw.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("个体轨迹宽:", self.spin_indiv_lw))

        self.spin_indiv_alpha = QDoubleSpinBox()
        self.spin_indiv_alpha.setRange(0.05, 0.8); self.spin_indiv_alpha.setSingleStep(0.05)
        self.spin_indiv_alpha.setValue(0.3)
        self.spin_indiv_alpha.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("个体透明度:", self.spin_indiv_alpha))

        # 标记
        self.cmb_marker = QComboBox()
        self.cmb_marker.addItems(["○ Circle", "□ Square", "△ Triangle", "◇ Diamond", "▽ Inverted"])
        self.cmb_marker.setCurrentIndex(0)
        self.cmb_marker.currentTextChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("标记形状:", self.cmb_marker))

        self.spin_marker_size = QSpinBox()
        self.spin_marker_size.setRange(2, 20); self.spin_marker_size.setValue(6); self.spin_marker_size.setSuffix(" pt")
        self.spin_marker_size.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("标记大小:", self.spin_marker_size))

        self.spin_marker_ew = QDoubleSpinBox()
        self.spin_marker_ew.setRange(0.0, 3.0); self.spin_marker_ew.setSingleStep(0.5)
        self.spin_marker_ew.setValue(0.5); self.spin_marker_ew.setSuffix(" pt")
        self.spin_marker_ew.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("标记边宽:", self.spin_marker_ew))

        lay.addWidget(grp)

    def apply_to(self, cfg):
        cfg.error_cap_size = self.spin_err_cap.value()
        cfg.error_line_width = self.spin_err_lw.value()
        cfg.individual_line_width = self.spin_indiv_lw.value()
        cfg.individual_alpha = self.spin_indiv_alpha.value()
        cfg.marker_size = self.spin_marker_size.value()
        cfg.marker_edge_width = self.spin_marker_ew.value()
        marker_map = {"○ Circle": "o", "□ Square": "s", "△ Triangle": "^",
                      "◇ Diamond": "D", "▽ Inverted": "v"}
        cfg.marker_style = marker_map.get(self.cmb_marker.currentText(), "o")

    def sync_from(self, cfg):
        self.spin_err_cap.setValue(cfg.error_cap_size)
        self.spin_err_lw.setValue(cfg.error_line_width)
        self.spin_indiv_lw.setValue(cfg.individual_line_width)
        self.spin_indiv_alpha.setValue(cfg.individual_alpha)
        self.spin_marker_size.setValue(cfg.marker_size)
        self.spin_marker_ew.setValue(cfg.marker_edge_width)
        marker_map = {"o": "○ Circle", "s": "□ Square", "^": "△ Triangle",
                      "D": "◇ Diamond", "v": "▽ Inverted"}
        self.cmb_marker.setCurrentText(marker_map.get(cfg.marker_style, "○ Circle"))

    @staticmethod
    def _h(label, w): return _h_layout(label, w)


# ================================================================
# 剂量反应面板
# ================================================================

class DoseResponsePanel(QWidget):
    style_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        grp = QGroupBox("剂量反应专属")
        g = QVBoxLayout(grp)

        self.spin_marker_size = QSpinBox()
        self.spin_marker_size.setRange(10, 200); self.spin_marker_size.setValue(50)
        self.spin_marker_size.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点大小:", self.spin_marker_size))

        self.spin_marker_ew = QDoubleSpinBox()
        self.spin_marker_ew.setRange(0.0, 3.0); self.spin_marker_ew.setSingleStep(0.5)
        self.spin_marker_ew.setValue(0.8); self.spin_marker_ew.setSuffix(" pt")
        self.spin_marker_ew.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点边宽:", self.spin_marker_ew))

        self.spin_scatter_alpha = QDoubleSpinBox()
        self.spin_scatter_alpha.setRange(0.1, 1.0); self.spin_scatter_alpha.setSingleStep(0.1)
        self.spin_scatter_alpha.setValue(0.9)
        self.spin_scatter_alpha.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("散点透明度:", self.spin_scatter_alpha))

        g.addWidget(QLabel("拟合约束（0 = 自动拟合）:"))
        self.spin_fix_top = QDoubleSpinBox()
        self.spin_fix_top.setRange(-1000, 1000); self.spin_fix_top.setValue(0)
        self.spin_fix_top.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("固定 Top:", self.spin_fix_top))

        self.spin_fix_bottom = QDoubleSpinBox()
        self.spin_fix_bottom.setRange(-1000, 1000); self.spin_fix_bottom.setValue(0)
        self.spin_fix_bottom.valueChanged.connect(lambda: self.style_changed.emit())
        g.addLayout(self._h("固定 Bottom:", self.spin_fix_bottom))

        lay.addWidget(grp)

    def apply_to(self, cfg):
        cfg.marker_size = self.spin_marker_size.value()
        cfg.marker_edge_width = self.spin_marker_ew.value()
        cfg.scatter_alpha = self.spin_scatter_alpha.value()

    def sync_from(self, cfg):
        self.spin_marker_size.setValue(cfg.marker_size)
        self.spin_marker_ew.setValue(cfg.marker_edge_width)
        self.spin_scatter_alpha.setValue(cfg.scatter_alpha)

    @staticmethod
    def _h(label, w): return _h_layout(label, w)


# ================================================================
# 容器：QStackedWidget 按图表类型切换
# ================================================================

def _h_layout(label: str, widget, suffix: str = "") -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.addWidget(QLabel(label))
    lay.addWidget(widget)
    if suffix:
        lay.addWidget(QLabel(suffix))
    lay.addStretch()
    return lay


# 图表类型 id → 面板类 映射
_PANEL_CLASSES = {
    "bar": BarPanel,
    "scatter": ScatterPanel,
    "box": BoxPanel,
    "line": LinePanel,
    "dose_response": DoseResponsePanel,
}


class ChartSpecificPanels(QStackedWidget):
    """图表专属参数面板容器 —— 按 chart_type 切换子面板"""

    style_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._panels: dict[str, QWidget] = {}
        self._current_chart_type = "bar"

        # 创建所有子面板
        for ct, cls in _PANEL_CLASSES.items():
            panel = cls()
            panel.style_changed.connect(self.style_changed.emit)
            self._panels[ct] = panel
            self.addWidget(panel)

        # 转发子面板的专用信号
        self._scatter_panel = self._panels.get("scatter")
        self._box_panel = self._panels.get("box")
        self._dose_panel = self._panels.get("dose_response")

    def switch_to(self, chart_type: str):
        """切换到指定图表类型的面板"""
        if chart_type in self._panels:
            self._current_chart_type = chart_type
            self.setCurrentWidget(self._panels[chart_type])

    @property
    def regression_panel(self) -> ScatterPanel | None:
        return self._scatter_panel

    @property
    def violin_panel(self) -> BoxPanel | None:
        return self._box_panel

    @property
    def dose_response_panel(self):
        return self._dose_panel

    def apply_to(self, cfg):
        """将当前面板的控件值写入 ChartConfig"""
        panel = self._panels.get(self._current_chart_type)
        if panel:
            panel.apply_to(cfg)

    def sync_from(self, cfg):
        """从 ChartConfig 同步到当前面板的控件"""
        panel = self._panels.get(self._current_chart_type)
        if panel:
            panel.sync_from(cfg)

    def reset_to_default(self):
        """重置所有面板为默认值（重新创建面板实例）"""
        from bioplot.plots.base_chart import ChartConfig
        default_cfg = ChartConfig()
        for ct, panel in self._panels.items():
            panel.sync_from(default_cfg)
