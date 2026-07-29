"""
统计分析对话框 —— 对标 GraphPad Prism 的 Analyze 对话框
选择方法 → 选择比较组 → 运行 → 显示结果

支持两种数据模式：
1. 宽格式（列=组）：从 table.group_names 读取
2. groupby 模式：从 GroupedData.categories 读取
"""

import numpy as np
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QComboBox, QListWidget, QListWidgetItem,
    QPushButton, QDialogButtonBox, QTextEdit,
    QAbstractItemView, QMessageBox,
)
from PySide6.QtCore import Qt

from bioplot.stats import unpaired_ttest, paired_ttest, one_way_anova, StatsResult
from bioplot.stats.nonparametric import mann_whitney_u, wilcoxon_signed_rank, kruskal_wallis


class StatsDialog(QDialog):
    """统计分析对话框（支持宽格式和 groupby 模式）"""

    def __init__(self, data_manager, parent=None,
                 use_groupby: bool = False,
                 gdata=None):
        super().__init__(parent)
        self.data_manager = data_manager
        self._use_groupby = use_groupby
        self._gdata = gdata  # GroupedData（groupby 模式下的数据源）
        self._result: StatsResult | None = None
        self.setWindowTitle("统计分析")
        self.resize(500, 550)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # ===== 数据表 / 数据源信息 =====
        table_group = QGroupBox("数据表")
        table_layout = QVBoxLayout(table_group)
        self.cmb_table = QComboBox()

        if self._use_groupby:
            # groupby 模式：表下拉框禁用，显示当前数据源
            self.cmb_table.setEnabled(False)
            labels = self._gdata.series_labels if self._gdata else []
            table_layout.addWidget(QLabel(
                f"分组模式 — 当前系列: {', '.join(labels) if labels else '无'}"
            ))
        else:
            # 宽格式：正常显示表列表
            self.cmb_table.addItems(self.data_manager.table_names)
            self.cmb_table.currentIndexChanged.connect(self._on_table_changed)

        table_layout.addWidget(self.cmb_table)
        layout.addWidget(table_group)

        # ===== 选择统计方法 =====
        method_group = QGroupBox("统计方法")
        method_layout = QVBoxLayout(method_group)
        self.cmb_method = QComboBox()
        self.cmb_method.addItems([
            "独立样本 t 检验 (两组比较)",
            "配对 t 检验 (自身前后对照)",
            "单因素 ANOVA (多组比较)",
            "Mann-Whitney U 检验 (非参数)",
            "Wilcoxon 符号秩检验 (配对非参数)",
            "Kruskal-Wallis 检验 (多组非参数)",
        ])
        self.cmb_method.currentIndexChanged.connect(self._on_method_changed)
        method_layout.addWidget(self.cmb_method)
        layout.addWidget(method_group)

        # ===== 选择比较组 =====
        select_group = QGroupBox("比较组")
        select_layout = QVBoxLayout(select_group)
        self.hint_label = QLabel("选择两组进行 t 检验比较（Ctrl+点击可多选）")
        self.hint_label.setObjectName("hint")
        select_layout.addWidget(self.hint_label)

        self.group_list = QListWidget()
        self.group_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        select_layout.addWidget(self.group_list)

        # 快捷按钮
        btn_row = QHBoxLayout()
        btn_select_all = QPushButton("全选")
        btn_select_all.clicked.connect(self.group_list.selectAll)
        btn_row.addWidget(btn_select_all)
        btn_clear = QPushButton("清除")
        btn_clear.clicked.connect(self.group_list.clearSelection)
        btn_row.addWidget(btn_clear)
        btn_row.addStretch()
        select_layout.addLayout(btn_row)

        layout.addWidget(select_group)

        # ===== 运行按钮 =====
        run_btn = QPushButton("运行分析")
        run_btn.clicked.connect(self._run_analysis)
        run_btn.setMinimumHeight(36)
        layout.addWidget(run_btn)

        # ===== 结果预览 =====
        result_group = QGroupBox("结果预览")
        result_layout = QVBoxLayout(result_group)
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setMinimumHeight(150)
        self.result_text.setStyleSheet("""
            QTextEdit {
                font-family: "Consolas", "Courier New", monospace;
                font-size: 11px;
                background-color: #2C3E50;
                color: #ECF0F1;
            }
        """)
        result_layout.addWidget(self.result_text)
        layout.addWidget(result_group)

        # ===== 对话框按钮 =====
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).setText(
            "应用显著性标注"
        )
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)

        # 初始化组列表
        self._populate_groups()

    # ---- 填充组列表 ----

    def _populate_groups(self):
        """根据当前数据模式填充组列表"""
        self.group_list.clear()

        if self._use_groupby and self._gdata is not None:
            # groupby 模式：组 = 类别（categories），确保转为字符串
            for cat in self._gdata.categories:
                item = QListWidgetItem(str(cat))
                self.group_list.addItem(item)
            self.group_list.selectAll()
            # 在 groupby 模式下禁用表格切换
        else:
            # 宽格式：从当前表读取
            idx = self.cmb_table.currentIndex()
            if idx < 0 and len(self.data_manager.tables) > 0:
                idx = 0
            if 0 <= idx < len(self.data_manager.tables):
                table = self.data_manager.tables[idx]
                for name in table.group_names:
                    item = QListWidgetItem(name)
                    self.group_list.addItem(item)
                self.group_list.selectAll()

                if table.n_groups <= 2:
                    self.cmb_method.setCurrentIndex(0)

    # ---- 事件处理 ----

    def _on_table_changed(self, idx: int):
        """切换数据表时刷新组列表（仅宽格式）"""
        self._populate_groups()

    def _on_method_changed(self, idx: int):
        """切换方法时更新提示"""
        if idx == 0:  # 独立样本 t 检验
            self.hint_label.setText("选择两组进行 t 检验比较（Ctrl+点击可多选）")
            self.group_list.setSelectionMode(
                QAbstractItemView.SelectionMode.MultiSelection
            )
        elif idx == 1:  # 配对 t 检验
            self.hint_label.setText("选择两组进行配对 t 检验（样本量必须相等）")
            self.group_list.setSelectionMode(
                QAbstractItemView.SelectionMode.MultiSelection
            )
        elif idx == 2:  # ANOVA
            self.hint_label.setText("选择全部组进行 ANOVA 分析")
            self.group_list.setSelectionMode(
                QAbstractItemView.SelectionMode.ExtendedSelection
            )
        elif idx == 3:  # Mann-Whitney U
            self.hint_label.setText("选择两组进行 Mann-Whitney U 检验（非参数）")
            self.group_list.setSelectionMode(
                QAbstractItemView.SelectionMode.MultiSelection
            )
        elif idx == 4:  # Wilcoxon
            self.hint_label.setText("选择两组进行 Wilcoxon 符号秩检验（配对非参数）")
            self.group_list.setSelectionMode(
                QAbstractItemView.SelectionMode.MultiSelection
            )
        else:  # Kruskal-Wallis
            self.hint_label.setText("选择全部组进行 Kruskal-Wallis 检验")
            self.group_list.setSelectionMode(
                QAbstractItemView.SelectionMode.ExtendedSelection
            )

    def _run_analysis(self):
        """执行统计分析"""
        selected = [item.text() for item in self.group_list.selectedItems()]
        if len(selected) < 2:
            QMessageBox.warning(self, "警告", "至少选择 2 组数据进行比较")
            return

        if self._use_groupby and self._gdata is not None:
            # groupby 模式：从 GroupedData 提取选中组的第一个系列数据
            data_list = []
            for cat_name in selected:
                try:
                    ci = self._gdata.categories.index(cat_name)
                    # 取第一个系列的数据用于统计比较
                    vals = self._gdata.values[ci][0]
                    vals = vals[~np.isnan(vals)]
                    if len(vals) > 0:
                        data_list.append(vals)
                except ValueError:
                    pass
            name_list = selected
        else:
            # 宽格式：从 table 读取列数据
            table_idx = self.cmb_table.currentIndex()
            if table_idx < 0:
                return
            table = self.data_manager.tables[table_idx]
            selected_data = [table.get_column_data(name) for name in selected]
            valid = [(d, n) for d, n in zip(selected_data, selected) if len(d) > 0]
            if len(valid) < 2:
                QMessageBox.warning(self, "警告", "有效数据组不足（部分组的样本量为 0）")
                return
            data_list, name_list = zip(*valid)

        if len(data_list) < 2:
            QMessageBox.warning(self, "警告", "有效数据组不足")
            return

        # 根据方法类型执行分析
        method_idx = self.cmb_method.currentIndex()
        if method_idx == 0:  # 独立样本 t 检验：取前两组
            if len(data_list) < 2:
                return
            self._result = unpaired_ttest(
                data_list[0], data_list[1],
                name1=name_list[0], name2=name_list[1],
            )
        elif method_idx == 1:  # 配对 t 检验：取前两组
            if len(data_list) < 2:
                return
            if len(data_list[0]) != len(data_list[1]):
                QMessageBox.warning(self, "警告", "配对 t 检验需要两组样本量相等")
                return
            self._result = paired_ttest(
                data_list[0], data_list[1],
                name1=name_list[0], name2=name_list[1],
            )
        elif method_idx == 2:  # ANOVA
            self._result = one_way_anova(list(data_list), list(name_list))
        elif method_idx == 3:  # Mann-Whitney U 检验：取前两组
            if len(data_list) < 2:
                return
            self._result = mann_whitney_u(
                data_list[0], data_list[1],
                name1=name_list[0], name2=name_list[1],
            )
        elif method_idx == 4:  # Wilcoxon 符号秩检验：取前两组
            if len(data_list) < 2:
                return
            if len(data_list[0]) != len(data_list[1]):
                QMessageBox.warning(
                    self, "警告", "Wilcoxon 符号秩检验需要两组样本量相等"
                )
                return
            self._result = wilcoxon_signed_rank(
                data_list[0], data_list[1],
                name1=name_list[0], name2=name_list[1],
            )
        else:  # Kruskal-Wallis 检验
            self._result = kruskal_wallis(list(data_list), list(name_list))

        # 显示结果
        self.result_text.setText(self._result.summary)
        self.button_box.button(
            QDialogButtonBox.StandardButton.Ok
        ).setEnabled(True)

    @property
    def stats_result(self) -> StatsResult | None:
        return self._result
