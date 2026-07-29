"""
组合图排版面板 —— 支持快照引用 + 图片上传 + 手动配置三模式
流程: 主界面调好图→拍摄快照 / 上传外部图片 → 选模式填入单元格 → 预览 → 导出
"""
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QComboBox, QSpinBox, QDoubleSpinBox,
    QPushButton, QCheckBox, QLineEdit, QSplitter,
    QGridLayout, QWidget, QFileDialog, QMessageBox,
    QListWidget, QListWidgetItem, QAbstractItemView,
    QButtonGroup, QRadioButton,
)
from PySide6.QtCore import Qt, Signal
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from bioplot.plots.layout_composer import (
    LayoutConfig, LayoutCell, LayoutSnapshot, LayoutComposer, _CHART_LABELS,
)

# 图表类型选项
_CHART_OPTIONS = [("", "-- 空 --")] + [(k, v) for k, v in _CHART_LABELS.items()]


class _CellWidget(QGroupBox):
    """单个单元格配置控件 —— 支持手动 / 快照 / 图片 三种模式"""
    value_changed = Signal()

    def __init__(self, label: str, table_names: list[str], snapshots: list, parent=None):
        super().__init__(label, parent)
        self._snapshots = snapshots
        self._table_names = table_names
        self._image_path: str = ""
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 6, 4, 4)

        # --- 模式选择（三选一）---
        mode_row = QHBoxLayout()
        self.radio_manual = QRadioButton("手动")
        self.radio_snap = QRadioButton("快照")
        self.radio_image = QRadioButton("图片")
        self.radio_manual.setChecked(True)
        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self.radio_manual, 0)
        self._mode_group.addButton(self.radio_snap, 1)
        self._mode_group.addButton(self.radio_image, 2)
        self._mode_group.buttonClicked.connect(self._on_mode_changed)
        mode_row.addWidget(self.radio_manual)
        mode_row.addWidget(self.radio_snap)
        mode_row.addWidget(self.radio_image)
        mode_row.addStretch()
        lay.addLayout(mode_row)

        # --- 快照选择 ---
        self.cmb_snapshot = QComboBox()
        self.cmb_snapshot.addItem("-- 选择快照 --", -1)
        for i, snap in enumerate(self._snapshots):
            self.cmb_snapshot.addItem(f"{snap.caption} ({_CHART_LABELS.get(snap.chart_type, snap.chart_type)})", i)
        self.cmb_snapshot.currentIndexChanged.connect(lambda *a: self.value_changed.emit())
        self.cmb_snapshot.setVisible(False)
        lay.addWidget(self.cmb_snapshot)

        # --- 图片选择 ---
        self._image_widget = QWidget()
        iml = QVBoxLayout(self._image_widget)
        iml.setContentsMargins(0, 0, 0, 0)
        btn_pick_img = QPushButton("选择图片文件...")
        btn_pick_img.clicked.connect(self._on_pick_image)
        iml.addWidget(btn_pick_img)
        self._lbl_image = QLabel("未选择图片")
        self._lbl_image.setObjectName("hint")
        iml.addWidget(self._lbl_image)
        self._image_widget.setVisible(False)
        lay.addWidget(self._image_widget)

        # --- 手动配置区 ---
        self._manual_widget = QWidget()
        ml = QVBoxLayout(self._manual_widget)
        ml.setContentsMargins(0, 0, 0, 0)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("图表:"))
        self.cmb_chart = QComboBox()
        for k, v in _CHART_OPTIONS:
            self.cmb_chart.addItem(v, k)
        self.cmb_chart.currentIndexChanged.connect(lambda *a: self.value_changed.emit())
        r1.addWidget(self.cmb_chart)
        ml.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("数据:"))
        self.cmb_table = QComboBox()
        self.cmb_table.addItems(self._table_names)
        self.cmb_table.currentIndexChanged.connect(lambda *a: self.value_changed.emit())
        r2.addWidget(self.cmb_table)
        ml.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("标题:"))
        self.edit_title = QLineEdit()
        self.edit_title.setPlaceholderText("子图标题（可选）")
        self.edit_title.textChanged.connect(lambda *a: self.value_changed.emit())
        r3.addWidget(self.edit_title)
        ml.addLayout(r3)

        self.chk_points = QCheckBox("显示个体散点")
        self.chk_points.setChecked(True)
        self.chk_points.toggled.connect(lambda *a: self.value_changed.emit())
        ml.addWidget(self.chk_points)

        lay.addWidget(self._manual_widget)

    def _on_mode_changed(self, btn):
        """切换 手动/快照/图片 模式"""
        mode = self._mode_group.id(btn)
        self.cmb_snapshot.setVisible(mode == 1)
        self._image_widget.setVisible(mode == 2)
        self._manual_widget.setVisible(mode == 0)
        self.value_changed.emit()

    def _on_pick_image(self):
        """选择外部图片文件"""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择图片", "",
            "图片文件 (*.png *.jpg *.jpeg *.tif *.tiff *.bmp);;所有文件 (*)"
        )
        if path:
            self._image_path = path
            import os
            self._lbl_image.setText(f"已选择: {os.path.basename(path)}")
            self.value_changed.emit()

    @property
    def current_mode(self) -> int:
        """0=手动, 1=快照, 2=图片"""
        return self._mode_group.checkedId()

    @property
    def is_snapshot_mode(self) -> bool:
        return self.current_mode == 1

    @property
    def is_image_mode(self) -> bool:
        return self.current_mode == 2

    def to_cell(self) -> LayoutCell:
        if self.is_image_mode:
            return LayoutCell(
                chart_type="",  # 图片模式无需 chart_type，由 image_path 标识
                title=self.edit_title.text().strip(),
                image_path=self._image_path,
            )
        elif self.is_snapshot_mode:
            idx = self.cmb_snapshot.currentData()
            snap = self._snapshots[idx] if idx is not None and 0 <= idx < len(self._snapshots) else None
            if snap:
                return LayoutCell(
                    chart_type=snap.chart_type,
                    title=self.edit_title.text().strip(),
                    snapshot_index=idx,
                    show_points=snap.show_points,
                    error_type=snap.error_type,
                )
            return LayoutCell()
        else:
            chart_type = self.cmb_chart.currentData()
            return LayoutCell(
                chart_type=chart_type or "",
                table_name=self.cmb_table.currentText(),
                title=self.edit_title.text().strip(),
                show_points=self.chk_points.isChecked(),
            )

    def set_table_names(self, names: list[str]):
        self._table_names = names
        cur = self.cmb_table.currentText()
        self.cmb_table.blockSignals(True)
        self.cmb_table.clear()
        self.cmb_table.addItems(names)
        if cur in names:
            self.cmb_table.setCurrentText(cur)
        self.cmb_table.blockSignals(False)

    def set_snapshots(self, snapshots: list):
        """更新快照列表"""
        self._snapshots = snapshots
        cur_idx = self.cmb_snapshot.currentData()
        self.cmb_snapshot.blockSignals(True)
        self.cmb_snapshot.clear()
        self.cmb_snapshot.addItem("-- 选择快照 --", -1)
        for i, snap in enumerate(snapshots):
            self.cmb_snapshot.addItem(f"{snap.caption} ({_CHART_LABELS.get(snap.chart_type, snap.chart_type)})", i)
        if cur_idx is not None and 0 <= cur_idx < len(snapshots):
            self.cmb_snapshot.setCurrentIndex(cur_idx + 1)  # +1 for the placeholder
        self.cmb_snapshot.blockSignals(False)


class _PreviewCanvas(FigureCanvasQTAgg):
    """组合图预览画布"""
    def __init__(self, parent=None):
        self.figure = Figure(figsize=(10, 8), dpi=100)
        super().__init__(self.figure)
        self.setParent(parent)
        self.setMinimumHeight(400)


class LayoutPanel(QDialog):
    """组合图排版对话框"""

    def __init__(self, data_manager, theme_manager, parent=None):
        super().__init__(parent)
        self.data_manager = data_manager
        self.theme_manager = theme_manager
        self._composer: LayoutComposer | None = None
        self._cell_widgets: list[list[_CellWidget]] = []
        self._snapshots: list = []

        self.setWindowTitle("组合图排版")
        self.resize(1150, 740)
        self.setMinimumSize(950, 600)
        self._setup_ui()

    def set_snapshots(self, snapshots: list):
        """从 MainWindow 接收已拍摄的 LayoutSnapshot 列表"""
        self._snapshots = snapshots
        # 更新所有单元格控件的快照列表
        for row in self._cell_widgets:
            for cw in row:
                cw.set_snapshots(snapshots)

    def _setup_ui(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # ===== 左侧：配置面板 =====
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(6, 6, 6, 6)

        # 布局设置
        layout_grp = QGroupBox("布局设置")
        gl = QVBoxLayout(layout_grp)
        grid_row = QHBoxLayout()
        grid_row.addWidget(QLabel("行数:"))
        self.spin_rows = QSpinBox()
        self.spin_rows.setRange(1, 4); self.spin_rows.setValue(2)
        self.spin_rows.valueChanged.connect(self._on_grid_changed)
        grid_row.addWidget(self.spin_rows)
        grid_row.addWidget(QLabel("列数:"))
        self.spin_cols = QSpinBox()
        self.spin_cols.setRange(1, 4); self.spin_cols.setValue(2)
        self.spin_cols.valueChanged.connect(self._on_grid_changed)
        grid_row.addWidget(self.spin_cols)
        grid_row.addStretch()
        gl.addLayout(grid_row)

        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("宽:"))
        self.spin_width = QDoubleSpinBox()
        self.spin_width.setRange(6, 24); self.spin_width.setValue(12)
        self.spin_width.setSuffix(" in")
        size_row.addWidget(self.spin_width)
        size_row.addWidget(QLabel("高:"))
        self.spin_height = QDoubleSpinBox()
        self.spin_height.setRange(4, 18); self.spin_height.setValue(10)
        self.spin_height.setSuffix(" in")
        size_row.addWidget(self.spin_height)
        size_row.addStretch()
        gl.addLayout(size_row)

        title_row = QHBoxLayout()
        title_row.addWidget(QLabel("总标题:"))
        self.edit_super_title = QLineEdit()
        self.edit_super_title.setPlaceholderText("Figure 1")
        title_row.addWidget(self.edit_super_title)
        gl.addLayout(title_row)

        left_layout.addWidget(layout_grp)

        # 子图单元格网格
        cells_grp = QGroupBox("子图配置（每格切换快照/手动模式）")
        cells_grp.setSizePolicy(cells_grp.sizePolicy().horizontalPolicy(),
                                cells_grp.sizePolicy().verticalPolicy().Expanding)
        self._cells_layout = QGridLayout(cells_grp)
        self._cells_layout.setSpacing(4)
        left_layout.addWidget(cells_grp, stretch=1)

        btn_layout = QHBoxLayout()
        btn_preview = QPushButton("预览组合图")
        btn_preview.clicked.connect(self._on_preview)
        btn_preview.setMinimumHeight(32)
        btn_layout.addWidget(btn_preview)
        btn_export = QPushButton("导出组合图...")
        btn_export.clicked.connect(self._on_export)
        btn_export.setMinimumHeight(32)
        btn_layout.addWidget(btn_export)
        left_layout.addLayout(btn_layout)

        # ===== 右侧：预览区 + 快照列表 =====
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 4, 4, 4)

        self._canvas = _PreviewCanvas(self)
        right_layout.addWidget(self._canvas, stretch=2)

        # 快照列表
        snap_grp = QGroupBox("已拍摄的快照")
        snap_layout = QVBoxLayout(snap_grp)
        self._snap_list = QListWidget()
        self._snap_list.setMaximumHeight(80)
        self._snap_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        snap_layout.addWidget(self._snap_list)
        right_layout.addWidget(snap_grp)

        hint = QLabel("工作流: 主界面调图→拍摄快照 | 上传外部图片 | 手动配置 → 单元格选模式 → 预览 → 导出")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        right_layout.addWidget(hint)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([480, 660])

        main_layout = QVBoxLayout(self)
        main_layout.addWidget(splitter)

        self._rebuild_cell_grid()

    # ========================================
    # 单元格网格
    # ========================================

    def _rebuild_cell_grid(self):
        for r in range(len(self._cell_widgets)):
            for c in range(len(self._cell_widgets[r])):
                w = self._cell_widgets[r][c]
                self._cells_layout.removeWidget(w)
                w.deleteLater()

        n_rows = self.spin_rows.value()
        n_cols = self.spin_cols.value()
        table_names = self.data_manager.table_names
        panel_labels = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

        self._cell_widgets = []
        for r in range(n_rows):
            row_widgets = []
            for c in range(n_cols):
                label = f"{panel_labels[r * n_cols + c]}"
                cell_w = _CellWidget(label, table_names, self._snapshots)
                cell_w.value_changed.connect(self._on_cell_changed)
                self._cells_layout.addWidget(cell_w, r, c)
                row_widgets.append(cell_w)
            self._cell_widgets.append(row_widgets)

    def _update_table_names(self):
        names = self.data_manager.table_names
        for row in self._cell_widgets:
            for cw in row:
                cw.set_table_names(names)

    def _on_grid_changed(self, *_):
        self._rebuild_cell_grid()

    def _on_cell_changed(self):
        pass

    # ========================================
    # 预览 & 导出
    # ========================================

    def _refresh_snap_list(self):
        """更新右侧快照列表显示"""
        self._snap_list.clear()
        for snap in self._snapshots:
            label = _CHART_LABELS.get(snap.chart_type, snap.chart_type)
            item = QListWidgetItem(f"[{label}] {snap.caption}")
            self._snap_list.addItem(item)

    def _build_layout_config(self) -> LayoutConfig:
        n_rows = self.spin_rows.value()
        n_cols = self.spin_cols.value()
        layout = LayoutConfig(
            rows=n_rows, cols=n_cols,
            figure_width=self.spin_width.value(),
            figure_height=self.spin_height.value(),
            super_title=self.edit_super_title.text().strip(),
            snapshots=self._snapshots,
        )
        cells = []
        for r in range(n_rows):
            row_cells = []
            for c in range(n_cols):
                row_cells.append(self._cell_widgets[r][c].to_cell())
            cells.append(row_cells)
        layout.cells = cells
        return layout

    def _on_preview(self):
        self._update_table_names()
        self._refresh_snap_list()

        layout = self._build_layout_config()
        chart_config = self._build_chart_config()
        data_tables = {t.name: t for t in self.data_manager.tables}

        try:
            self._composer = LayoutComposer(layout, data_tables, chart_config)
            fig = self._composer.render()
            self._canvas.figure = fig
            self._canvas.draw_idle()
        except Exception as e:
            QMessageBox.warning(self, "渲染失败", str(e))

    def _build_chart_config(self):
        """从全局主题构建默认 ChartConfig（手动模式使用，快照模式用自己的 config）"""
        from bioplot.plots.base_chart import ChartConfig
        cfg = ChartConfig()
        theme = self.theme_manager.current
        if theme:
            for attr in ["color_palette", "font_size", "label_size", "title_size",
                         "line_width", "marker_size", "marker_style",
                         "spine_width", "error_cap_size", "error_line_width",
                         "grid_alpha", "grid_linestyle", "grid_color",
                         "tick_direction", "tick_length",
                         "spine_top_visible", "spine_right_visible",
                         "marker_edge_width", "marker_edge_color",
                         "individual_alpha", "legend_frame", "legend_position",
                         "legend_font_size"]:
                if hasattr(theme, attr):
                    setattr(cfg, attr, getattr(theme, attr))
            cfg.tick_size = theme.font_size - 1
            cfg.individual_jitter = 0.1
        return cfg

    def _on_export(self):
        if self._composer is None:
            QMessageBox.information(self, "提示", "请先点击'预览组合图'")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出组合图", "figure.pdf",
            "PDF (*.pdf);;PNG (*.png);;SVG (*.svg);;TIFF (*.tif)"
        )
        if not path:
            return
        ext = path.rsplit(".", 1)[-1].lower()
        fmt_map = {"pdf": "pdf", "png": "png", "svg": "svg", "tif": "tiff"}
        fmt = fmt_map.get(ext, "pdf")
        try:
            self._composer.export(path, fmt=fmt)
            QMessageBox.information(self, "成功", f"组合图已导出:\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))
