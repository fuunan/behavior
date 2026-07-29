# -*- coding: utf-8 -*-
"""BehaviorApp v1.0.0 主窗口 — 双 Tab + 底栏操作面板"""
import os, json
from PySide6.QtWidgets import (
    QMainWindow, QToolBar, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QFileDialog, QMessageBox,
    QDockWidget, QStackedWidget, QTabBar, QInputDialog, QTextEdit,
)
from PySide6.QtCore import Qt, QSize

from behavior_app.core.scanner import ProjectScanner
from behavior_app.core.commands import CommandExecutor
from behavior_app.ui.mouse_table import MouseTableWidget, ColonyTableWidget, ExperimentTableWidget
from behavior_app.ui.operation_panel import OperationPanel


class MainWindow(QMainWindow):
    """v1.0.0 主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("BehaviorApp v1.0.0")
        self.resize(1280, 800)
        self._project_dir = ""
        self._executor = None
        self._scan_data = None
        self._selected_mice = []

        self._build_top()
        self._build_central_stack()
        self._build_operation_panel()
        self._build_toolbar_colony()

    # ==================== 顶部 ====================

    def _build_top(self):
        self._tab_bar = QTabBar()
        self._tab_bar.addTab("鼠房管理")
        self._tab_bar.addTab("行为学实验")
        self._tab_bar.setCurrentIndex(0)
        self._tab_bar.currentChanged.connect(self._on_tab_changed)
        self._tab_bar.setStyleSheet("QTabBar::tab { padding: 8px 24px; font-size: 14px; }")

        self._toolbar = QToolBar("工具栏")
        self._toolbar.setIconSize(QSize(20, 20))
        self._toolbar.setMovable(False)
        self.addToolBar(self._toolbar)

        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        tl.addWidget(self._tab_bar)
        tl.addWidget(self._toolbar)
        self.setMenuWidget(top)

    def _build_toolbar_colony(self):
        tb = self._toolbar
        tb.clear()
        self._lbl_project = QLabel("未打开项目")
        self._lbl_project.setStyleSheet("font-weight:bold;")
        tb.addWidget(QLabel("  项目: "))
        tb.addWidget(self._lbl_project)
        tb.addSeparator()

        for text, fn in [("打开项目", self._open_project), ("新建项目", self._new_project)]:
            tb.addWidget(QPushButton(text, clicked=fn))
        tb.addSeparator()

        for text, fn in [("添加鼠", self._add_mouse), ("批量录入", self._batch_add_mice)]:
            tb.addWidget(QPushButton(text, clicked=fn))
        tb.addSeparator()

        for text, fn in [("改笼位", self._batch_change_cage),
                          ("改状态", self._batch_change_status),
                          ("添加事件", self._batch_add_life_event)]:
            tb.addWidget(QPushButton(text, clicked=fn))
        tb.addSeparator()

        tb.addWidget(QLabel("  品系:"))
        self._cmb_strain = QComboBox()
        self._cmb_strain.setFixedWidth(100)
        self._cmb_strain.currentTextChanged.connect(self._apply_colony_filter)
        tb.addWidget(self._cmb_strain)

        tb.addWidget(QLabel("  基因型:"))
        self._cmb_genotype = QComboBox()
        self._cmb_genotype.addItems(["全部", "WT", "HET", "KO", "HOM"])
        self._cmb_genotype.setFixedWidth(80)
        self._cmb_genotype.currentTextChanged.connect(self._apply_colony_filter)
        tb.addWidget(self._cmb_genotype)

        tb.addWidget(QLabel("  状态:"))
        self._cmb_status = QComboBox()
        self._cmb_status.addItems(["全部", "活跃", "配种中", "已处死", "已死亡"])
        self._cmb_status.setFixedWidth(80)
        self._cmb_status.currentTextChanged.connect(self._apply_colony_filter)
        tb.addWidget(self._cmb_status)

    def _build_toolbar_experiment(self):
        tb = self._toolbar
        tb.clear()
        self._lbl_project = QLabel("未打开项目")
        self._lbl_project.setStyleSheet("font-weight:bold;")
        tb.addWidget(QLabel("  项目: "))
        tb.addWidget(self._lbl_project)
        tb.addSeparator()

        for text, fn in [("打开项目", self._open_project), ("新建项目", self._new_project)]:
            tb.addWidget(QPushButton(text, clicked=fn))
        tb.addSeparator()
        tb.addWidget(QPushButton("添加鼠", clicked=self._add_mouse))
        tb.addSeparator()

        tb.addWidget(QLabel("  实验类型:"))
        self._cmb_filter_type = QComboBox()
        self._cmb_filter_type.setFixedWidth(100)
        tb.addWidget(self._cmb_filter_type)

        tb.addWidget(QLabel("  状态:"))
        self._cmb_filter_status = QComboBox()
        self._cmb_filter_status.addItems(["全部", "已完成", "进行中", "未开始"])
        self._cmb_filter_status.setFixedWidth(80)
        tb.addWidget(self._cmb_filter_status)

    # ==================== 中央视图栈 ====================

    def _build_central_stack(self):
        self._central_stack = QStackedWidget()

        # Tab 0: 鼠房管理
        cw = QWidget()
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(4, 4, 4, 4)
        self._colony_table = ColonyTableWidget()
        self._colony_table.selection_changed.connect(self._on_colony_selection)
        self._colony_table._table.cellDoubleClicked.connect(self._on_colony_cell_double_clicked)
        cl.addWidget(self._colony_table)

        self._lbl_dashboard = QLabel("")
        self._lbl_dashboard.setStyleSheet("background:#e8f5e9; padding:6px; font-size:12px;")
        cl.addWidget(self._lbl_dashboard)

        br = QHBoxLayout()
        self._lbl_colony_selected = QLabel("未选中小鼠")
        br.addWidget(self._lbl_colony_selected)
        br.addStretch()

        btn_go_exp = QPushButton("去做实验 →")
        btn_go_exp.clicked.connect(self._goto_experiment)
        br.addWidget(btn_go_exp)
        cl.addLayout(br)
        self._central_stack.addWidget(cw)

        # Tab 1: 行为学实验
        ew = QWidget()
        el = QVBoxLayout(ew)
        el.setContentsMargins(4, 4, 4, 4)
        self._exp_table = ExperimentTableWidget()
        self._exp_table.selection_changed.connect(self._on_experiment_selection)
        el.addWidget(self._exp_table)

        exp_br = QHBoxLayout()
        self._lbl_exp_selected = QLabel("未选中小鼠")
        exp_br.addWidget(self._lbl_exp_selected)
        exp_br.addStretch()

        for name, panel_key in [("分割", "split"), ("追踪", "track"),
                                  ("分析", "analyze"), ("标定", "calibrate"),
                                  ("结果", "result")]:
            btn = QPushButton(name)
            btn.clicked.connect(lambda checked, k=panel_key: self._op_panel.show_panel(k))
            exp_br.addWidget(btn)
        el.addLayout(exp_br)
        self._central_stack.addWidget(ew)

        self.setCentralWidget(self._central_stack)

    # ==================== 操作面板 ====================

    def _build_operation_panel(self):
        self._op_panel = OperationPanel(self)
        dock = QDockWidget("操作面板", self)
        dock.setWidget(self._op_panel)
        dock.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.RightDockWidgetArea)
        self.addDockWidget(Qt.BottomDockWidgetArea, dock)

    # ==================== Tab 切换 ====================

    def _on_tab_changed(self, idx):
        self._central_stack.setCurrentIndex(idx)
        if idx == 0:
            self._build_toolbar_colony()
        else:
            self._build_toolbar_experiment()

    # ==================== 项目操作 ====================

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
        self._executor = CommandExecutor(d)
        self._executor.init_project()
        self._load_project(d)

    def _load_project(self, project_dir):
        self._project_dir = project_dir
        self._executor = CommandExecutor(project_dir)

        # 扫描数据（dict 格式兼容 MouseTableWidget）
        data = ProjectScanner.scan_dict(project_dir)
        self._scan_data = data
        self._lbl_project.setText(os.path.basename(project_dir))

        # 填充鼠房管理表格
        self._colony_table.set_data(data)
        # 填充行为学实验表格
        self._exp_table.set_data(data)

        # 库存看板
        from collections import Counter
        strain_geno = Counter()
        status_cnt = Counter()
        for mdata in data.get("mice", {}).values():
            mj = mdata.get("mouse_json", {})
            key = f"{mj.get('strain','?')}/{mj.get('genotype','?')}"
            strain_geno[key] += 1
            status_cnt[mj.get("status", "active")] += 1
        parts = []
        for k, v in strain_geno.most_common():
            parts.append(f"{k}: {v}只")
        parts.append(f"| 活跃: {status_cnt.get('active',0)} | 配种: {status_cnt.get('breeding',0)}")
        self._lbl_dashboard.setText("  ".join(parts))

        # 更新实验 Tab 的过滤下拉
        self._cmb_filter_type.clear()
        self._cmb_filter_type.addItem("全部类型")
        for t in data.get("experiment_types", []):
            self._cmb_filter_type.addItem(t)

        # 更新品系下拉
        self._cmb_strain.blockSignals(True)
        self._cmb_strain.clear()
        self._cmb_strain.addItem("全部品系")
        strains = set()
        for mdata in data.get("mice", {}).values():
            s = mdata.get("mouse_json", {}).get("strain", "")
            if s:
                strains.add(s)
        for s in sorted(strains):
            self._cmb_strain.addItem(s)
        self._cmb_strain.blockSignals(False)

        # 传递上下文给操作面板
        self._op_panel.set_project_context(project_dir, data)

    # ==================== 鼠房管理表格 ====================

    def _apply_colony_filter(self):
        """应用鼠房筛选"""
        if not self._scan_data:
            return
        self._colony_table.set_data(self._scan_data)

    def _on_colony_selection(self, selected_mice):
        self._selected_mice = selected_mice
        if selected_mice:
            self._lbl_colony_selected.setText(f"选中 {len(selected_mice)} 只小鼠")
        else:
            self._lbl_colony_selected.setText("未选中小鼠")

    def _goto_experiment(self):
        """从鼠房管理跳转到行为学实验 Tab"""
        if not self._selected_mice:
            return
        self._tab_bar.setCurrentIndex(1)

    def _on_experiment_selection(self, selected_mice):
        self._selected_mice = selected_mice
        if selected_mice:
            self._lbl_exp_selected.setText(f"选中 {len(selected_mice)} 只小鼠")
            self._op_panel.set_selected_mice(selected_mice)
        else:
            self._lbl_exp_selected.setText("未选中小鼠")

    # ==================== 鼠操作 ====================

    def _add_mouse(self):
        if not self._executor:
            QMessageBox.warning(self, "提示", "请先打开或新建项目")
            return
        mid, ok = QInputDialog.getText(self, "添加小鼠", "小鼠名称 (mouse_id):")
        if ok and mid.strip():
            mid = mid.strip()
            try:
                self._executor.add_mouse(mid)
                self._load_project(self._project_dir)
            except FileExistsError:
                QMessageBox.warning(self, "错误", f"小鼠 {mid} 已存在")

    def _batch_add_mice(self):
        """批量录入：弹窗输入多行文本，每行一个 mouse_id"""
        if not self._executor:
            QMessageBox.warning(self, "提示", "请先打开或新建项目")
            return
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit
        dlg = QDialog(self)
        dlg.setWindowTitle("批量添加小鼠")
        dlg.resize(400, 300)
        dl = QVBoxLayout(dlg)
        dl.addWidget(QLabel("每行一个小鼠名称 (mouse_id):"))
        te = QPlainTextEdit()
        dl.addWidget(te)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        dl.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        for line in te.toPlainText().strip().splitlines():
            mid = line.strip()
            if mid and not os.path.exists(os.path.join(self._project_dir, mid)):
                try:
                    self._executor.add_mouse(mid)
                except Exception:
                    pass
        self._load_project(self._project_dir)

    def _batch_change_cage(self):
        """批量改笼位"""
        checked = self._colony_table.get_checked_mice()
        if not checked:
            QMessageBox.warning(self, "提示", "请先勾选要操作的小鼠")
            return
        from PySide6.QtWidgets import QInputDialog
        cage, ok = QInputDialog.getText(self, "批量改笼位", "请输入新笼位号:")
        if ok and cage.strip():
            updates = {mid: {"__cage_id": cage.strip()} for mid, _ in checked}
            self._executor.batch_update_mice(updates)
            self._load_project(self._project_dir)

    def _batch_change_status(self):
        """批量改状态"""
        checked = self._colony_table.get_checked_mice()
        if not checked:
            QMessageBox.warning(self, "提示", "请先勾选要操作的小鼠")
            return
        from PySide6.QtWidgets import QInputDialog
        status_map = {"活跃": "active", "配种中": "breeding", "已处死": "sacrificed", "已死亡": "died"}
        status, ok = QInputDialog.getItem(self, "批量改状态", "选择新状态:", list(status_map.keys()), 0, False)
        if ok and status:
            updates = {mid: {"__status": status_map[status]} for mid, _ in checked}
            self._executor.batch_update_mice(updates)
            self._load_project(self._project_dir)

    def _batch_add_life_event(self):
        """批量添加生命周期事件"""
        checked = self._colony_table.get_checked_mice()
        if not checked:
            QMessageBox.warning(self, "提示", "请先勾选要操作的小鼠")
            return
        # 弹窗：日期 + 事件类型 + 详情
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QComboBox
        from datetime import date
        dlg = QDialog(self)
        dlg.setWindowTitle("批量添加生命周期事件")
        fl = QFormLayout(dlg)
        date_edit = QLineEdit(date.today().isoformat())
        fl.addRow("日期:", date_edit)
        event_cmb = QComboBox()
        event_cmb.addItems(["出生", "离乳", "基因鉴定", "进入实验", "处死", "死亡", "其他"])
        event_cmb.setEditable(True)
        fl.addRow("事件:", event_cmb)
        detail_edit = QLineEdit()
        fl.addRow("详情:", detail_edit)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        fl.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        life_event = {"date": date_edit.text().strip(), "event": event_cmb.currentText().strip(), "detail": detail_edit.text().strip()}
        updates = {mid: {"__add_life_event": life_event} for mid, _ in checked}
        self._executor.batch_update_mice(updates)
        self._load_project(self._project_dir)

    def _on_colony_cell_double_clicked(self, row, col):
        from behavior_app.ui.dialogs.mouse_detail import MouseDetailDialog
        mouse_ids = sorted(self._scan_data.get("mice", {}).keys()) if self._scan_data else []
        if row >= len(mouse_ids):
            return
        mid = mouse_ids[row]
        dlg = MouseDetailDialog(mid, self._project_dir, self._executor, self)
        if dlg.exec() == QDialog.Accepted:
            self._load_project(self._project_dir)

    def refresh_project(self):
        if self._project_dir:
            self._load_project(self._project_dir)

    @property
    def project_dir(self):
        return self._project_dir
