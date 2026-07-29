"""
Qt 主题样式 —— 生物医学科研工具的专业配色
"""

# 主色调：深蓝灰（科技感 + 专业）
COLORS = {
    "primary": "#2C3E50",      # 深蓝灰 — 标题栏、主按钮
    "primary_light": "#34495E",
    "accent": "#3498DB",       # 亮蓝 — 选中态、强调
    "success": "#27AE60",      # 绿色 — 成功/确认
    "warning": "#F39C12",      # 橙色 — 警告
    "danger": "#E74C3C",       # 红色 — 删除/危险
    "bg_main": "#ECF0F1",      # 主背景
    "bg_panel": "#FFFFFF",     # 面板背景
    "bg_dark": "#1A1A2E",      # 深色背景（图表区域）
    "text_primary": "#2C3E50", # 主文字
    "text_secondary": "#7F8C8D",  # 次要文字
    "border": "#BDC3C7",       # 边框
}

# ---- Qt 样式表 ----

STYLE_QSS = """
/* ===== 全局 ===== */
QWidget {
    font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
    font-size: 12px;
    color: #2C3E50;
}

/* ===== 主窗口 ===== */
QMainWindow {
    background-color: #ECF0F1;
}

/* ===== 菜单栏 ===== */
QMenuBar {
    background-color: #2C3E50;
    color: white;
    padding: 2px;
    font-size: 13px;
}
QMenuBar::item:selected {
    background-color: #3498DB;
}
QMenu {
    background-color: white;
    border: 1px solid #BDC3C7;
    padding: 4px;
}
QMenu::item {
    padding: 6px 30px 6px 20px;
}
QMenu::item:selected {
    background-color: #3498DB;
    color: white;
}

/* ===== 工具栏 ===== */
QToolBar {
    background-color: #34495E;
    border: none;
    padding: 4px;
    spacing: 4px;
}
QToolBar QToolButton {
    background-color: transparent;
    color: white;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 6px 12px;
    font-size: 12px;
}
QToolBar QToolButton:hover {
    background-color: #3498DB;
}
QToolBar QToolButton:pressed {
    background-color: #2980B9;
}

/* ===== 面板 ===== */
QDockWidget {
    color: #2C3E50;
    font-size: 12px;
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
}
QDockWidget::title {
    background-color: #34495E;
    color: white;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: bold;
}

/* ===== 表格 ===== */
QTableWidget {
    background-color: white;
    alternate-background-color: #F8F9FA;
    border: 1px solid #BDC3C7;
    gridline-color: #E0E0E0;
    selection-background-color: #3498DB;
    selection-color: white;
    font-size: 12px;
}
QTableWidget::item {
    padding: 4px;
}
QTableWidget::item:focus {
    background-color: #D6EAF8;
    color: #2C3E50;
}
QHeaderView::section {
    background-color: #2C3E50;
    color: white;
    padding: 6px 10px;
    border: 1px solid #34495E;
    font-size: 12px;
    font-weight: bold;
}

/* ===== 按钮 ===== */
QPushButton {
    background-color: #3498DB;
    color: white;
    border: none;
    border-radius: 4px;
    padding: 6px 16px;
    font-size: 12px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #2980B9;
}
QPushButton:pressed {
    background-color: #1C6EA4;
}
QPushButton:disabled {
    background-color: #BDC3C7;
    color: #95A5A6;
}

/* ===== 下拉框 ===== */
QComboBox {
    background-color: white;
    border: 1px solid #BDC3C7;
    border-radius: 4px;
    padding: 5px 10px;
    font-size: 12px;
    min-width: 80px;
}
QComboBox:hover {
    border-color: #3498DB;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: white;
    border: 1px solid #BDC3C7;
    selection-background-color: #3498DB;
    selection-color: white;
}

/* ===== 输入框 ===== */
QLineEdit {
    background-color: white;
    border: 1px solid #BDC3C7;
    border-radius: 4px;
    padding: 5px 10px;
    font-size: 12px;
}
QLineEdit:focus {
    border-color: #3498DB;
}

/* ===== 单选/复选框 ===== */
QCheckBox {
    spacing: 6px;
    font-size: 12px;
}

/* ===== 分组框 ===== */
QGroupBox {
    border: 1px solid #BDC3C7;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 12px;
    font-size: 12px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 10px;
    background-color: #ECF0F1;
    color: #2C3E50;
}

/* ===== 选项卡 ===== */
QTabWidget::pane {
    border: 1px solid #BDC3C7;
    background-color: white;
}
QTabBar::tab {
    background-color: #ECF0F1;
    color: #7F8C8D;
    padding: 8px 16px;
    border: 1px solid #BDC3C7;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    font-size: 12px;
}
QTabBar::tab:selected {
    background-color: white;
    color: #2C3E50;
    font-weight: bold;
    border-bottom: 2px solid #3498DB;
}
QTabBar::tab:hover {
    background-color: #D6EAF8;
}

/* ===== 滚动条 ===== */
QScrollBar:vertical {
    background-color: #ECF0F1;
    width: 10px;
    border: none;
}
QScrollBar::handle:vertical {
    background-color: #BDC3C7;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background-color: #95A5A6;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* ===== 状态栏 ===== */
QStatusBar {
    background-color: #2C3E50;
    color: white;
    font-size: 11px;
    padding: 4px 10px;
}

/* ===== 分割线 ===== */
QSplitter::handle {
    background-color: #BDC3C7;
    width: 2px;
}
QSplitter::handle:hover {
    background-color: #3498DB;
}

/* ===== 标签 ===== */
QLabel#section_title {
    font-size: 14px;
    font-weight: bold;
    color: #2C3E50;
    padding: 4px 0;
}
QLabel#hint {
    color: #7F8C8D;
    font-size: 11px;
}
"""


def apply_theme(app):
    """应用全局主题"""
    app.setStyleSheet(STYLE_QSS)
