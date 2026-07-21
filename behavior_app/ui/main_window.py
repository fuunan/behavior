# -*- coding: utf-8 -*-
"""BehaviorApp v1.0.0 主窗口"""
import os, json
from PySide6.QtWidgets import (
    QMainWindow, QToolBar, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QFileDialog, QMessageBox,
    QDockWidget, QHeaderView, QAbstractItemView,
)
from PySide6.QtCore import Qt, QSize

from behavior_app.core.scanner import ProjectScanner
from behavior_app.core.aggregator import IndicatorAggregator
from behavior_app.models import Project
from behavior_app.ui.mouse_table import MouseTableWidget
from behavior_app.ui.operation_panel import OperationPanel


class MainWindow(QMainWindow):
    """1.0.0 主窗口 — 小鼠表格 + 工具栏 + 底栏操作面板"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("BehaviorApp v1.0.0 — 动物行为学分析平台")
        self.resize(1280, 800)
        self._project = Project()
        self._selected_mice = []  # [(mouse_id, mouse_dir), ...]

        self._build_toolbar()
        self._build_central()
        self._build_operation_panel()

    def _build_toolbar(self):
        tb = QToolBar("主工具栏")
        tb.setIconSize(QSize(20, 20))
        tb.setMovable(False)
        self.addToolBar(tb)

        tb.addWidget(QLabel("  项目: "))
        self._lbl_project = QLabel("未打开项目")
        self._lbl_project.setStyleSheet("font-weight:bold;")
        tb.addWidget(self._lbl_project)

        tb.addSeparator()

        btn_open = QPushButton("打开项目")
        btn_open.clicked.connect(self._open_project)
        tb.addWidget(btn_open)

        btn_new = QPushButton("新建项目")
        btn_new.clicked.connect(self._new_project)
        tb.addWidget(btn_new)

        tb.addSeparator()

        btn_add = QPushButton("添加鼠")
        btn_add.clicked.connect(self._add_mouse)
        tb.addWidget(btn_add)

        tb.addSeparator()

        tb.addWidget(QLabel("  行为类型: "))
        self._cmb_filter_type = QComboBox()
        self._cmb_filter_type.setFixedWidth(120)
        tb.addWidget(self._cmb_filter_type)

        tb.addWidget(QLabel("  状态: "))
        self._cmb_filter_status = QComboBox()
        self._cmb_filter_status.addItems(["全部", "已完成", "进行中", "未开始", "失败"])
        self._cmb_filter_status.setFixedWidth(100)
        tb.addWidget(self._cmb_filter_status)

    def _build_central(self):
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(4, 4, 4, 4)

        # 小鼠表格
        self._mouse_table = MouseTableWidget()
        self._mouse_table.selection_changed.connect(self._on_selection_changed)
        layout.addWidget(self._mouse_table)

        # 底部快捷操作栏
        btn_row = QHBoxLayout()
        self._lbl_selected = QLabel("未选中小鼠")
        btn_row.addWidget(self._lbl_selected)
        btn_row.addStretch()

        self._btn_split = QPushButton("分割")
        self._btn_split.clicked.connect(lambda: self._op_panel.show_panel("split"))
        btn_row.addWidget(self._btn_split)

        self._btn_track = QPushButton("追踪")
        self._btn_track.clicked.connect(lambda: self._op_panel.show_panel("track"))
        btn_row.addWidget(self._btn_track)

        self._btn_analyze = QPushButton("分析")
        self._btn_analyze.clicked.connect(lambda: self._op_panel.show_panel("analyze"))
        btn_row.addWidget(self._btn_analyze)

        self._btn_calib = QPushButton("标定")
        self._btn_calib.clicked.connect(lambda: self._op_panel.show_panel("calibrate"))
        btn_row.addWidget(self._btn_calib)

        self._btn_result = QPushButton("结果")
        self._btn_result.clicked.connect(lambda: self._op_panel.show_panel("result"))
        btn_row.addWidget(self._btn_result)

        layout.addLayout(btn_row)
        self.setCentralWidget(central)

    def _build_operation_panel(self):
        self._op_panel = OperationPanel(self)
        dock = QDockWidget("操作面板", self)
        dock.setWidget(self._op_panel)
        dock.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.RightDockWidgetArea)
        self.addDockWidget(Qt.BottomDockWidgetArea, dock)

    # ===== 项目操作 =====

    def _open_project(self):
        d = QFileDialog.getExistingDirectory(self, "打开项目文件夹")
        if not d:
            return
        self._load_project(d)

    def _new_project(self):
        d = QFileDialog.getExistingDirectory(self, "选择（或创建）项目文件夹")
        if not d:
            return
        os.makedirs(d, exist_ok=True)
        self._load_project(d)

    def _load_project(self, project_dir):
        """加载项目"""
        data = ProjectScanner.scan(project_dir)
        self._project = Project(
            project_dir=project_dir,
            experiment_types=data.get("experiment_types", []),
            experiment_names=data.get("experiment_names", []),
        )
        self._mouse_table.set_data(data)
        self._lbl_project.setText(os.path.basename(project_dir))
        self._op_panel.set_project_context(project_dir, data)

        # 更新过滤下拉
        self._cmb_filter_type.clear()
        self._cmb_filter_type.addItem("全部类型")
        for t in data.get("experiment_types", []):
            self._cmb_filter_type.addItem(t)

    def _add_mouse(self):
        if not self._project.project_dir:
            QMessageBox.warning(self, "提示", "请先打开或新建项目")
            return
        from PySide6.QtWidgets import QInputDialog
        mid, ok = QInputDialog.getText(self, "添加小鼠", "小鼠名称 (mouse_id):")
        if ok and mid.strip():
            mid = mid.strip()
            mouse_dir = os.path.join(self._project.project_dir, mid)
            if os.path.exists(mouse_dir):
                QMessageBox.warning(self, "错误", f"小鼠 {mid} 已存在")
                return
            os.makedirs(mouse_dir, exist_ok=True)
            default_data = {
                "mouse_id": mid,
                "metadata": {"cage": "", "sex": "", "genotype": "", "treatment": ""},
                "experiments": {},
            }
            ProjectScanner.write_mouse_json(mouse_dir, default_data)
            self._load_project(self._project.project_dir)

    def _on_selection_changed(self, selected_mice):
        """表格选中变化"""
        self._selected_mice = selected_mice
        if selected_mice:
            self._lbl_selected.setText(f"选中 {len(selected_mice)} 只小鼠")
            self._op_panel.set_selected_mice(selected_mice)
        else:
            self._lbl_selected.setText("未选中小鼠")

    def refresh_project(self):
        """刷新项目（重新扫描）"""
        if self._project.project_dir:
            self._load_project(self._project.project_dir)
