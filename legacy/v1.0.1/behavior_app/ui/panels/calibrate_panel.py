# -*- coding: utf-8 -*-
"""统一标定面板 v1.0.1 — 桥接各范式 plugin 的标定 UI"""
import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QStackedWidget,
    QPushButton, QLabel, QComboBox, QMessageBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont


class CalibratePanel(QWidget):
    """统一标定面板 — 桥接层，根据范式切换到对应 plugin 的标定 UI"""

    PARADIGMS = {
        "旷场 (OF)": "OF",
        "新物体识别 (NOR)": "NOR",
        "十字高架 (EPM)": "EPM",
        "三箱社交 (3CT)": "3CT",
    }

    def __init__(self, main_window):
        super().__init__()
        self._main = main_window
        self._project_dir = ""
        self._scan_data = None
        self._selected_mice = []
        self._plugins = {}       # {paradigm_key: plugin_instance}
        self._calib_widgets = {}  # {paradigm_key: QWidget}
        self._current_paradigm = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # 设置区
        g1 = QGroupBox("标定设置")
        g1l = QVBoxLayout(g1)
        hh = QHBoxLayout()
        hh.addWidget(QLabel("实验类型:"))
        self._cmb_paradigm = QComboBox()
        self._cmb_paradigm.addItems(list(self.PARADIGMS.keys()))
        self._cmb_paradigm.currentTextChanged.connect(self._on_paradigm_changed)
        hh.addWidget(self._cmb_paradigm)
        hh.addWidget(QLabel("标定对象:"))
        self._lbl_target = QLabel("—")
        self._lbl_target.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        hh.addWidget(self._lbl_target)
        hh.addStretch()
        self._lbl_guide = QLabel("选择实验类型后，在下方进行交互式标定")
        self._lbl_guide.setStyleSheet("color:#666; font-size:11px;")
        g1l.addLayout(hh)
        g1l.addWidget(self._lbl_guide)
        layout.addWidget(g1)

        # 标定 UI 栈
        self._stack = QStackedWidget()
        self._placeholder = QLabel("请选择实验类型并选中一只小鼠")
        self._placeholder.setAlignment(Qt.AlignCenter)
        self._placeholder.setStyleSheet("color:#999; font-size:14px; padding:40px;")
        self._stack.addWidget(self._placeholder)
        layout.addWidget(self._stack, 1)

    def _on_paradigm_changed(self, paradigm_name):
        paradigm_key = self.PARADIGMS.get(paradigm_name)
        if not paradigm_key:
            return
        self._current_paradigm = paradigm_key
        self._lbl_guide.setText(self._get_guide(paradigm_key))
        self._switch_calib_ui(paradigm_key)

    def _get_guide(self, paradigm_key):
        guides = {
            "OF": "OF 旷场标定: 在背景图上绘制 arena 矩形（旷场边界）和比例尺",
            "NOR": "NOR 标定: 绘制旧物体和新物体的探索圈（双层圆）+ arena + 比例尺",
            "EPM": "EPM 标定: 绘制开臂矩形（红色）和闭臂矩形（蓝色），各至少 2 个 + 比例尺",
            "3CT": "3CT 标定: 绘制左右腔室矩形 + 左右交互区矩形 + 指示社交侧 + 比例尺",
        }
        return guides.get(paradigm_key, "")

    def _get_or_create_plugin(self, paradigm_key):
        """懒加载范式插件实例"""
        if paradigm_key not in self._plugins:
            if paradigm_key == "OF":
                from behavior_app.plugins.of_plugin import OFPlugin
                self._plugins[paradigm_key] = OFPlugin(self._main)
            elif paradigm_key == "NOR":
                from behavior_app.plugins.nor_plugin import NORPlugin
                self._plugins[paradigm_key] = NORPlugin(self._main)
            elif paradigm_key == "EPM":
                from behavior_app.plugins.epm_plugin import EPMPlugin
                self._plugins[paradigm_key] = EPMPlugin(self._main)
            elif paradigm_key == "3CT":
                self._plugins[paradigm_key] = None  # 3CT 暂用占位
            # 初始化 plugin（触发小鼠列表收集）
            plugin = self._plugins[paradigm_key]
            if plugin is not None and hasattr(plugin, '_init_from_main'):
                plugin._init_from_main()
        return self._plugins.get(paradigm_key)

    def _switch_calib_ui(self, paradigm_key):
        """切换标定 UI"""
        if paradigm_key in self._calib_widgets:
            self._stack.setCurrentWidget(self._calib_widgets[paradigm_key])
            return

        plugin = self._get_or_create_plugin(paradigm_key)
        if plugin is None:
            w = QLabel(f"{paradigm_key} 标定功能暂未接入统一面板，请通过各范式插件独立标定")
            w.setAlignment(Qt.AlignCenter)
            w.setStyleSheet("color:#999; padding:40px;")
            self._calib_widgets[paradigm_key] = w
            self._stack.addWidget(w)
            self._stack.setCurrentWidget(w)
            return

        # 调用 plugin 的标定 UI 构建方法
        calib_widget = None
        if hasattr(plugin, 'build_calibration_tab'):
            calib_widget = plugin.build_calibration_tab(self)
        elif hasattr(plugin, 'build_roi_config_tab'):
            result = plugin.build_roi_config_tab(self)
            if isinstance(result, tuple):
                calib_widget, _ = result
            else:
                calib_widget = result

        if calib_widget:
            self._calib_widgets[paradigm_key] = calib_widget
            self._stack.addWidget(calib_widget)
            self._stack.setCurrentWidget(calib_widget)
        else:
            w = QLabel(f"{paradigm_key} 标定 UI 未找到")
            w.setAlignment(Qt.AlignCenter)
            w.setStyleSheet("color:#999; padding:40px;")
            self._calib_widgets[paradigm_key] = w
            self._stack.addWidget(w)
            self._stack.setCurrentWidget(w)

    def set_project_context(self, project_dir, scan_data):
        self._project_dir = project_dir
        self._scan_data = scan_data
        # 清理旧 plugin 实例
        self._plugins.clear()
        self._calib_widgets.clear()
        # 重置 stack
        while self._stack.count() > 1:
            w = self._stack.widget(1)
            self._stack.removeWidget(w)
            w.deleteLater()
        self._stack.setCurrentWidget(self._placeholder)

    def set_selected_mice(self, mice):
        self._selected_mice = mice
        if mice:
            mid = mice[0][0]
            self._lbl_target.setText(mid)
            # 自动检测该鼠已参与的实验类型
            self._auto_detect_paradigm(mid)
        else:
            self._lbl_target.setText("—")

    def _auto_detect_paradigm(self, mouse_id):
        """根据鼠已参与的实验自动选择范式"""
        if not self._scan_data:
            return
        mice = self._scan_data.get("mice", {})
        mdata = mice.get(mouse_id, {})
        experiments = mdata.get("experiments", {})
        for exp_name, exp_info in experiments.items():
            etype = exp_info.get("type", "")
            for label, key in self.PARADIGMS.items():
                if key == etype:
                    self._cmb_paradigm.setCurrentText(label)
                    return

    def refresh(self):
        if self._current_paradigm:
            self._switch_calib_ui(self._current_paradigm)
