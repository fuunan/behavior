"""
BioPlot — 生物医学科研绘图平台
对标 GraphPad Prism，轻量化桌面工具

启动方式：
    python -m bioplot.main
    或
    python d:/app/bioplot/main.py
"""

import sys
import os

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from bioplot.ui.main_window import MainWindow
from bioplot.ui.theme import apply_theme


def _configure_matplotlib_fonts():
    """配置 matplotlib 中文字体回退，消除 CJK 字符缺失警告"""
    import matplotlib
    from matplotlib.font_manager import FontProperties
    # 检测系统可用中文字体
    cjk_candidates = [
        "Microsoft YaHei",   # Windows 微软雅黑
        "SimHei",            # Windows 黑体
        "Noto Sans CJK SC",  # Linux/Mac
        "WenQuanYi Micro Hei",
        "Arial Unicode MS",
        "PingFang SC",       # macOS
    ]
    available = matplotlib.font_manager.findSystemFonts()
    cjk_found = None
    for name in cjk_candidates:
        if any(name.lower() in f.lower() for f in available):
            cjk_found = name
            break

    if cjk_found:
        fp = FontProperties(family=cjk_found)
        family_name = fp.get_name()
    else:
        # 无中文字体时用 sans-serif 凑合
        family_name = "sans-serif"

    # 设置为全局 sans-serif 回退链的首选
    import matplotlib.pyplot as plt
    current_sans = plt.rcParams.get("font.sans-serif", [])
    if isinstance(current_sans, str):
        current_sans = [current_sans]
    if family_name not in current_sans:
        current_sans.insert(0, family_name)
    plt.rcParams["font.sans-serif"] = current_sans
    plt.rcParams["axes.unicode_minus"] = False  # 防止负号显示为方块


def main():
    # 高 DPI 支持
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setOrganizationName("BioPlot")
    app.setApplicationName("BioPlot")
    app.setApplicationVersion("0.3.1")

    # 配置 matplotlib 中文字体回退（避免 DejaVu Sans 缺失 CJK 字符警告）
    _configure_matplotlib_fonts()

    # 应用专业主题
    apply_theme(app)

    # 创建主窗口
    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
