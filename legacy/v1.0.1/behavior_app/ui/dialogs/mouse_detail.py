# -*- coding: utf-8 -*-
"""鼠详情对话框 — 双击鼠房管理表格行时弹出"""

import os

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLabel, QLineEdit, QComboBox, QTableWidget, QTableWidgetItem,
    QPushButton, QDialogButtonBox, QMessageBox, QInputDialog, QHeaderView,
    QScrollArea, QWidget
)
from PySide6.QtCore import Qt

from behavior_app.core.scanner import ProjectScanner


class MouseDetailDialog(QDialog):
    """鼠详情面板：基本信息、父母信息、生命周期事件、实验历史"""

    STATUS_OPTIONS = ["active", "breeding", "sacrificed", "died"]

    def __init__(self, mouse_id, project_dir, executor, parent=None):
        super().__init__(parent)
        self.mouse_id = mouse_id
        self.project_dir = project_dir
        self._executor = executor
        self._mouse_data = None
        self._load_data()
        self._build_ui()

    # ==================== 数据加载 ====================

    def _load_data(self):
        mouse_dir = os.path.join(self.project_dir, self.mouse_id)
        self._mouse_data = ProjectScanner.read_mouse_json(mouse_dir)

    def _field(self, key, default=""):
        return self._mouse_data.get(key, default)

    # ==================== UI 构建 ====================

    def _build_ui(self):
        self.setWindowTitle(f"鼠详情 — {self.mouse_id}")
        self.resize(600, 700)

        # 主布局：滚动区域 + 底部按钮
        main_layout = QVBoxLayout(self)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setSpacing(12)

        # 基本信息区
        scroll_layout.addWidget(self._build_basic_info())
        # 父母信息区
        scroll_layout.addWidget(self._build_parents())
        # 生命周期事件区
        scroll_layout.addWidget(self._build_life_events())
        # 实验历史区
        scroll_layout.addWidget(self._build_experiment_history())
        scroll_layout.addStretch()

        scroll.setWidget(scroll_widget)
        main_layout.addWidget(scroll)

        # 底部按钮
        main_layout.addWidget(self._build_buttons())

    def _build_basic_info(self):
        group = QGroupBox("基本信息")
        form = QFormLayout(group)
        form.setSpacing(6)

        # mouse_id（只读）
        self._edit_mouse_id = QLineEdit(self.mouse_id)
        self._edit_mouse_id.setReadOnly(True)
        self._edit_mouse_id.setStyleSheet("background:#f0f0f0;")
        form.addRow("鼠标识符:", self._edit_mouse_id)

        # ear_tag
        self._edit_ear_tag = QLineEdit(self._field("ear_tag"))
        form.addRow("耳标:", self._edit_ear_tag)

        # strain（可编辑 QComboBox）
        self._cmb_strain = QComboBox()
        self._cmb_strain.setEditable(True)
        self._cmb_strain.addItem(self._field("strain"))
        self._cmb_strain.setCurrentText(self._field("strain"))
        form.addRow("品系:", self._cmb_strain)

        # sex
        self._cmb_sex = QComboBox()
        self._cmb_sex.addItems(["", "M", "F"])
        self._cmb_sex.setCurrentText(self._field("sex"))
        form.addRow("性别:", self._cmb_sex)

        # genotype
        self._edit_genotype = QLineEdit(self._field("genotype"))
        form.addRow("基因型:", self._edit_genotype)

        # birth_date
        self._edit_birth_date = QLineEdit(self._field("birth_date"))
        form.addRow("出生日期:", self._edit_birth_date)

        # wean_date
        self._edit_wean_date = QLineEdit(self._field("wean_date"))
        form.addRow("离乳日期:", self._edit_wean_date)

        # cage_id
        self._edit_cage_id = QLineEdit(self._field("cage_id"))
        form.addRow("笼号:", self._edit_cage_id)

        # status（可编辑 QComboBox）
        self._cmb_status = QComboBox()
        self._cmb_status.setEditable(True)
        self._cmb_status.addItems(self.STATUS_OPTIONS)
        self._cmb_status.setCurrentText(self._field("status", "active"))
        form.addRow("状态:", self._cmb_status)

        return group

    def _build_parents(self):
        group = QGroupBox("父母信息")
        form = QFormLayout(group)
        form.setSpacing(6)

        parents = self._field("parents", {})

        self._edit_sire = QLineEdit(parents.get("sire", ""))
        form.addRow("父本 (sire):", self._edit_sire)

        self._edit_dam = QLineEdit(parents.get("dam", ""))
        form.addRow("母本 (dam):", self._edit_dam)

        self._edit_litter_id = QLineEdit(parents.get("litter_id", ""))
        form.addRow("窝 ID:", self._edit_litter_id)

        return group

    def _build_life_events(self):
        group = QGroupBox("生命周期事件")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)

        # 表格
        self._life_table = QTableWidget()
        self._life_table.setColumnCount(3)
        self._life_table.setHorizontalHeaderLabels(["日期", "事件", "详情"])
        self._life_table.setAlternatingRowColors(True)
        self._life_table.setSelectionBehavior(QTableWidget.SelectRows)
        self._life_table.horizontalHeader().setStretchLastSection(True)
        self._life_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._life_table.verticalHeader().setVisible(False)

        self._refresh_life_events_table()

        layout.addWidget(self._life_table)

        # 按钮行
        btn_layout = QHBoxLayout()
        btn_add = QPushButton("添加事件")
        btn_add.clicked.connect(self._add_life_event)
        btn_layout.addWidget(btn_add)

        btn_del = QPushButton("删除选中事件")
        btn_del.clicked.connect(self._delete_life_event)
        btn_layout.addWidget(btn_del)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        return group

    def _refresh_life_events_table(self):
        events = self._mouse_data.get("life_events", [])
        table = self._life_table
        table.setRowCount(len(events))
        for i, evt in enumerate(events):
            table.setItem(i, 0, QTableWidgetItem(evt.get("date", "")))
            table.setItem(i, 1, QTableWidgetItem(evt.get("event", "")))
            table.setItem(i, 2, QTableWidgetItem(evt.get("detail", "")))

    def _add_life_event(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("添加生命周期事件")
        dlg.setMinimumWidth(350)
        fl = QFormLayout(dlg)

        edit_date = QLineEdit()
        fl.addRow("日期 (YYYY-MM-DD):", edit_date)

        edit_event = QLineEdit()
        fl.addRow("事件:", edit_event)

        edit_detail = QLineEdit()
        fl.addRow("详情:", edit_detail)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        fl.addRow(bb)

        if dlg.exec() != QDialog.Accepted:
            return

        date_text = edit_date.text().strip()
        event_text = edit_event.text().strip()
        if not date_text or not event_text:
            QMessageBox.warning(self, "提示", "日期和事件不能为空")
            return

        detail_text = edit_detail.text().strip()
        self._executor.add_life_event(self.mouse_id, date_text, event_text, detail_text)
        self._load_data()
        self._refresh_life_events_table()

    def _delete_life_event(self):
        rows = set()
        for idx in self._life_table.selectionModel().selectedRows():
            rows.add(idx.row())
        if not rows:
            QMessageBox.information(self, "提示", "请先选择要删除的事件")
            return

        reply = QMessageBox.question(
            self, "确认删除", f"确定要删除 {len(rows)} 个事件吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        events = self._mouse_data.get("life_events", [])
        for row_idx in sorted(rows, reverse=True):
            if row_idx < len(events):
                events.pop(row_idx)

        self._mouse_data["life_events"] = events
        self._executor.update_mouse(self.mouse_id, {"life_events": events})
        self._refresh_life_events_table()

    def _build_experiment_history(self):
        group = QGroupBox("实验历史")
        layout = QVBoxLayout(group)
        layout.setSpacing(4)

        self._exp_table = QTableWidget()
        self._exp_table.setColumnCount(6)
        self._exp_table.setHorizontalHeaderLabels(["实验名", "类型", "日期", "分割", "追踪", "分析"])
        self._exp_table.setAlternatingRowColors(True)
        self._exp_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._exp_table.setSelectionBehavior(QTableWidget.SelectRows)
        self._exp_table.horizontalHeader().setStretchLastSection(True)
        self._exp_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._exp_table.verticalHeader().setVisible(False)

        self._refresh_experiment_table()

        layout.addWidget(self._exp_table)
        return group

    def _refresh_experiment_table(self):
        experiments = self._mouse_data.get("experiments", {})
        table = self._exp_table
        table.setRowCount(len(experiments))
        for i, (ename, edata) in enumerate(sorted(experiments.items())):
            table.setItem(i, 0, QTableWidgetItem(ename))
            table.setItem(i, 1, QTableWidgetItem(edata.get("type", "")))
            table.setItem(i, 2, QTableWidgetItem(edata.get("date", "")))

            status = edata.get("status", {})
            for j, key in enumerate(["split", "tracked", "analyzed"]):
                text = "✓" if status.get(key, False) else "✗"
                table.setItem(i, 3 + j, QTableWidgetItem(text))

    def _build_buttons(self):
        btn_layout = QHBoxLayout()

        btn_save = QPushButton("保存")
        btn_save.clicked.connect(self._on_save)
        btn_layout.addWidget(btn_save)

        btn_layout.addStretch()

        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_cancel)

        return btn_layout

    # ==================== 保存 ====================

    def _on_save(self):
        updates = {
            "ear_tag": self._edit_ear_tag.text().strip(),
            "strain": self._cmb_strain.currentText().strip(),
            "sex": self._cmb_sex.currentText(),
            "genotype": self._edit_genotype.text().strip(),
            "birth_date": self._edit_birth_date.text().strip(),
            "wean_date": self._edit_wean_date.text().strip(),
            "cage_id": self._edit_cage_id.text().strip(),
            "status": self._cmb_status.currentText().strip(),
            "parents": {
                "sire": self._edit_sire.text().strip(),
                "dam": self._edit_dam.text().strip(),
                "litter_id": self._edit_litter_id.text().strip(),
            },
        }
        # 保留未被修改的 life_events（已在删除时同步）
        updates["life_events"] = self._mouse_data.get("life_events", [])

        try:
            self._executor.update_mouse(self.mouse_id, updates)
            self.accept()
        except Exception as e:
            QMessageBox.warning(self, "保存失败", str(e))
