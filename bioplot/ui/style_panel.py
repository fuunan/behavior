"""
风格参数面板 —— 统一管理图表所有视觉参数

布局：主题预设 + 字体/坐标轴/网格/画布/线条/标记/图例/误差棒
每一项修改即时发送信号 → 主窗口刷新图表
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QComboBox, QCheckBox, QPushButton, QLineEdit,
    QDoubleSpinBox, QSpinBox, QScrollArea, QColorDialog,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor


class StylePanel(QWidget):
    """
    风格参数面板 — 右侧可滚动 sidebar

    职责：
    - 主题预设选择 + 色块编辑 + 导入
    - 字体/坐标轴/网格/画布/线条/标记/图例/误差棒 参数编辑
    - apply_theme(theme) 将所有控件值同步为指定主题
    - build_theme() 从当前控件值构建 Theme 对象
    """

    # 信号
    style_changed = Signal()          # 任意参数变化 → 刷新图表
    theme_changed = Signal(str)       # 主题下拉切换
    import_theme_clicked = Signal()   # 导入主题文件
    palette_changed = Signal(list)    # 色块自定义

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color_palette: list[str] = []
        self._swatch_btns: list[QPushButton] = []
        self._setup_ui()

    # ================================================================
    # UI 构建
    # ================================================================

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(6)

        # ===== 1. 主题预设 + 色块 =====
        self._add_theme_section(main_layout)
        # ===== 2. 字体 =====
        self._add_font_section(main_layout)
        # ===== 3. 坐标轴（脊柱/刻度/颜色）=====
        self._add_axes_section(main_layout)
        # ===== 4. 网格 =====
        self._add_grid_section(main_layout)
        # ===== 5. 画布 =====
        self._add_figure_section(main_layout)
        # ===== 6. 图例 =====
        self._add_legend_section(main_layout)

        main_layout.addStretch()

    # ---- UI helpers ----

    @staticmethod
    def _h_pair(label: str, widget, suffix: str = "") -> QHBoxLayout:
        """水平布局: Label | Widget [suffix]"""
        lay = QHBoxLayout()
        lay.addWidget(QLabel(label))
        lay.addWidget(widget)
        if suffix:
            lay.addWidget(QLabel(suffix))
        lay.addStretch()
        return lay

    @staticmethod
    def _h_check(label: str, chk: QCheckBox) -> QHBoxLayout:
        lay = QHBoxLayout()
        lay.addWidget(chk)
        lay.addWidget(QLabel(label))
        lay.addStretch()
        return lay

    # ================================================================
    # 1. 主题预设 + 色块
    # ================================================================

    def _add_theme_section(self, layout: QVBoxLayout):
        grp = QGroupBox("主题预设")
        g = QVBoxLayout(grp)

        self.cmb_theme = QComboBox()
        self.cmb_theme.currentTextChanged.connect(self.theme_changed.emit)
        g.addLayout(self._h_pair("预设:", self.cmb_theme))

        g.addWidget(QLabel("色板 (点击自定义):"))
        self._swatch_layout = QHBoxLayout()
        self._rebuild_swatches(8)
        g.addLayout(self._swatch_layout)

        # 主题预览标签
        self._theme_preview_label = QLabel("")
        self._theme_preview_label.setWordWrap(True)
        self._theme_preview_label.setStyleSheet(
            "color: #7F8C8D; font-size: 11px; padding: 4px 0;")
        g.addWidget(self._theme_preview_label)

        # Hex 颜色值输入框（默认隐藏）
        self._hex_input = QLineEdit()
        self._hex_input.setPlaceholderText("#RRGGBB 按 Enter 应用")
        self._hex_input.setMaxLength(9)
        self._hex_input.setVisible(False)
        self._hex_input.returnPressed.connect(self._on_hex_input)
        g.addWidget(self._hex_input)

        btn = QPushButton("导入风格文件 (.bioplot)")
        btn.clicked.connect(self.import_theme_clicked.emit)
        g.addWidget(btn)

        layout.addWidget(grp)

    # ---- 色块方法 ----

    def _rebuild_swatches(self, n: int):
        for btn in self._swatch_btns:
            btn.clicked.disconnect()
            self._swatch_layout.removeWidget(btn)
            btn.deleteLater()
        self._swatch_btns.clear()
        while self._swatch_layout.count() > 0:
            self._swatch_layout.takeAt(0)

        while len(self._color_palette) < n:
            self._color_palette.append("#CCCCCC")

        for i in range(n):
            btn = QPushButton()
            btn.setFixedSize(26, 22)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked, idx=i: self._on_swatch_clicked(idx))
            self._update_swatch_style(btn, self._color_palette[i])
            self._swatch_layout.addWidget(btn)
            self._swatch_btns.append(btn)
        self._swatch_layout.addStretch()

    @staticmethod
    def _update_swatch_style(btn, color: str):
        btn.setStyleSheet(
            f"QPushButton {{ background-color: {color};"
            f" border: 1px solid #999; border-radius: 2px;"
            f" min-width: 24px; min-height: 20px; max-width: 26px; max-height: 22px;"
            f" padding: 0px; margin: 0px; }}"
            f" QPushButton:hover {{ border: 2px solid #3498DB; }}"
        )

    def _on_swatch_clicked(self, idx: int):
        current = self._color_palette[idx] if idx < len(self._color_palette) else "#FFFFFF"
        # 在 hex 输入框中显示当前颜色值
        self._hex_input.setText(current)
        self._hex_input.setVisible(True)
        self._active_swatch_idx = idx
        color = QColorDialog.getColor(QColor(current), self, f"选择颜色 #{idx+1}")
        if color.isValid():
            self._apply_swatch_color(idx, color.name())
        else:
            # 用户取消了取色器，恢复原色板值
            self._hex_input.setText(self._color_palette[idx])

    def _on_hex_input(self):
        """hex 输入框按 Enter 时应用颜色"""
        idx = getattr(self, '_active_swatch_idx', 0)
        text = self._hex_input.text().strip()
        # 输入验证：必须以 # 开头，长度为 7（如 #FF5733）
        if not text.startswith("#") or len(text) != 7:
            self._hex_input.setText(self._color_palette[idx] if idx < len(self._color_palette) else "#FFFFFF")
            self._hex_input.setStyleSheet("border: 1px solid #E74C3C;")
            return
        # 可选更严格的校验：每个字符是否为合法 hex 字符
        valid_hex = all(c in "0123456789ABCDEFabcdef" for c in text[1:])
        if not valid_hex:
            self._hex_input.setStyleSheet("border: 1px solid #E74C3C;")
            return
        self._hex_input.setStyleSheet("")
        self._apply_swatch_color(idx, text)

    def _apply_swatch_color(self, idx: int, color: str):
        """应用颜色到色块，并标记为自定义主题"""
        self._color_palette[idx] = color
        self._update_swatch_style(self._swatch_btns[idx], color)
        self._hex_input.setText(color)

        if self.cmb_theme.findText("自定义") < 0:
            self.cmb_theme.addItem("自定义")
        self.cmb_theme.blockSignals(True)
        self.cmb_theme.setCurrentText("自定义")
        self.cmb_theme.blockSignals(False)

        from bioplot.core import PALETTES
        PALETTES["自定义"] = list(self._color_palette)
        self.palette_changed.emit(list(self._color_palette))

    def update_swatch_count(self, n: int):
        if n < 1: n = 1
        if n != len(self._swatch_btns):
            self._rebuild_swatches(n)

    # ================================================================
    # 2. 字体
    # ================================================================

    def _add_font_section(self, layout: QVBoxLayout):
        grp = QGroupBox("字体")
        g = QVBoxLayout(grp)

        self.cmb_font_family = QComboBox()
        self.cmb_font_family.addItems(["sans-serif", "serif", "Arial", "Times New Roman"])
        self.cmb_font_family.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("字体:", self.cmb_font_family))

        self.spin_font_size = QSpinBox()
        self.spin_font_size.setRange(6, 24)
        self.spin_font_size.setValue(11)
        self.spin_font_size.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("基础字号:", self.spin_font_size, "pt"))

        self.spin_title_size = QSpinBox()
        self.spin_title_size.setRange(8, 32)
        self.spin_title_size.setValue(14)
        self.spin_title_size.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("标题字号:", self.spin_title_size, "pt"))

        self.spin_label_size = QSpinBox()
        self.spin_label_size.setRange(6, 24)
        self.spin_label_size.setValue(12)
        self.spin_label_size.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("轴标签字号:", self.spin_label_size, "pt"))

        layout.addWidget(grp)

    # ================================================================
    # 3. 坐标轴
    # ================================================================

    def _add_axes_section(self, layout: QVBoxLayout):
        grp = QGroupBox("坐标轴")
        g = QVBoxLayout(grp)

        # 脊柱
        spine_row = QHBoxLayout()
        self.chk_top_spine = QCheckBox("上脊柱")
        self.chk_top_spine.toggled.connect(self._emit_style)
        self.chk_right_spine = QCheckBox("右脊柱")
        self.chk_right_spine.toggled.connect(self._emit_style)
        spine_row.addWidget(self.chk_top_spine)
        spine_row.addWidget(self.chk_right_spine)
        spine_row.addStretch()
        g.addLayout(spine_row)

        self.spin_spine_width = QDoubleSpinBox()
        self.spin_spine_width.setRange(0.5, 5.0)
        self.spin_spine_width.setSingleStep(0.5)
        self.spin_spine_width.setValue(1.0)
        self.spin_spine_width.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("脊柱粗细:", self.spin_spine_width, "pt"))

        # 刻度
        self.cmb_tick_dir = QComboBox()
        self.cmb_tick_dir.addItems(["向内", "向外", "双向"])
        self.cmb_tick_dir.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("刻度方向:", self.cmb_tick_dir))

        self.spin_tick_len = QDoubleSpinBox()
        self.spin_tick_len.setRange(1.0, 10.0)
        self.spin_tick_len.setValue(4.0)
        self.spin_tick_len.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("刻度长度:", self.spin_tick_len, "pt"))

        # 坐标区颜色
        self.cmb_axes_face = QComboBox()
        self.cmb_axes_face.setEditable(True)
        self.cmb_axes_face.addItems(["#FFFFFF", "#16213E", "#F8F9FA"])
        self.cmb_axes_face.setCurrentText("#FFFFFF")
        self.cmb_axes_face.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("坐标区背景:", self.cmb_axes_face))

        self.cmb_axes_edge = QComboBox()
        self.cmb_axes_edge.setEditable(True)
        self.cmb_axes_edge.addItems(["#333333", "#000000", "#E94560"])
        self.cmb_axes_edge.setCurrentText("#333333")
        self.cmb_axes_edge.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("坐标轴颜色:", self.cmb_axes_edge))

        layout.addWidget(grp)

    # ================================================================
    # 4. 网格
    # ================================================================

    def _add_grid_section(self, layout: QVBoxLayout):
        grp = QGroupBox("网格")
        g = QVBoxLayout(grp)

        grid_row = QHBoxLayout()
        self.chk_y_grid = QCheckBox("Y 网格")
        self.chk_y_grid.setChecked(True)
        self.chk_y_grid.toggled.connect(self._emit_style)
        self.chk_x_grid = QCheckBox("X 网格")
        self.chk_x_grid.toggled.connect(self._emit_style)
        grid_row.addWidget(self.chk_y_grid)
        grid_row.addWidget(self.chk_x_grid)
        grid_row.addStretch()
        g.addLayout(grid_row)

        self.cmb_grid_color = QComboBox()
        self.cmb_grid_color.setEditable(True)
        self.cmb_grid_color.addItems(["#DDDDDD", "#0F3460", "#CCCCCC", "#E0E0E0"])
        self.cmb_grid_color.setCurrentText("#DDDDDD")
        self.cmb_grid_color.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("颜色:", self.cmb_grid_color))

        self.cmb_grid_style = QComboBox()
        self.cmb_grid_style.addItems(["虚线 --", "实线 -", "点线 :", "点划线 -."])
        self.cmb_grid_style.setCurrentIndex(0)
        self.cmb_grid_style.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("线型:", self.cmb_grid_style))

        self.spin_grid_alpha = QDoubleSpinBox()
        self.spin_grid_alpha.setRange(0.05, 1.0)
        self.spin_grid_alpha.setSingleStep(0.05)
        self.spin_grid_alpha.setValue(0.3)
        self.spin_grid_alpha.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("透明度:", self.spin_grid_alpha))

        layout.addWidget(grp)

    # ================================================================
    # 5. 画布
    # ================================================================

    def _add_figure_section(self, layout: QVBoxLayout):
        grp = QGroupBox("画布")
        g = QVBoxLayout(grp)

        self.spin_fig_w = QDoubleSpinBox()
        self.spin_fig_w.setRange(3.0, 20.0)
        self.spin_fig_w.setSingleStep(0.5)
        self.spin_fig_w.setValue(6.0)
        self.spin_fig_w.setSuffix(" inch")
        self.spin_fig_w.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("宽度:", self.spin_fig_w))

        self.spin_fig_h = QDoubleSpinBox()
        self.spin_fig_h.setRange(2.0, 15.0)
        self.spin_fig_h.setSingleStep(0.5)
        self.spin_fig_h.setValue(4.5)
        self.spin_fig_h.setSuffix(" inch")
        self.spin_fig_h.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("高度:", self.spin_fig_h))

        self.spin_dpi = QSpinBox()
        self.spin_dpi.setRange(72, 600)
        self.spin_dpi.setSingleStep(50)
        self.spin_dpi.setValue(100)
        self.spin_dpi.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("DPI:", self.spin_dpi))

        self.cmb_fig_face = QComboBox()
        self.cmb_fig_face.setEditable(True)
        self.cmb_fig_face.addItems(["#FFFFFF", "#1A1A2E"])
        self.cmb_fig_face.setCurrentText("#FFFFFF")
        self.cmb_fig_face.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("画布背景:", self.cmb_fig_face))

        layout.addWidget(grp)

    # ================================================================
    # 6. 图例
    # ================================================================

    def _add_legend_section(self, layout: QVBoxLayout):
        grp = QGroupBox("图例")
        g = QVBoxLayout(grp)

        leg_row = QHBoxLayout()
        self.chk_legend = QCheckBox("显示图例")
        self.chk_legend.setChecked(True)
        self.chk_legend.toggled.connect(self._emit_style)
        self.chk_legend_frame = QCheckBox("边框")
        self.chk_legend_frame.toggled.connect(self._emit_style)
        leg_row.addWidget(self.chk_legend)
        leg_row.addWidget(self.chk_legend_frame)
        leg_row.addStretch()
        g.addLayout(leg_row)

        self.cmb_legend_pos = QComboBox()
        self.cmb_legend_pos.addItems(["右上", "左上", "右下", "左下", "中上", "中下"])
        self.cmb_legend_pos.setCurrentIndex(0)
        self.cmb_legend_pos.currentTextChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("位置:", self.cmb_legend_pos))

        self.spin_legend_fs = QSpinBox()
        self.spin_legend_fs.setRange(6, 18)
        self.spin_legend_fs.setValue(9)
        self.spin_legend_fs.valueChanged.connect(self._emit_style)
        g.addLayout(self._h_pair("字号:", self.spin_legend_fs, "pt"))

        layout.addWidget(grp)

    # ================================================================
    # 公共 API
    # ================================================================

    def populate_themes(self, names: list[str], current: str = "BioPlot 默认"):
        self.cmb_theme.blockSignals(True)
        self.cmb_theme.clear()
        self.cmb_theme.addItems(names)
        if self.cmb_theme.findText(current) >= 0:
            self.cmb_theme.setCurrentText(current)
        self.cmb_theme.blockSignals(False)
        self._theme_swatch_preview(current)

    def _theme_swatch_preview(self, name: str):
        """在色板区域下方显示当前主题名称和简短说明"""
        if not name:
            self._theme_preview_label.setText("")
            return
        # 尝试从 PALETTES 获取对应主题的描述（内置色板预设）
        from bioplot.core.theme_manager import _BUILTIN_PALETTE_THEMES
        desc = ""
        for entry in _BUILTIN_PALETTE_THEMES:
            if entry["name"] == name:
                desc = entry.get("description", "")
                break
        if desc:
            self._theme_preview_label.setText(f"📌 {name} — {desc}")
        else:
            self._theme_preview_label.setText(f"📌 当前主题：{name}")

    def apply_theme(self, theme):
        """将 Theme 对象的通用字段同步到 UI 控件"""
        # 字体
        self.cmb_font_family.setCurrentText(theme.font_family)
        self.spin_font_size.setValue(theme.font_size)
        self.spin_title_size.setValue(theme.title_size)
        self.spin_label_size.setValue(theme.label_size)

        # 坐标轴
        self.chk_top_spine.setChecked(theme.spine_top_visible)
        self.chk_right_spine.setChecked(theme.spine_right_visible)
        self.spin_spine_width.setValue(theme.spine_width)
        tick_map = {"in": "向内", "out": "向外", "inout": "双向"}
        self.cmb_tick_dir.setCurrentText(tick_map.get(theme.tick_direction, "向内"))
        self.spin_tick_len.setValue(theme.tick_length)
        self.cmb_axes_face.setCurrentText(theme.axes_facecolor)
        self.cmb_axes_edge.setCurrentText(theme.axes_edgecolor)

        # 网格
        self.chk_y_grid.setChecked(theme.grid_visible)
        self.chk_x_grid.setChecked(theme.x_grid_visible)
        self.cmb_grid_color.setCurrentText(theme.grid_color)
        style_map = {"--": "虚线 --", "-": "实线 -", ":": "点线 :", "-.": "点划线 -."}
        self.cmb_grid_style.setCurrentText(style_map.get(theme.grid_linestyle, "虚线 --"))
        self.spin_grid_alpha.setValue(theme.grid_alpha)

        # 画布
        self.spin_fig_w.setValue(theme.figure_width)
        self.spin_fig_h.setValue(theme.figure_height)
        self.spin_dpi.setValue(theme.dpi)
        self.cmb_fig_face.setCurrentText(theme.figure_facecolor)

        # 图例
        self.chk_legend.setChecked(theme.legend_visible)
        self.chk_legend_frame.setChecked(theme.legend_frame)
        pos_map = {"upper right": "右上", "upper left": "左上", "lower right": "右下",
                   "lower left": "左下", "upper center": "中上", "lower center": "中下"}
        self.cmb_legend_pos.setCurrentText(pos_map.get(theme.legend_position, "右上"))
        self.spin_legend_fs.setValue(theme.legend_font_size)

        # 色板
        if theme.data_palette:
            self._color_palette = list(theme.data_palette)
            self._rebuild_swatches(len(theme.data_palette))

        # 更新主题预览
        self._theme_swatch_preview(theme.name)

    def apply_to_config(self, cfg):
        """仅将通用字段写入 ChartConfig（图表特定字段由 chart_panels 写入）"""
        cfg.figure_width = self.spin_fig_w.value()
        cfg.figure_height = self.spin_fig_h.value()
        cfg.dpi = self.spin_dpi.value()
        cfg.figure_facecolor = self.cmb_fig_face.currentText()
        cfg.axes_facecolor = self.cmb_axes_face.currentText()
        cfg.axes_edgecolor = self.cmb_axes_edge.currentText()
        cfg.spine_width = self.spin_spine_width.value()
        cfg.spine_top_visible = self.chk_top_spine.isChecked()
        cfg.spine_right_visible = self.chk_right_spine.isChecked()
        tick_map = {"向内": "in", "向外": "out", "双向": "inout"}
        cfg.tick_direction = tick_map.get(self.cmb_tick_dir.currentText(), "in")
        cfg.tick_length = self.spin_tick_len.value()
        cfg.y_grid = self.chk_y_grid.isChecked()
        cfg.x_grid = self.chk_x_grid.isChecked()
        cfg.grid_color = self.cmb_grid_color.currentText()
        style_map = {"虚线 --": "--", "实线 -": "-", "点线 :": ":", "点划线 -.": "-."}
        cfg.grid_linestyle = style_map.get(self.cmb_grid_style.currentText(), "--")
        cfg.grid_alpha = self.spin_grid_alpha.value()
        cfg.grid_line_width = 0.5
        cfg.font_family = self.cmb_font_family.currentText()
        cfg.font_size = self.spin_font_size.value()
        cfg.title_size = self.spin_title_size.value()
        cfg.label_size = self.spin_label_size.value()
        cfg.tick_size = self.spin_font_size.value() - 1
        cfg.show_legend = self.chk_legend.isChecked()
        cfg.legend_frame = self.chk_legend_frame.isChecked()
        pos_map = {"右上": "upper right", "左上": "upper left", "右下": "lower right",
                   "左下": "lower left", "中上": "upper center", "中下": "lower center"}
        cfg.legend_position = pos_map.get(self.cmb_legend_pos.currentText(), "upper right")
        cfg.legend_font_size = self.spin_legend_fs.value()
        cfg.color_palette = list(self._color_palette)

    def build_theme(self):
        """从当前 UI 控件值构建 Theme 对象（仅通用字段）"""
        from bioplot.core.theme_manager import Theme

        tick_map = {"向内": "in", "向外": "out", "双向": "inout"}
        style_map = {"虚线 --": "--", "实线 -": "-", "点线 :": ":", "点划线 -.": "-."}
        pos_map = {"右上": "upper right", "左上": "upper left", "右下": "lower right",
                   "左下": "lower left", "中上": "upper center", "中下": "lower center"}

        return Theme(
            name=self.cmb_theme.currentText(),
            data_palette=list(self._color_palette),
            font_family=self.cmb_font_family.currentText(),
            font_size=self.spin_font_size.value(),
            title_size=self.spin_title_size.value(),
            label_size=self.spin_label_size.value(),
            axes_facecolor=self.cmb_axes_face.currentText(),
            axes_edgecolor=self.cmb_axes_edge.currentText(),
            spine_width=self.spin_spine_width.value(),
            spine_top_visible=self.chk_top_spine.isChecked(),
            spine_right_visible=self.chk_right_spine.isChecked(),
            tick_direction=tick_map.get(self.cmb_tick_dir.currentText(), "in"),
            tick_length=self.spin_tick_len.value(),
            grid_visible=self.chk_y_grid.isChecked(),
            grid_color=self.cmb_grid_color.currentText(),
            grid_linestyle=style_map.get(self.cmb_grid_style.currentText(), "--"),
            grid_alpha=self.spin_grid_alpha.value(),
            x_grid_visible=self.chk_x_grid.isChecked(),
            figure_facecolor=self.cmb_fig_face.currentText(),
            figure_width=self.spin_fig_w.value(),
            figure_height=self.spin_fig_h.value(),
            dpi=self.spin_dpi.value(),
            legend_visible=self.chk_legend.isChecked(),
            legend_frame=self.chk_legend_frame.isChecked(),
            legend_position=pos_map.get(self.cmb_legend_pos.currentText(), "upper right"),
            legend_font_size=self.spin_legend_fs.value(),
        )

    def set_theme_palette(self, palette: list[str]):
        if palette:
            self._color_palette = list(palette)
            self._rebuild_swatches(len(palette))

    # ---- 内部方法 ----

    def _emit_style(self, *_):
        """任意参数变化 → 发送 style_changed 信号"""
        self.style_changed.emit()
