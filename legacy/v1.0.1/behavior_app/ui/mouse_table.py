# -*- coding: utf-8 -*-
"""小鼠表格 — QTableWidget 自定义"""
import os
from datetime import date
from PySide6.QtWidgets import (
    QWidget, QTableWidget, QTableWidgetItem, QCheckBox,
    QHeaderView, QAbstractItemView, QVBoxLayout,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor


class MouseTableWidget(QWidget):
    """基类：通用 checkbox、selection、cellChanged 逻辑"""
    selection_changed = Signal(list)  # [(mouse_id, mouse_dir), ...]

    META_COLS = ["", "名称", "笼号", "性别", "基因型", "处理"]

    def __init__(self):
        super().__init__()
        self._data = None
        self._project_dir = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._table = QTableWidget()
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.verticalHeader().setVisible(False)
        self._table.cellChanged.connect(self._on_cell_changed)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self._table)

    # ==================== 通用逻辑 ====================

    def set_data(self, scan_data):
        """从 ProjectScanner.scan() 结果填充表格（实验表格默认实现）"""
        self._data = scan_data
        self._project_dir = scan_data.get("_project_dir", "")
        mice = scan_data.get("mice", {})
        expt_names = scan_data.get("experiment_names", [])

        table = self._table
        table.blockSignals(True)
        table.clear()

        total_cols = len(self.META_COLS) + len(expt_names)
        table.setColumnCount(total_cols)
        headers = self.META_COLS + [self._format_expt_header(n) for n in expt_names]
        table.setHorizontalHeaderLabels(headers)

        mouse_ids = sorted(mice.keys())
        table.setRowCount(len(mouse_ids))

        for i, mid in enumerate(mouse_ids):
            mdata = mice[mid]
            meta = mdata.get("mouse_json", {}).get("metadata", {})

            # Checkbox 列
            cb = QCheckBox()
            cb.stateChanged.connect(lambda s, r=i: self._on_checkbox(r, s))
            table.setCellWidget(i, 0, cb)

            # 名称
            table.setItem(i, 1, QTableWidgetItem(mid))

            # metadata 列
            table.setItem(i, 2, QTableWidgetItem(meta.get("cage", "")))
            table.setItem(i, 3, QTableWidgetItem(meta.get("sex", "")))
            table.setItem(i, 4, QTableWidgetItem(meta.get("genotype", "")))
            table.setItem(i, 5, QTableWidgetItem(meta.get("treatment", "")))

            # 实验状态列
            experiments = mdata.get("experiments", {})
            for j, ename in enumerate(expt_names):
                exp = experiments.get(ename, {})
                status = exp.get("status", {})
                text = self._status_text(status)
                item = QTableWidgetItem(text)
                item.setForeground(self._status_color(status))
                item.setToolTip(f"{ename}: {text}")
                table.setItem(i, len(self.META_COLS) + j, item)

        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)
        table.blockSignals(False)

    def _format_expt_header(self, ename):
        """OF_20260701 → OF 0701"""
        parts = ename.split('_')
        if len(parts) == 2:
            return f"{parts[0]} {parts[1][4:]}/{parts[1][:4]}"
        return ename

    def _status_text(self, status):
        if not status:
            return "—"
        s = status.get("split", False)
        t = status.get("tracked", False)
        a = status.get("analyzed", False)
        if a:
            return "✅ 完成"
        if t:
            return "⏳ 待分析"
        if s:
            return "📹 已分割"
        return "—"

    def _status_color(self, status):
        if status.get("analyzed", False):
            return QColor("#4CAF50")
        if status.get("tracked", False):
            return QColor("#FF9800")
        if status.get("split", False):
            return QColor("#2196F3")
        return QColor("#9E9E9E")

    def get_checked_mice(self):
        """获取所有勾选的小鼠列表"""
        mice = []
        table = self._table
        mouse_ids = sorted(self._data.get("mice", {}).keys()) if self._data else []
        for i in range(table.rowCount()):
            cb = table.cellWidget(i, 0)
            if cb and cb.isChecked():
                mid = mouse_ids[i] if i < len(mouse_ids) else ""
                mouse_dir = os.path.join(self._project_dir, mid) if self._project_dir else mid
                mice.append((mid, mouse_dir))
        return mice

    def _on_checkbox(self, row, state):
        """复选框状态变化"""
        self._emit_selection()

    def _on_selection_changed(self):
        self._emit_selection()

    def _on_cell_changed(self, row, col):
        """metadata 列编辑后保存到 mouse.json（实验表格）"""
        if not self._data or not self._project_dir:
            return
        # 只在 metadata 列（2-5）保存
        if col < 2 or col > 5:
            return
        mouse_ids = sorted(self._data.get("mice", {}).keys())
        if row >= len(mouse_ids):
            return
        mid = mouse_ids[row]
        mouse_dir = os.path.join(self._project_dir, mid)

        from behavior_app.core.scanner import ProjectScanner
        data = ProjectScanner.read_mouse_json(mouse_dir)
        meta_keys = ["cage", "sex", "genotype", "treatment"]
        key = meta_keys[col - 2]
        item = self._table.item(row, col)
        if item:
            data.setdefault("metadata", {})[key] = item.text().strip()
        ProjectScanner.write_mouse_json(mouse_dir, data)

    def _emit_selection(self):
        self.selection_changed.emit(self.get_checked_mice())


class ColonyTableWidget(MouseTableWidget):
    """鼠房管理表格子类"""

    COLONY_COLS = ["", "耳标", "名称", "品系", "基因型", "性别", "笼位", "年龄", "状态", "实验数"]
    _COLONY_META_MAP = {
        1: "ear_tag",
        3: "strain",
        4: "genotype",
        5: "sex",
        6: "cage_id",
        8: "status",
    }

    def set_data(self, scan_data):
        """鼠房管理表格专用数据填充"""
        self._data = scan_data
        self._project_dir = scan_data.get("_project_dir", "")
        mice = scan_data.get("mice", {})

        table = self._table
        table.blockSignals(True)
        table.clear()
        table.setColumnCount(len(self.COLONY_COLS))
        table.setHorizontalHeaderLabels(self.COLONY_COLS)

        mouse_ids = sorted(mice.keys())
        table.setRowCount(len(mouse_ids))

        for i, mid in enumerate(mouse_ids):
            mdata = mice[mid]
            mj = mdata.get("mouse_json", {})

            # Checkbox
            cb = QCheckBox()
            cb.stateChanged.connect(lambda s, r=i: self._on_checkbox(r, s))
            table.setCellWidget(i, 0, cb)

            # 耳标
            table.setItem(i, 1, QTableWidgetItem(mj.get("ear_tag", "")))

            # 名称 (mouse_id)
            table.setItem(i, 2, QTableWidgetItem(mid))

            # 品系
            table.setItem(i, 3, QTableWidgetItem(mj.get("strain", "")))

            # 基因型
            table.setItem(i, 4, QTableWidgetItem(mj.get("genotype", "")))

            # 性别
            table.setItem(i, 5, QTableWidgetItem(mj.get("sex", "")))

            # 笼位
            table.setItem(i, 6, QTableWidgetItem(mj.get("cage_id", "")))

            # 年龄
            birth = mj.get("birth_date", "")
            age_str = ""
            if birth:
                try:
                    bd = date.fromisoformat(birth)
                    age_str = f"{(date.today() - bd).days}天"
                except Exception:
                    pass
            table.setItem(i, 7, QTableWidgetItem(age_str))

            # 状态
            status = mj.get("status", "active")
            status_map = {"active": "活跃", "breeding": "配种中", "sacrificed": "已处死", "died": "已死亡"}
            table.setItem(i, 8, QTableWidgetItem(status_map.get(status, status)))

            # 实验数
            n_exps = len(mdata.get("experiments", {}))
            table.setItem(i, 9, QTableWidgetItem(str(n_exps)))

        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)
        table.blockSignals(False)

    def _on_cell_changed(self, row, col):
        """鼠房表格 metadata 列编辑后保存到 mouse.json"""
        if not self._data or not self._project_dir:
            return
        if col not in self._COLONY_META_MAP:
            return
        mouse_ids = sorted(self._data.get("mice", {}).keys())
        if row >= len(mouse_ids):
            return
        mid = mouse_ids[row]
        mouse_dir = os.path.join(self._project_dir, mid)

        from behavior_app.core.scanner import ProjectScanner
        data = ProjectScanner.read_mouse_json(mouse_dir)
        key = self._COLONY_META_MAP[col]
        item = self._table.item(row, col)
        if item:
            data.setdefault("metadata", {})[key] = item.text().strip()
        ProjectScanner.write_mouse_json(mouse_dir, data)


class ExperimentTableWidget(MouseTableWidget):
    """行为学实验表格子类 — 继承父类 META_COLS 和 set_data 逻辑"""
    pass
