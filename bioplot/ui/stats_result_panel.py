"""
统计结果面板 —— 显示在图表配置面板下方
显示：方法名称、检验统计量、p 值、显著性、事后检验表
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QTableWidget, QTableWidgetItem, QTextEdit,
    QHeaderView, QScrollArea,
)
from PySide6.QtCore import Qt, Signal

from bioplot.stats import StatsResult


class StatsResultPanel(QWidget):
    """统计结果展示面板"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._result: StatsResult | None = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 标题
        title = QLabel("统计结果")
        title.setObjectName("section_title")
        layout.addWidget(title)

        # ---- 主结果 ----
        result_group = QGroupBox("主结果")
        result_layout = QVBoxLayout(result_group)

        self.lbl_method = QLabel("--")
        self.lbl_method.setWordWrap(True)
        self.lbl_method.setStyleSheet("font-weight: bold; font-size: 12px;")
        result_layout.addWidget(self.lbl_method)

        stats_row = QHBoxLayout()
        self.lbl_statistic = QLabel("")
        stats_row.addWidget(QLabel("统计量:"))
        stats_row.addWidget(self.lbl_statistic)
        stats_row.addStretch()
        result_layout.addLayout(stats_row)

        p_row = QHBoxLayout()
        self.lbl_p_value = QLabel("")
        p_row.addWidget(QLabel("p 值:"))
        p_row.addWidget(self.lbl_p_value)
        p_row.addStretch()
        result_layout.addLayout(p_row)

        sig_row = QHBoxLayout()
        self.lbl_significance = QLabel("")
        self.lbl_significance.setStyleSheet("""
            font-size: 18px; font-weight: bold; color: #E74C3C;
        """)
        sig_row.addWidget(QLabel("显著性:"))
        sig_row.addWidget(self.lbl_significance)
        sig_row.addStretch()
        result_layout.addLayout(sig_row)

        layout.addWidget(result_group)

        # ---- 事后检验 ----
        self.posthoc_group = QGroupBox("事后检验 (Post-hoc)")
        posthoc_layout = QVBoxLayout(self.posthoc_group)

        self.posthoc_table = QTableWidget()
        self.posthoc_table.setColumnCount(4)
        self.posthoc_table.setHorizontalHeaderLabels(
            ["组 A", "组 B", "p 值", "显著性"]
        )
        self.posthoc_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.posthoc_table.setMaximumHeight(120)
        self.posthoc_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        posthoc_layout.addWidget(self.posthoc_table)

        self.posthoc_group.setVisible(False)
        layout.addWidget(self.posthoc_group)

        # ---- 前提条件 ----
        self.assumption_group = QGroupBox("前提条件检验")
        assumption_layout = QVBoxLayout(self.assumption_group)
        self.lbl_assumptions = QLabel("")
        self.lbl_assumptions.setWordWrap(True)
        self.lbl_assumptions.setStyleSheet("font-size: 11px; color: #7F8C8D;")
        assumption_layout.addWidget(self.lbl_assumptions)
        self.assumption_group.setVisible(False)
        layout.addWidget(self.assumption_group)

        # ---- 完整输出 ----
        output_group = QGroupBox("完整输出")
        output_layout = QVBoxLayout(output_group)
        self.output_text = QTextEdit()
        self.output_text.setReadOnly(True)
        self.output_text.setMaximumHeight(100)
        self.output_text.setStyleSheet("""
            QTextEdit {
                font-family: "Consolas", "Courier New", monospace;
                font-size: 10px;
            }
        """)
        output_layout.addWidget(self.output_text)
        layout.addWidget(output_group)

        layout.addStretch()

    def set_result(self, result: StatsResult):
        """加载统计结果"""
        self._result = result

        # 主结果
        self.lbl_method.setText(result.method)

        stat_name = "t" if "t-test" in result.method.lower() else "F"
        self.lbl_statistic.setText(
            f"{stat_name} = {result.test_statistic}"
        )

        self.lbl_p_value.setText(
            f"p = {result.p_value:.6f}" if not isinstance(result.p_value, str)
            else result.p_value
        )

        self.lbl_significance.setText(result.significance)
        if result.significance == "ns":
            self.lbl_significance.setStyleSheet(
                "font-size: 18px; font-weight: bold; color: #7F8C8D;"
            )
        else:
            c = "#E74C3C"
            if result.significance == "*":
                c = "#F39C12"
            elif result.significance == "**":
                c = "#E67E22"
            self.lbl_significance.setStyleSheet(
                f"font-size: 18px; font-weight: bold; color: {c};"
            )

        # 事后检验
        if result.post_hoc and len(result.post_hoc) > 0:
            self.posthoc_group.setVisible(True)
            self.posthoc_table.setRowCount(len(result.post_hoc))
            for i, ph in enumerate(result.post_hoc):
                self.posthoc_table.setItem(i, 0,
                    QTableWidgetItem(ph["group1"]))
                self.posthoc_table.setItem(i, 1,
                    QTableWidgetItem(ph["group2"]))
                self.posthoc_table.setItem(i, 2,
                    QTableWidgetItem(f"{ph['p_value']:.4f}"))
                sig_item = QTableWidgetItem(ph["significance"])
                if ph["significance"] != "ns":
                    sig_item.setForeground(Qt.GlobalColor.red)
                self.posthoc_table.setItem(i, 3, sig_item)
        else:
            self.posthoc_group.setVisible(False)

        # 前提条件
        if result.assumptions and len(result.assumptions) > 0:
            self.assumption_group.setVisible(True)
            lines = []
            for check_name, check_data in result.assumptions.items():
                if isinstance(check_data, dict):
                    for key, val in check_data.items():
                        if isinstance(val, dict) and "interpretation" in val:
                            lines.append(f"{key}: {val['interpretation']}")
                elif hasattr(check_data, 'interpretation'):
                    lines.append(str(check_data.interpretation))
            self.lbl_assumptions.setText("\n".join(lines) if lines else "暂无")
        else:
            self.assumption_group.setVisible(False)

        # 完整输出
        self.output_text.setText(result.summary)

    def clear(self):
        """清空面板"""
        self.lbl_method.setText("--")
        self.lbl_statistic.setText("")
        self.lbl_p_value.setText("")
        self.lbl_significance.setText("")
        self.posthoc_group.setVisible(False)
        self.assumption_group.setVisible(False)
        self.output_text.clear()
        self._result = None
