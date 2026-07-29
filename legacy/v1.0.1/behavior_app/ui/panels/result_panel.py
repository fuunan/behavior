# -*- coding: utf-8 -*-
"""结果面板 — 跨批次聚合表 + 导出"""
import os
import matplotlib
matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QTableWidget, QTableWidgetItem,
    QFileDialog, QMessageBox, QCheckBox, QSplitter, QStackedWidget,
)
from PySide6.QtCore import Qt


class ResultPanel(QWidget):
    """结果面板"""

    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        self._project_dir = ""
        self._scan_data = None
        self._combined_df = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # ── 上半部分：控件区 ──
        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)

        # 实验选择
        hh = QHBoxLayout()
        hh.addWidget(QLabel("选择实验批次:"))
        self._exp_checkboxes = QWidget()
        self._exp_checkbox_layout = QVBoxLayout(self._exp_checkboxes)
        self._exp_checkbox_layout.setContentsMargins(0, 0, 0, 0)
        hh.addWidget(self._exp_checkboxes, 1)

        hh.addWidget(QLabel(" 导出:"))
        btn_export = QPushButton("导出 CSV")
        btn_export.clicked.connect(self._export_csv)
        hh.addWidget(btn_export)
        btn_tidy = QPushButton("导出 Tidy 格式")
        btn_tidy.clicked.connect(self._export_tidy)
        hh.addWidget(btn_tidy)
        top_layout.addLayout(hh)

        # 汇总表格
        self._table = QTableWidget()
        self._table.setAlternatingRowColors(True)
        top_layout.addWidget(self._table, 1)

        # 刷新按钮
        btn_refresh = QPushButton("刷新结果")
        btn_refresh.clicked.connect(self._load_results)
        top_layout.addWidget(btn_refresh)

        # ── 下半部分：图表区 ──
        chart_widget = QWidget()
        chart_layout = QVBoxLayout(chart_widget)
        chart_layout.setContentsMargins(0, 0, 0, 0)

        # 图表类型选择按钮
        chart_btn_layout = QHBoxLayout()
        btn_bar = QPushButton("柱状图 (均值±SEM)")
        btn_bar.clicked.connect(self._show_bar_chart)
        chart_btn_layout.addWidget(btn_bar)
        btn_box = QPushButton("箱线图")
        btn_box.clicked.connect(self._show_box_chart)
        chart_btn_layout.addWidget(btn_box)
        chart_btn_layout.addStretch()
        chart_layout.addLayout(chart_btn_layout)

        # Canvas 占位
        self._chart_placeholder = QLabel('点击"刷新结果"后，选择图表类型查看')
        self._chart_placeholder.setAlignment(Qt.AlignCenter)
        self._chart_placeholder.setStyleSheet("color:#999; padding:20px;")
        chart_layout.addWidget(self._chart_placeholder)

        self._chart_stack = QStackedWidget()
        self._chart_stack.addWidget(self._chart_placeholder)
        chart_layout.addWidget(self._chart_stack)

        # ── QSplitter 分割上下 ──
        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(top_widget)
        splitter.addWidget(chart_widget)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)

        self._checkboxes = {}  # {exp_name: QCheckBox}

    def set_project_context(self, project_dir, scan_data):
        self._project_dir = project_dir
        self._scan_data = scan_data
        self._build_exp_checkboxes()

    def set_selected_mice(self, mice):
        pass

    def refresh(self):
        self._build_exp_checkboxes()

    def _build_exp_checkboxes(self):
        """构建实验批次勾选框"""
        # 清理
        for cb in self._checkboxes.values():
            self._exp_checkbox_layout.removeWidget(cb)
            cb.deleteLater()
        self._checkboxes.clear()

        if not self._scan_data:
            return

        for ename in self._scan_data.get("experiment_names", []):
            cb = QCheckBox(ename)
            self._checkboxes[ename] = cb
            self._exp_checkbox_layout.addWidget(cb)

    def _get_checked_experiments(self):
        return [name for name, cb in self._checkboxes.items() if cb.isChecked()]

    def _load_results(self):
        selected = self._get_checked_experiments()
        if not selected:
            QMessageBox.warning(self, "提示", "请勾选至少一个实验批次")
            return

        executor = self._main._executor
        if not executor:
            return

        combined = executor.aggregate(selected)
        self._combined_df = combined
        if combined is None or combined.empty:
            self._table.setRowCount(0)
            self._table.setColumnCount(0)
            QMessageBox.information(self, "提示", "所选批次尚无分析结果")
            return

        # 填充表格
        self._table.blockSignals(True)
        self._table.clear()
        self._table.setColumnCount(len(combined.columns))
        self._table.setHorizontalHeaderLabels(list(combined.columns))
        self._table.setRowCount(len(combined))

        for i, (_, row) in enumerate(combined.iterrows()):
            for j, col in enumerate(combined.columns):
                val = row[col]
                text = f"{val:.4f}" if isinstance(val, float) else str(val)
                self._table.setItem(i, j, QTableWidgetItem(text))

        self._table.resizeColumnsToContents()
        self._table.blockSignals(False)

    def _show_bar_chart(self):
        if self._combined_df is None:
            QMessageBox.warning(self, "提示", "请先刷新结果")
            return

        df = self._combined_df
        id_cols = {'mouse_id', 'experiment', 'genotype', 'sex', 'strain'}
        numeric_cols = [c for c in df.columns if c not in id_cols and df[c].dtype in ('float64', 'int64')]
        if not numeric_cols:
            QMessageBox.warning(self, "提示", "没有可绘制的数值列")
            return

        col = numeric_cols[0]

        groups = df.groupby('genotype')[col]
        means = groups.mean()
        sems = groups.sem()

        fig = Figure(figsize=(5, 3))
        ax = fig.add_subplot(111)
        x = range(len(means))
        bars = ax.bar(x, means.values, yerr=sems.values, capsize=5,
                      color=['#2196F3', '#FF9800', '#4CAF50', '#E91E63'][:len(means)])
        ax.set_xticks(x)
        ax.set_xticklabels(means.index)
        ax.set_ylabel(col)
        ax.set_title(f'{col} (均值 ± SEM)')
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        fig.tight_layout()

        self._set_chart(fig)

    def _show_box_chart(self):
        if self._combined_df is None:
            QMessageBox.warning(self, "提示", "请先刷新结果")
            return

        df = self._combined_df
        id_cols = {'mouse_id', 'experiment', 'genotype', 'sex', 'strain'}
        numeric_cols = [c for c in df.columns if c not in id_cols and df[c].dtype in ('float64', 'int64')]
        if not numeric_cols:
            QMessageBox.warning(self, "提示", "没有可绘制的数值列")
            return

        col = numeric_cols[0]

        fig = Figure(figsize=(5, 3))
        ax = fig.add_subplot(111)

        genotypes = df['genotype'].unique()
        data = [df[df['genotype'] == g][col].dropna().values for g in genotypes]

        bp = ax.boxplot(data, labels=list(genotypes), patch_artist=True)
        colors = ['#2196F3', '#FF9800', '#4CAF50', '#E91E63'][:len(genotypes)]
        for patch, color in zip(bp['boxes'], colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.6)

        ax.set_ylabel(col)
        ax.set_title(f'{col} (箱线图)')
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        fig.tight_layout()

        self._set_chart(fig)

    def _set_chart(self, fig):
        while self._chart_stack.count() > 1:
            w = self._chart_stack.widget(1)
            self._chart_stack.removeWidget(w)
            w.deleteLater()

        canvas = FigureCanvas(fig)
        self._chart_stack.addWidget(canvas)
        self._chart_stack.setCurrentWidget(canvas)

    def _export_csv(self):
        selected = self._get_checked_experiments()
        if not selected:
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出 CSV", "", "CSV (*.csv)")
        if not path:
            return
        executor = self._main._executor
        if executor:
            executor.export(selected, path, "wide")
            QMessageBox.information(self, "完成", f"已导出到 {path}")

    def _export_tidy(self):
        selected = self._get_checked_experiments()
        if not selected:
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出 Tidy 格式", "", "CSV (*.csv)")
        if not path:
            return
        executor = self._main._executor
        if executor:
            executor.export(selected, path, "tidy")
            QMessageBox.information(self, "完成", f"已导出 Tidy 格式到 {path}")
