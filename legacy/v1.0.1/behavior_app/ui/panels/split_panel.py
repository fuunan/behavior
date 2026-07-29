# -*- coding: utf-8 -*-
"""分割面板 — 选 raw 视频 + 象限分配 → 分割到各鼠文件夹"""
import os, glob
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QLabel, QComboBox, QTableWidget, QTableWidgetItem,
    QFileDialog, QMessageBox, QProgressBar,
)
from PySide6.QtCore import Qt
from behavior_app.models import BatchAssignment


class SplitPanel(QWidget):
    """分割面板"""

    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        self._project_dir = ""
        self._scan_data = None
        self._selected_mice = []
        self._raw_videos = []  # [(path, basename), ...]
        self._assignments = []  # list of BatchAssignment

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # Raw 视频选择
        g1 = QGroupBox("原始合并视频")
        g1l = QVBoxLayout(g1)
        btn_h = QHBoxLayout()
        btn_add = QPushButton("添加视频")
        btn_add.clicked.connect(self._add_videos)
        btn_h.addWidget(btn_add)
        btn_clear = QPushButton("清空")
        btn_clear.clicked.connect(self._clear_videos)
        btn_h.addWidget(btn_clear)
        btn_h.addStretch()
        g1l.addLayout(btn_h)
        self._lbl_videos = QLabel("未选择视频")
        self._lbl_videos.setStyleSheet("color:#666;")
        g1l.addWidget(self._lbl_videos)
        layout.addWidget(g1)

        # 象限分配表
        g2 = QGroupBox("象限分配（视频 → 鼠 → 实验）")
        g2l = QVBoxLayout(g2)
        self._assign_table = QTableWidget()
        self._assign_table.setColumnCount(4)
        self._assign_table.setHorizontalHeaderLabels(["视频", "象限", "分配给小鼠", "实验名"])
        self._assign_table.setAlternatingRowColors(True)
        g2l.addWidget(self._assign_table)

        # 实验名 + 自动分配
        alloc_h = QHBoxLayout()
        alloc_h.addWidget(QLabel("实验名:"))
        self._exp_name = QComboBox()
        self._exp_name.setEditable(True)
        self._exp_name.setMinimumWidth(150)
        alloc_h.addWidget(self._exp_name)
        alloc_h.addWidget(QLabel("行为类型:"))
        self._cmb_paradigm = QComboBox()
        self._cmb_paradigm.addItems(["OF", "NOR", "EPM", "3CT"])
        alloc_h.addWidget(self._cmb_paradigm)
        alloc_h.addStretch()
        g2l.addLayout(alloc_h)

        btn_alloc = QPushButton("自动分配（按象限号对应选中鼠顺序）")
        btn_alloc.clicked.connect(self._auto_assign)
        g2l.addWidget(btn_alloc)
        layout.addWidget(g2)

        # 进度 + 按钮
        self._pbar = QProgressBar()
        self._pbar.setVisible(False)
        layout.addWidget(self._pbar)

        btn_h2 = QHBoxLayout()
        btn_go = QPushButton("开始分割")
        btn_go.setStyleSheet("background:#2196F3;color:white;font-weight:bold;padding:8px;")
        btn_go.clicked.connect(self._run_split)
        btn_h2.addStretch()
        btn_h2.addWidget(btn_go)
        layout.addLayout(btn_h2)
        layout.addStretch()

    def set_project_context(self, project_dir, scan_data):
        self._project_dir = project_dir
        self._scan_data = scan_data
        # 更新实验名下拉
        self._exp_name.clear()
        for ename in scan_data.get("experiment_names", []):
            self._exp_name.addItem(ename)

    def set_selected_mice(self, mice):
        self._selected_mice = mice

    def refresh(self):
        pass

    def _add_videos(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择原始视频", "", "Videos (*.avi *.mp4)")
        for f in files:
            self._raw_videos.append((f, os.path.basename(f)))
        # 设为实验名候选
        if self._raw_videos and self._exp_name.count() == 0:
            from datetime import date
            default = f"{self._cmb_paradigm.currentText()}_{date.today().strftime('%Y%m%d')}"
            self._exp_name.setEditText(default)
        self._lbl_videos.setText("\n".join(b for _, b in self._raw_videos))

    def _clear_videos(self):
        self._raw_videos = []
        self._assignments = []
        self._assign_table.setRowCount(0)
        self._lbl_videos.setText("未选择视频")

    def _auto_assign(self):
        """按象限号 1-4 依次对应选中的鼠，跳过空象限"""
        if not self._raw_videos or not self._selected_mice:
            return
        exp_name = self._exp_name.currentText().strip()
        if not exp_name:
            exp_name = self._exp_name.lineEdit().text().strip() if hasattr(self._exp_name, 'lineEdit') else ""
        if not exp_name:
            QMessageBox.warning(self, "错误", "请输入实验名称")
            return

        mice = [m[0] for m in self._selected_mice]  # mouse_id 列表
        self._assignments = []
        table = self._assign_table
        table.setRowCount(0)

        row = 0
        mouse_idx = 0
        for vpath, vname in self._raw_videos:
            for q in range(1, 5):  # 象限 1-4
                if mouse_idx < len(mice):
                    a = BatchAssignment(
                        raw_video=vpath,
                        quadrant=q,
                        mouse_id=mice[mouse_idx],
                        experiment_name=exp_name,
                    )
                    self._assignments.append(a)
                    table.insertRow(row)
                    table.setItem(row, 0, QTableWidgetItem(vname))
                    table.setItem(row, 1, QTableWidgetItem(str(q)))
                    table.setItem(row, 2, QTableWidgetItem(mice[mouse_idx]))
                    table.setItem(row, 3, QTableWidgetItem(exp_name))
                    mouse_idx += 1
                    row += 1
                else:
                    break  # 鼠不够了

        table.resizeColumnsToContents()

    def _run_split(self):
        if not self._assignments:
            QMessageBox.warning(self, "提示", "请先添加视频并完成分配")
            return

        exp_name = self._exp_name.currentText().strip()
        if not exp_name:
            exp_name = self._exp_name.lineEdit().text().strip()

        executor = self._main._executor
        if not executor:
            QMessageBox.warning(self, "错误", "请先打开项目")
            return

        # 创建实验批次
        mice = list(set(a.mouse_id for a in self._assignments))
        paradigm = self._cmb_paradigm.currentText()
        executor.create_batch(mice, exp_name, paradigm)

        # 执行分割
        self._pbar.setVisible(True)
        self._pbar.setMaximum(len(self._assignments))
        self._pbar.setValue(0)

        try:
            results = executor.split_and_assign(self._assignments, exp_name)
            self._pbar.setValue(self._pbar.maximum())
            QMessageBox.information(self, "完成",
                f"分割完成! {len(results)} 个视频 → {len(mice)} 只鼠")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"分割失败: {e}")
        finally:
            self._pbar.setVisible(False)

        # 刷新项目
        self._main.refresh_project()
