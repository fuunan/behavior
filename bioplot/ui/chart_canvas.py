"""
Matplotlib 图表画布封装 —— 嵌入 PySide6 的 Qt 控件
"""

import matplotlib
matplotlib.use("QtAgg")  # 必须在导入 pyplot 之前设置后端

import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QVBoxLayout, QWidget, QSizePolicy


class ChartCanvas(FigureCanvasQTAgg):
    """
    Matplotlib FigureCanvas 的 Qt 封装
    可直接嵌入到任何 QWidget 布局中
    """

    def __init__(self, parent=None, dpi=100):
        self.figure = Figure(dpi=dpi)
        # 设置深色画布背景（模仿 Prism 的图表区域）
        self.figure.patch.set_facecolor("#FFFFFF")
        super().__init__(self.figure)
        self.setParent(parent)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.updateGeometry()

    def clear_figure(self):
        """清除画布内容"""
        self.figure.clear()
        self.draw_idle()


class ChartPanel(QWidget):
    """
    图表面板 = 导航工具栏 + Matplotlib 画布
    封装为独立 Widget，可直接放入主窗口布局
    """

    def __init__(self, parent=None, dpi=100):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 画布
        self.canvas = ChartCanvas(self, dpi=dpi)

        # Matplotlib 导航工具栏（缩放/平移/保存/重置）
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.toolbar.setStyleSheet("""
            QToolBar { background-color: #F8F9FA; border-bottom: 1px solid #BDC3C7; }
            QToolButton { color: #2C3E50; }
        """)

        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas)

    def set_figure(self, fig: Figure):
        """替换画布中的 Figure（自动释放旧 Figure）"""
        old_fig = self.canvas.figure
        self.canvas.figure = fig
        if old_fig is not None and old_fig is not fig:
            plt.close(old_fig)  # 释放旧 Figure，防止内存泄漏
        self.canvas.draw_idle()

    def get_figure(self) -> Figure:
        return self.canvas.figure
