# -*- coding: utf-8 -*-
"""BehaviorApp v1.0.0 入口"""
import sys
from PySide6.QtWidgets import QApplication
from behavior_app.ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("BehaviorApp")
    window = MainWindow()
    window.show()
    return app.exec()
