# -*- coding: utf-8 -*-
"""动物行为学分析平台 v2 — 统一入口，模块化集成"""

import os
os.environ['QT_API'] = 'pyside6'
import sys, json, glob, re
import cv2
import pandas as pd, numpy as np
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QFont, QColor, QPen, QBrush, QPixmap, QImage
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget,
    QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QPushButton, QLabel, QTextEdit, QProgressBar,
    QTableWidget, QTableWidgetItem, QFileDialog, QMessageBox,
    QComboBox, QSpinBox, QInputDialog, QLineEdit, QDoubleSpinBox,
    QGraphicsView, QGraphicsScene, QGraphicsRectItem,
    QRadioButton, QButtonGroup, QDialog, QDialogButtonBox,
    QCheckBox,
)
from common_workers import SplitWorker, MaskSplitWorker, TrackWorker


# ==================== 掩膜绘制对话框 ====================

from PySide6.QtGui import QPolygonF, QPainterPath
from PySide6.QtCore import QPointF


class MaskDrawDialog(QDialog):
    """在视频首帧上绘制裁剪区域 — 支持矩形/圆形/多边形"""

    SHAPES = ["矩形", "圆形", "多边形"]

    def __init__(self, first_frame, parent=None):
        super().__init__(parent)
        self.setWindowTitle("绘制掩膜区域")
        self.resize(960, 700)
        self._frame = first_frame
        self._shape_type = "矩形"
        self._rect = None            # (x1, y1, x2, y2) bounding box
        self._circle = None          # (cx, cy, r)
        self._polygon_pts = []       # [(x,y), ...]
        self._polygon_closed = False  # 是否已明确闭合
        self._result = None           # (shape_type, x1, y1, x2, y2)
        self._click_points = []
        self._drag_corner = -1
        self._drag_center = False    # 圆形：是否在拖动圆心
        self._drag_radius = False    # 圆形：是否在拖动半径

        layout = QVBoxLayout(self)

        # 形状选择器
        shape_h = QHBoxLayout()
        shape_h.addWidget(QLabel("掩膜形状:"))
        self._combo_shape = QComboBox()
        self._combo_shape.addItems(self.SHAPES)
        self._combo_shape.currentTextChanged.connect(self._on_shape_changed)
        shape_h.addWidget(self._combo_shape)
        shape_h.addStretch()
        layout.addLayout(shape_h)

        # 提示标签
        self._lbl_hint = QLabel("矩形模式：点击两次定义对角；完成后可拖拽四角微调")
        layout.addWidget(self._lbl_hint)

        # QGraphicsView
        self._scene = QGraphicsScene()
        self._view = QGraphicsView(self._scene)
        self._view.setMinimumSize(800, 480)
        self._view.setFocusPolicy(Qt.StrongFocus)
        rgb = cv2.cvtColor(first_frame, cv2.COLOR_BGR2RGB)
        h, w, _ = rgb.shape
        qimg = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888)
        self._pixmap = QPixmap.fromImage(qimg)
        self._scene.addPixmap(self._pixmap)
        self._view.setSceneRect(self._pixmap.rect())
        layout.addWidget(self._view, 1)

        # 坐标信息
        self._lbl_coords = QLabel("未绘制")
        layout.addWidget(self._lbl_coords)

        # 按钮
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

        # 鼠标事件
        self._orig_mouse_move = self._view.mouseMoveEvent
        self._orig_mouse_release = self._view.mouseReleaseEvent
        self._view.mousePressEvent = self._mouse_press

    def _on_shape_changed(self, text):
        """切换形状时清空当前绘制"""
        self._shape_type = text
        self._rect = None
        self._circle = None
        self._polygon_pts = []
        self._polygon_closed = False
        self._click_points = []
        self._drag_corner = -1
        self._drag_center = False
        self._drag_radius = False
        self._scene.clear()
        self._scene.addPixmap(self._pixmap)
        self._lbl_coords.setText("未绘制")
        hints = {
            "矩形": "矩形模式：点击两次定义对角；完成后可拖拽四角微调",
            "圆形": "圆形模式：第一次点击设圆心，第二次点击（或拖拽）设半径；可拖拽调整",
            "多边形": "多边形模式：左键添加顶点 | 左键拖已有顶点 | 右键顶点=删除 | 双击/右键空白闭合",
        }
        self._lbl_hint.setText(hints.get(text, ""))

    # ---- 鼠标事件分发 ----
    def _mouse_press(self, event):
        pos = self._view.mapToScene(event.position().toPoint())
        px, py = pos.x(), pos.y()

        if self._shape_type == "矩形":
            self._rect_mouse_press(px, py)
        elif self._shape_type == "圆形":
            self._circle_mouse_press(px, py)
        elif self._shape_type == "多边形":
            self._polygon_mouse_press(px, py, event)

    # ==================== 矩形模式 ====================
    def _rect_mouse_press(self, px, py):
        # 已有矩形 → 检查四角拖拽
        if self._rect:
            for i, (cx, cy) in enumerate([
                (self._rect[0], self._rect[1]), (self._rect[2], self._rect[1]),
                (self._rect[2], self._rect[3]), (self._rect[0], self._rect[3]),
            ]):
                if abs(px - cx) < 14 and abs(py - cy) < 14:
                    self._drag_corner = i
                    self._view.mouseMoveEvent = self._rect_mouse_move
                    self._view.mouseReleaseEvent = self._rect_mouse_release
                    return
        # 重置绘制
        self._rect = None
        self._draw_bounding_box(force_redraw=True)
        self._click_points.append((px, py))
        if len(self._click_points) == 2:
            x1, y1 = self._click_points[0]; x2, y2 = self._click_points[1]
            x1, x2 = sorted([x1, x2]); y1, y2 = sorted([y1, y2])
            self._rect = (x1, y1, x2, y2)
            self._click_points = []
            self._draw_bounding_box()
            self._lbl_coords.setText(
                f"矩形: {x1:.0f},{y1:.0f} → {x2:.0f},{y2:.0f} ({x2-x1:.0f}×{y2-y1:.0f}px)")
        else:
            self._lbl_coords.setText(f"第一个角: ({px:.0f}, {py:.0f}) — 请点击对角")

    def _rect_mouse_move(self, event):
        pos = self._view.mapToScene(event.position().toPoint())
        px, py = pos.x(), pos.y()
        x1, y1, x2, y2 = self._rect
        if self._drag_corner == 0: x1, y1 = px, py
        elif self._drag_corner == 1: x2, y1 = px, py
        elif self._drag_corner == 2: x2, y2 = px, py
        elif self._drag_corner == 3: x1, y2 = px, py
        x1, x2 = sorted([x1, x2]); y1, y2 = sorted([y1, y2])
        self._rect = (x1, y1, x2, y2)
        self._draw_bounding_box()
        self._lbl_coords.setText(f"矩形: {x1:.0f},{y1:.0f} → {x2:.0f},{y2:.0f} ({x2-x1:.0f}×{y2-y1:.0f}px)")

    def _rect_mouse_release(self, event):
        self._drag_corner = -1
        self._view.mouseMoveEvent = self._orig_mouse_move
        self._view.mouseReleaseEvent = self._orig_mouse_release

    # ==================== 圆形模式 ====================
    def _circle_mouse_press(self, px, py):
        # 已画好圆 → 检查是否拖拽圆心或半径环
        if self._circle:
            cx, cy, r = self._circle
            if abs(px - cx) < 10 and abs(py - cy) < 10:
                self._drag_center = True
                self._view.mouseMoveEvent = self._circle_mouse_move
                self._view.mouseReleaseEvent = self._circle_mouse_release
                return
            # 检查是否在圆周附近（拖半径）
            dist = ((px - cx)**2 + (py - cy)**2)**0.5
            if abs(dist - r) < 14:
                self._drag_radius = True
                self._view.mouseMoveEvent = self._circle_mouse_move
                self._view.mouseReleaseEvent = self._circle_mouse_release
                return
        # 重新绘制
        self._circle = None
        self._draw_circle(force_redraw=True)
        self._click_points.append((px, py))
        if len(self._click_points) == 1:
            self._lbl_coords.setText(f"圆心: ({px:.0f}, {py:.0f}) — 请点击圆周")
        elif len(self._click_points) == 2:
            cx, cy = self._click_points[0]
            r = ((px - cx)**2 + (py - cy)**2)**0.5
            self._circle = (cx, cy, r)
            self._click_points = []
            self._draw_circle()
            self._lbl_coords.setText(f"圆形: 圆心({cx:.0f},{cy:.0f}) r={r:.0f}px")

    def _circle_mouse_move(self, event):
        pos = self._view.mapToScene(event.position().toPoint())
        px, py = pos.x(), pos.y()
        cx, cy, r = self._circle
        if self._drag_center:
            cx, cy = px, py
        elif self._drag_radius:
            r = ((px - cx)**2 + (py - cy)**2)**0.5
        self._circle = (cx, cy, max(5, r))
        self._draw_circle()
        self._lbl_coords.setText(f"圆形: 圆心({cx:.0f},{cy:.0f}) r={r:.0f}px")

    def _circle_mouse_release(self, event):
        self._drag_center = False
        self._drag_radius = False
        self._view.mouseMoveEvent = self._orig_mouse_move
        self._view.mouseReleaseEvent = self._orig_mouse_release

    # ==================== 多边形模式 ====================
    def _polygon_mouse_press(self, px, py, event):
        # 右键 → 检查是否点了顶点（删除），否则闭合
        if event.button() == Qt.RightButton:
            hit_idx = self._polygon_hit_vertex(px, py)
            if hit_idx >= 0 and len(self._polygon_pts) > 1:
                self._polygon_pts.pop(hit_idx)
                self._polygon_closed = False  # 删除后不再是闭合状态
                self._lbl_coords.setText(
                    f"已删除顶点{hit_idx}，剩余 {len(self._polygon_pts)} 个顶点 | 右键空白闭合")
                self._draw_polygon()
            elif len(self._polygon_pts) >= 3 and not self._polygon_closed:
                self._close_polygon()
            return

        # 已闭合的多边形 → 检查顶点拖拽，否则忽略空白点击
        if self._polygon_closed:
            hit_idx = self._polygon_hit_vertex(px, py)
            if hit_idx >= 0:
                self._drag_corner = hit_idx
                self._view.mouseMoveEvent = self._polygon_mouse_move
                self._view.mouseReleaseEvent = self._polygon_mouse_release
            return

        # 正在绘制中 → 检查是否点了已有顶点（开始拖拽），否则添加新顶点
        hit_idx = self._polygon_hit_vertex(px, py)
        if hit_idx >= 0:
            self._drag_corner = hit_idx
            self._view.mouseMoveEvent = self._polygon_mouse_move
            self._view.mouseReleaseEvent = self._polygon_mouse_release
            return

        self._polygon_pts.append((px, py))
        self._lbl_coords.setText(
            f"顶点 {len(self._polygon_pts)}: ({px:.0f},{py:.0f}) "
            f"| 右键顶点=删除 | 双击/右键空白闭合")
        self._draw_polygon()
        self._view.mouseDoubleClickEvent = lambda e: self._close_polygon()

    def _polygon_hit_vertex(self, px, py):
        """检查是否命中某顶点，返回索引或 -1"""
        for i, (vx, vy) in enumerate(self._polygon_pts):
            if abs(px - vx) < 10 and abs(py - vy) < 10:
                return i
        return -1

    def _polygon_mouse_move(self, event):
        pos = self._view.mapToScene(event.position().toPoint())
        px, py = pos.x(), pos.y()
        if 0 <= self._drag_corner < len(self._polygon_pts):
            self._polygon_pts[self._drag_corner] = (px, py)
            # 如果拖拽的是闭合多边形的首位点，同步末位
            if self._polygon_closed and self._drag_corner == 0:
                self._polygon_pts[-1] = (px, py)
            self._draw_polygon()
            self._lbl_coords.setText(f"拖拽顶点{self._drag_corner}: ({px:.0f},{py:.0f})")

    def _polygon_mouse_release(self, event):
        self._drag_corner = -1
        self._view.mouseMoveEvent = self._orig_mouse_move
        self._view.mouseReleaseEvent = self._orig_mouse_release
        # 刷新 bbox
        if self._polygon_closed:
            xs = [p[0] for p in self._polygon_pts]
            ys = [p[1] for p in self._polygon_pts]
            self._rect = (min(xs), min(ys), max(xs), max(ys))

    def _close_polygon(self):
        if len(self._polygon_pts) < 3:
            return
        # 去重：清理相邻重复点
        pts = [self._polygon_pts[0]]
        for p in self._polygon_pts[1:]:
            if p != pts[-1]:
                pts.append(p)
        self._polygon_pts = pts
        if len(self._polygon_pts) < 3:
            self._lbl_coords.setText(f"顶点不足(有效{len(self._polygon_pts)}个)，请继续添加")
            return
        # 确保闭合
        if self._polygon_pts[0] != self._polygon_pts[-1]:
            self._polygon_pts.append(self._polygon_pts[0])
        self._polygon_closed = True
        xs = [p[0] for p in self._polygon_pts]
        ys = [p[1] for p in self._polygon_pts]
        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)
        self._rect = (x1, y1, x2, y2)
        self._draw_polygon()
        self._lbl_coords.setText(
            f"多边形({len(self._polygon_pts)-1}边): bbox {x1:.0f},{y1:.0f} → {x2:.0f},{y2:.0f} "
            f"| 左键拖顶点 | 右键顶点=删除重新绘制")

    # ---- 绘图（每次全量重绘，无累积） ----
    def _draw_base(self):
        """绘制底色 + 底图"""
        self._scene.clear()
        self._scene.addPixmap(self._pixmap)

    def _draw_bounding_box(self, force_redraw=False):
        if force_redraw:
            self._draw_base()
        if not self._rect:
            return
        x1, y1, x2, y2 = self._rect
        self._scene.addRect(QRectF(x1, y1, x2 - x1, y2 - y1),
                            QPen(QColor(255, 50, 50), 2, Qt.DashLine),
                            QBrush(QColor(255, 50, 50, 40)))
        for cx, cy in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]:
            self._scene.addRect(QRectF(cx - 6, cy - 6, 12, 12),
                                QPen(QColor(255, 50, 50), 2),
                                QBrush(QColor(255, 255, 255)))

    def _draw_circle(self, force_redraw=False):
        if force_redraw:
            self._draw_base()
        if not self._circle:
            return
        cx, cy, r = self._circle
        self._scene.addEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r),
                               QPen(QColor(255, 50, 50), 2, Qt.DashLine),
                               QBrush(QColor(255, 50, 50, 30)))
        self._scene.addLine(cx - 8, cy, cx + 8, cy, QPen(QColor(255, 50, 50), 2))
        self._scene.addLine(cx, cy - 8, cx, cy + 8, QPen(QColor(255, 50, 50), 2))
        for ax, ay in [(cx + r, cy), (cx - r, cy), (cx, cy + r), (cx, cy - r)]:
            self._scene.addEllipse(QRectF(ax - 5, ay - 5, 10, 10),
                                   QPen(QColor(255, 50, 50), 2),
                                   QBrush(QColor(255, 255, 255)))
        x1, y1 = cx - r, cy - r; x2, y2 = cx + r, cy + r
        self._scene.addRect(QRectF(x1, y1, x2 - x1, y2 - y1),
                            QPen(QColor(200, 200, 200), 1, Qt.DotLine))

    def _draw_polygon(self, force_redraw=False):
        """全量重绘多边形（不复用旧items，防止重叠连线）"""
        self._draw_base()
        if len(self._polygon_pts) < 2:
            return
        pen_style = Qt.SolidLine if self._polygon_closed else Qt.DashLine
        brush = QBrush(QColor(255, 50, 50, 30)) if self._polygon_closed else QBrush(Qt.NoBrush)

        # 边线：逐段绘制
        pen = QPen(QColor(255, 50, 50), 2, pen_style)
        for i in range(len(self._polygon_pts) - 1):
            x1, y1 = self._polygon_pts[i]
            x2, y2 = self._polygon_pts[i + 1]
            self._scene.addLine(x1, y1, x2, y2, pen)

        # 填充（仅闭合时）
        if self._polygon_closed:
            poly = QPolygonF([QPointF(x, y) for x, y in self._polygon_pts])
            self._scene.addPolygon(poly, QPen(Qt.NoPen), brush)

        # 顶点手柄 + 编号
        for i, (px, py) in enumerate(self._polygon_pts):
            color = QColor(255, 255, 0) if self._drag_corner == i else QColor(255, 50, 50)
            self._scene.addEllipse(QRectF(px - 6, py - 6, 12, 12),
                                   QPen(color, 2),
                                   QBrush(QColor(255, 255, 255)))
            txt = self._scene.addText(str(i), QFont("Arial", 8))
            txt.setDefaultTextColor(color)
            txt.setPos(px + 8, py - 16)

        # 虚线 bbox
        if self._rect and self._polygon_closed:
            x1, y1, x2, y2 = self._rect
            self._scene.addRect(QRectF(x1, y1, x2 - x1, y2 - y1),
                                QPen(QColor(200, 200, 200), 1, Qt.DotLine))

    # ---- 确认 ----
    def _on_accept(self):
        if self._shape_type == "矩形" and self._rect is None:
            QMessageBox.warning(self, "错误", "请先绘制矩形")
            return
        if self._shape_type == "圆形" and self._circle is None:
            QMessageBox.warning(self, "错误", "请先绘制圆形")
            return
        if self._shape_type == "多边形" and not self._polygon_closed:
            QMessageBox.warning(self, "错误", "请右键或双击闭合多边形")
            return

        # 统一转为 bounding box
        if self._shape_type == "圆形":
            cx, cy, r = self._circle
            self._rect = (cx - r, cy - r, cx + r, cy + r)
        elif self._shape_type == "多边形":
            self._close_polygon()  # ensure closed & bbox computed
        self._result = self._rect
        self.accept()

    def get_rect(self):
        """返回 (x1, y1, x2, y2)"""
        return self._result

    def get_shape_type(self):
        return self._shape_type

    def get_shape_data(self):
        """返回形状特定参数：圆形→(cx,cy,r) | 多边形→[(x,y),...] | 矩形→None"""
        if self._shape_type == "圆形":
            return self._circle
        elif self._shape_type == "多边形":
            return list(self._polygon_pts)
        return None


# ==================== 模式验证对话框（v0.3.4 新增） ====================

SEGMENT_LABELS = ["编号", "基因型", "性别", "阶段", "固定文本", "笼号", "处理", "日期", "其他", "忽略此段"]


class PatternVerifyDialog(QDialog):
    """命名模式验证和修正对话框"""

    def __init__(self, pattern_info, parent=None):
        super().__init__(parent)
        self.setWindowTitle("验证命名模式")
        self.setMinimumWidth(600)
        self.pattern_info = pattern_info
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 提示
        hint = QLabel(f"从 {self.pattern_info['sample_count']} 个文件名中检测到以下模式，请确认或修正：")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # Segments 表格
        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["位置", "样本值", "检测类型", "修正为"])
        segments = self.pattern_info["segments"]
        self._table.setRowCount(len(segments))

        self._combos = []
        for i, seg in enumerate(segments):
            self._table.setItem(i, 0, QTableWidgetItem(str(seg["position"] + 1)))
            self._table.setItem(i, 1, QTableWidgetItem(seg["sample"]))
            detected = QTableWidgetItem(seg["label"])
            detected.setBackground(QColor("#fff3e0"))
            self._table.setItem(i, 2, detected)
            combo = QComboBox()
            combo.addItems(SEGMENT_LABELS)
            if seg["label"] in SEGMENT_LABELS:
                combo.setCurrentText(seg["label"])
            else:
                combo.setCurrentText("其他")
            self._table.setCellWidget(i, 3, combo)
            self._combos.append(combo)

        self._table.resizeColumnsToContents()
        layout.addWidget(self._table)

        # 分隔符选择
        delim_layout = QHBoxLayout()
        delim_layout.addWidget(QLabel("分隔符:"))
        self._delim_combo = QComboBox()
        self._delim_combo.addItems(["_", "-", " ", "."])
        current_delim = self.pattern_info.get("delimiter", "_")
        if current_delim in ["_", "-", " ", "."]:
            self._delim_combo.setCurrentText(current_delim)
        delim_layout.addWidget(self._delim_combo)
        delim_layout.addStretch()
        layout.addLayout(delim_layout)

        # 模式预览
        self._lbl_preview = QLabel()
        self._lbl_preview.setStyleSheet("background:#e8f5e9; padding:8px; font-family:monospace; font-size:12px;")
        layout.addWidget(self._lbl_preview)
        self._update_preview()

        for combo in self._combos:
            combo.currentTextChanged.connect(lambda _: self._update_preview())
        self._delim_combo.currentTextChanged.connect(lambda _: self._update_preview())

        # 按钮
        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _update_preview(self):
        """根据当前修正和分隔符生成模式预览"""
        delim = self._delim_combo.currentText()
        parts = []
        for i, combo in enumerate(self._combos):
            label = combo.currentText()
            if label == "忽略此段":
                continue
            seg = self.pattern_info["segments"][i]
            if label == "固定文本":
                parts.append(seg["sample"] or f"seg{i+1}")
            else:
                parts.append(f"{{{label}}}")
        self._lbl_preview.setText(f"模式: {delim.join(parts)}")

    def get_confirmed_segments(self):
        """返回用户确认后的 segments 列表"""
        segments = []
        for i, combo in enumerate(self._combos):
            label = combo.currentText()
            if label == "忽略此段":
                continue
            seg = dict(self.pattern_info["segments"][i])
            seg["label"] = label
            segments.append(seg)
        return segments

    def get_confirmed_delimiter(self):
        return self._delim_combo.currentText()


# ==================== 可拖拽矩形（Tab3 复用） ====================

class MovableRect(QGraphicsRectItem):
    """可拖拽+可选中+四角拖拽缩放的矩形 — 用于区域标定"""
    HANDLE_SIZE = 10

    def __init__(self, x1, y1, x2, y2, color=(255, 255, 0, 150), label=""):
        w, h = x2 - x1, y2 - y1
        super().__init__(QRectF(0, 0, w, h))
        self.setPos(x1, y1)
        self.x1, self.y1 = x1, y1
        self.x2, self.y2 = x2, y2
        self._color = QColor(*color[:3]) if len(color) >= 3 else QColor(255, 255, 0)
        self._label = label
        pen = QPen(self._color)
        pen.setWidth(1)
        pen.setStyle(Qt.DashLine)
        self.setPen(pen)
        self.setFlag(QGraphicsRectItem.ItemIsMovable, True)
        self.setFlag(QGraphicsRectItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsRectItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self._dragging_corner = -1

    def paint(self, painter, option, widget):
        if self.isSelected():
            pen = QPen(QColor(255, 255, 0))
            pen.setWidth(2)
            pen.setStyle(Qt.DashLine)
            self.setPen(pen)
            painter.setBrush(QBrush(QColor(255, 255, 0)))
            painter.setPen(Qt.NoPen)
            for cx, cy in self._corners():
                painter.drawRect(QRectF(cx - self.HANDLE_SIZE/2, cy - self.HANDLE_SIZE/2,
                                        self.HANDLE_SIZE, self.HANDLE_SIZE))
        else:
            pen = QPen(self._color)
            pen.setWidth(1)
            pen.setStyle(Qt.DashLine)
            self.setPen(pen)
        super().paint(painter, option, widget)

    def _corners(self):
        return [(self.x1, self.y1), (self.x2, self.y1),
                (self.x2, self.y2), (self.x1, self.y2)]

    def _corner_hit(self, px, py):
        for i, (cx, cy) in enumerate(self._corners()):
            if abs(px - cx) <= self.HANDLE_SIZE and abs(py - cy) <= self.HANDLE_SIZE:
                return i
        return -1

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.scenePos()
            corner = self._corner_hit(pos.x(), pos.y())
            if corner >= 0:
                self._dragging_corner = corner
                self.setFlag(QGraphicsRectItem.ItemIsMovable, False)
                event.accept()
                return
        self.setFlag(QGraphicsRectItem.ItemIsMovable, True)
        self._dragging_corner = -1
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging_corner >= 0:
            pos = event.scenePos(); cx, cy = pos.x(), pos.y()
            if self._dragging_corner == 0: self.x1, self.y1 = cx, cy
            elif self._dragging_corner == 1: self.x2, self.y1 = cx, cy
            elif self._dragging_corner == 2: self.x2, self.y2 = cx, cy
            elif self._dragging_corner == 3: self.x1, self.y2 = cx, cy
            if self.x1 > self.x2: self.x1, self.x2 = self.x2, self.x1
            if self.y1 > self.y2: self.y1, self.y2 = self.y2, self.y1
            self.setRect(QRectF(0, 0, self.x2 - self.x1, self.y2 - self.y1))
            self.setPos(self.x1, self.y1)
            event.accept(); return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging_corner >= 0:
            self._dragging_corner = -1
            self.setFlag(QGraphicsRectItem.ItemIsMovable, True)
            self.setSelected(True)
            event.accept(); return
        super().mouseReleaseEvent(event)

    def hoverMoveEvent(self, event):
        pos = event.scenePos()
        self.setCursor(Qt.SizeFDiagCursor if self._corner_hit(pos.x(), pos.y()) >= 0
                       else Qt.SizeAllCursor)
        super().hoverMoveEvent(event)

    def itemChange(self, change, value):
        if change == QGraphicsRectItem.ItemPositionHasChanged:
            w = self.rect().width(); h = self.rect().height()
            self.x1 = value.x(); self.y1 = value.y()
            self.x2 = self.x1 + w; self.y2 = self.y1 + h
        return super().itemChange(change, value)

    def set_bounds(self, x1, y1, x2, y2):
        self.x1, self.y1 = x1, y1; self.x2, self.y2 = x2, y2
        self.setRect(QRectF(0, 0, x2 - x1, y2 - y1))
        self.setPos(x1, y1)

    def keyPressEvent(self, event):
        step = 5 if event.modifiers() & Qt.ShiftModifier else 1
        if event.key() == Qt.Key_Left: self.moveBy(-step, 0)
        elif event.key() == Qt.Key_Right: self.moveBy(step, 0)
        elif event.key() == Qt.Key_Up: self.moveBy(0, -step)
        elif event.key() == Qt.Key_Down: self.moveBy(0, step)
        else: super().keyPressEvent(event)


# ==================== 主窗口 ====================

class BehaviorApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("动物行为学分析平台 v2")
        self.resize(1200, 820)

        self._init_state()

        # 3CT 数据源（v0.2.2 新增）
        self._t3_p1_csv = None       # QTextEdit: Phase1 CSV 目录
        self._t3_p2_csv = None       # QTextEdit: Phase2 CSV 目录
        self._t3_p3_csv = None       # QTextEdit: Phase3 CSV 目录
        self._t3_3ct_bg = None       # QTextEdit: 3CT 背景图目录
        self._chk_single_dir = None  # QCheckBox: 同目录模式
        self._grp_3ct_source = None  # QGroupBox: 数据源组合

        # 标定数据（Tab3 使用）
        self._calibs = {}              # {mouse_id: config_dict}
        self._calib_mice = []          # 可标定的小鼠列表
        self._calib_cur_idx = -1
        self._calib_scene = None
        self._calib_view = None
        self._calib_rects = []         # 当前场景中的矩形列表
        self._calib_p2cm = None
        self._calib_scale_start = None
        self._calib_scale_end = None

        central = QWidget()
        cl = QVBoxLayout(central)
        self.tabs = QTabWidget()
        cl.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

        self._build_tab1()
        self._build_tab2()
        self._build_tab3()
        self.tabs.setCurrentIndex(0)

    def _init_state(self):
        """统一初始化路径状态变量"""
        self.raw_dir = self.out_dir = self.split_dir = ""
        self.bg_dir = self.csv_dir = self.mask_dir = self.analyzed_dir = ""
        self.mouse_ids = []
        self.split_done = self.track_done = False
        self.split_mode = "4way"       # "4way" or "mask"
        self.mask_rect = None          # (x1, y1, x2, y2)
        self.mask_shape = "矩形"        # 形状类型
        self.mask_data = None          # 形状数据（圆形cx,cy,r 或 多边形顶点列表）
        self.behavior_type = "旷场 (OF)"  # 当前选中的行为学类型

    def _derive_paths(self, out_dir):
        """从 out_dir 派生所有子目录路径"""
        if not out_dir:
            return
        self.split_dir = os.path.join(out_dir, "split")
        self.bg_dir = os.path.join(out_dir, "tracked", "background")
        self.csv_dir = os.path.join(out_dir, "tracked", "csv")
        self.mask_dir = os.path.join(out_dir, "tracked", "masks")
        self.analyzed_dir = os.path.join(out_dir, "analyzed")

    # ========================= TAB 1: 视频分割 =========================
    def _build_tab1(self):
        w = QWidget()
        l = QVBoxLayout(w)
        f = QFont("Microsoft YaHei", 10)

        # 路径设置
        g1 = QGroupBox("路径设置")
        gl = QGridLayout(g1)
        gl.addWidget(QLabel("Raw视频:"), 0, 0)
        self.t1_raw = QTextEdit(); self.t1_raw.setMaximumHeight(26)
        gl.addWidget(self.t1_raw, 0, 1)
        gl.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self.t1_raw)), 0, 2)
        gl.addWidget(QLabel("输出:"), 1, 0)
        self.t1_out = QTextEdit(); self.t1_out.setMaximumHeight(26)
        gl.addWidget(self.t1_out, 1, 1)
        gl.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self.t1_out)), 1, 2)
        l.addWidget(g1)

        # ---- 或加载已有分割文件（断点入口，v0.3.4 新增）----
        g_load = QGroupBox("或加载已有分割文件（跳过分割，直接管理）")
        load_l = QHBoxLayout(g_load)
        load_l.addWidget(QLabel("分割文件目录:"))
        self._t1_load_split = QTextEdit()
        self._t1_load_split.setMaximumHeight(26)
        load_l.addWidget(self._t1_load_split, 1)
        load_l.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self._t1_load_split)))
        load_l.addWidget(QLabel("输出目录(可选):"))
        self._t1_load_out = QTextEdit()
        self._t1_load_out.setMaximumHeight(26)
        self._t1_load_out.setPlaceholderText("留空则用分割目录的父目录")
        load_l.addWidget(self._t1_load_out, 1)
        load_l.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self._t1_load_out)))
        btn_load = QPushButton("加载并管理文件")
        btn_load.setStyleSheet("background:#FF9800;color:white;font-weight:bold;")
        btn_load.clicked.connect(self._load_split_dir)
        load_l.addWidget(btn_load)
        l.addWidget(g_load)

        # 小鼠信息录入（v0.3.3 改为"应用"后自动填充，初始隐藏）
        g_meta = QGroupBox("小鼠信息录入（自动填充，1行/鼠）")
        self._grp_meta = g_meta
        g_meta.setVisible(False)
        meta_l = QVBoxLayout(g_meta)
        self.t1_meta_table = QTableWidget()
        self.t1_meta_table.setAlternatingRowColors(True)
        self.t1_meta_table.setFont(QFont("Microsoft YaHei", 9))
        meta_l.addWidget(self.t1_meta_table)
        self._init_t1_meta_table()
        meta_btn = QHBoxLayout()
        for txt, fn in [("添加行", self._t1_meta_add_row),
                         ("删除行", self._t1_meta_del_row),
                         ("+列", self._t1_meta_add_col),
                         ("-列", self._t1_meta_del_col),
                         ("保存CSV", self._t1_save_meta),
                         ("加载CSV", self._t1_load_meta)]:
            meta_btn.addWidget(QPushButton(txt, clicked=fn))
        meta_l.addLayout(meta_btn)
        l.addWidget(g_meta)

        # 分割模式选择
        g_mode = QGroupBox("分割模式")
        mode_l = QVBoxLayout(g_mode)
        self._mode_group = QButtonGroup(self)
        rb1 = QRadioButton("模式一：四分分割（将画面均分为四部分，适用于 OF/NOR 等多鼠同笼视频）")
        rb2 = QRadioButton("模式二：掩膜截取（手动绘制矩形，截取指定区域）")
        rb1.setChecked(True)
        self._mode_group.addButton(rb1, 0)
        self._mode_group.addButton(rb2, 1)
        self._mode_group.buttonClicked.connect(self._on_mode_changed)
        mode_l.addWidget(rb1)
        mode_l.addWidget(rb2)

        # 掩膜操作按钮（模式二专用）
        mask_h = QHBoxLayout()
        self._btn_draw_mask = QPushButton("绘制掩膜区域")
        self._btn_draw_mask.setStyleSheet("background:#FF9800;color:white;font-weight:bold;")
        self._btn_draw_mask.clicked.connect(self._open_mask_dialog)
        self._btn_draw_mask.setVisible(False)
        mask_h.addWidget(self._btn_draw_mask)
        self._lbl_mask_status = QLabel("未设置掩膜")
        self._lbl_mask_status.setVisible(False)
        mask_h.addWidget(self._lbl_mask_status)
        mask_h.addStretch()
        mode_l.addLayout(mask_h)
        l.addWidget(g_mode)

        # 裁剪设置
        trim_h = QHBoxLayout()
        trim_h.addWidget(QLabel("截去开头(s):"))
        self.t1_trim_start = QDoubleSpinBox()
        self.t1_trim_start.setRange(0, 9999); self.t1_trim_start.setDecimals(1)
        self.t1_trim_start.setValue(0); self.t1_trim_start.setMaximumWidth(80)
        trim_h.addWidget(self.t1_trim_start)
        trim_h.addWidget(QLabel("截去结尾(s):"))
        self.t1_trim_end = QDoubleSpinBox()
        self.t1_trim_end.setRange(0, 9999); self.t1_trim_end.setDecimals(1)
        self.t1_trim_end.setValue(0); self.t1_trim_end.setMaximumWidth(80)
        trim_h.addWidget(self.t1_trim_end)
        trim_h.addStretch()
        l.addLayout(trim_h)

        # 运行按钮
        btn_h = QHBoxLayout()
        self.btn_split = QPushButton("1. 开始分割")
        self.btn_split.clicked.connect(self._run_split)
        self.btn_split.setStyleSheet("background:#2196F3;color:white;font-weight:bold;padding:8px")
        btn_h.addWidget(self.btn_split)
        l.addLayout(btn_h)

        self.pbar1 = QProgressBar(); self.pbar1.setVisible(False)
        l.addWidget(self.pbar1)
        self.lbl1 = QLabel(""); self.lbl1.setFont(f)
        l.addWidget(self.lbl1)

        # ---- 文件管理面板（v0.3.2 新增，分割完成后显示）----
        self._grp_file_mgmt = QGroupBox("分割文件管理（重命名 / 归类到子目录）")
        self._grp_file_mgmt.setVisible(False)
        fm_l = QVBoxLayout(self._grp_file_mgmt)

        self._lbl_fm_hint = QLabel("编辑「新文件名」和「目标子目录」列，点击「应用」执行操作")
        self._lbl_fm_hint.setStyleSheet("color:#666; font-size:11px;")
        fm_l.addWidget(self._lbl_fm_hint)

        self.t1_file_table = QTableWidget()
        self.t1_file_table.setAlternatingRowColors(True)
        self.t1_file_table.setFont(QFont("Microsoft YaHei", 9))
        fm_l.addWidget(self.t1_file_table)

        fm_btn = QHBoxLayout()
        fm_btn.addWidget(QLabel("快捷操作:"))
        self._btn_group_by_video = QPushButton("按视频分组", clicked=self._file_table_group_by_video)
        fm_btn.addWidget(self._btn_group_by_video)
        self._btn_auto_detect = QPushButton("自动识别", clicked=self._file_table_auto_detect)
        self._btn_auto_detect.setStyleSheet("background:#2196F3;color:white;")
        fm_btn.addWidget(self._btn_auto_detect)
        fm_btn.addWidget(QLabel("按列归类:"))
        self._cmb_classify = QComboBox()
        self._cmb_classify.addItem("— 选择列 —")
        self._cmb_classify.setFixedWidth(120)
        fm_btn.addWidget(self._cmb_classify)
        self._btn_classify = QPushButton("执行", clicked=self._file_table_classify)
        fm_btn.addWidget(self._btn_classify)
        fm_btn.addStretch()
        self._btn_apply_files = QPushButton("应用", clicked=self._apply_file_operations)
        self._btn_apply_files.setStyleSheet("background:#4CAF50;color:white;font-weight:bold;")
        fm_btn.addWidget(self._btn_apply_files)
        fm_l.addLayout(fm_btn)

        l.addWidget(self._grp_file_mgmt)

        l.addStretch()
        self.tabs.addTab(w, "1. 视频分割")

    def _on_mode_changed(self, btn):
        is_mask = (self._mode_group.id(btn) == 1)
        self.split_mode = "mask" if is_mask else "4way"
        self._btn_draw_mask.setVisible(is_mask)
        self._lbl_mask_status.setVisible(is_mask)

    def _open_mask_dialog(self):
        raw = self.t1_raw.toPlainText().strip()
        if not raw or not os.path.isdir(raw):
            QMessageBox.warning(self, "错误", "请先选择Raw视频目录")
            return
        # 找第一个视频的首帧
        videos = sorted([f for f in os.listdir(raw)
                         if f.lower().endswith(('.avi', '.mp4')) and not f.startswith('~$')])
        if not videos:
            QMessageBox.warning(self, "错误", "目录下没有视频文件")
            return
        first_video = os.path.join(raw, videos[0])
        cap = cv2.VideoCapture(first_video)
        ret, frame = cap.read()
        cap.release()
        if not ret:
            QMessageBox.warning(self, "错误", "无法读取视频首帧")
            return

        dlg = MaskDrawDialog(frame, self)
        if dlg.exec() == QDialog.Accepted:
            self.mask_rect = dlg.get_rect()
            self.mask_shape = dlg.get_shape_type()
            shape_type = self.mask_shape
            x1, y1, x2, y2 = self.mask_rect
            if shape_type == "圆形":
                self.mask_data = dlg.get_shape_data()
                info = f"圆心({self.mask_data[0]:.0f},{self.mask_data[1]:.0f}) r={self.mask_data[2]:.0f}"
            elif shape_type == "多边形":
                self.mask_data = dlg.get_shape_data()
                n_edges = len(self.mask_data) - 1  # 闭合多边形：末点=首点
                info = f"{n_edges}边形"
            else:
                info = ""
            self._lbl_mask_status.setText(
                f"{shape_type}掩膜: {x1:.0f},{y1:.0f} → {x2:.0f},{y2:.0f} ({x2-x1:.0f}×{y2-y1:.0f}px) {info}")

    def _run_split(self):
        try:
            self._do_run_split()
        except Exception as e:
            import traceback
            QMessageBox.critical(self, "分割错误", f"{e}\n\n{traceback.format_exc()}")
            if hasattr(self, 'btn_split'):
                self.btn_split.setEnabled(True)
            if hasattr(self, 'pbar1'):
                self.pbar1.setVisible(False)

    def _do_run_split(self):
        raw = self.t1_raw.toPlainText().strip()
        out = self.t1_out.toPlainText().strip()
        if not raw or not out:
            QMessageBox.warning(self, "错误", "请设置路径")
            return
        self.raw_dir = raw
        self.out_dir = out
        self._derive_paths(out)
        os.makedirs(self.split_dir, exist_ok=True)

        if self.split_mode == "mask":
            if self.mask_rect is None:
                QMessageBox.warning(self, "错误", "请先绘制掩膜区域")
                return

        self.pbar1.setVisible(True)
        self.btn_split.setEnabled(False)

        trim_s = self.t1_trim_start.value()
        trim_e = self.t1_trim_end.value()

        # 清理旧的 worker（断开信号避免 finished 回调干扰新 Worker）
        if hasattr(self, 'split_worker') and self.split_worker is not None:
            try:
                if self.split_worker.isRunning():
                    try:
                        # 断开旧信号，防止回调操作新 Worker 状态
                        self.split_worker.finished.disconnect()
                    except Exception:
                        pass
                    self.split_worker.wait(3000)
            except Exception:
                pass
            self.split_worker = None

        if self.split_mode == "4way":
            self.split_worker = SplitWorker(raw, self.split_dir, trim_start=trim_s, trim_end=trim_e)
        else:
            self.split_worker = MaskSplitWorker(raw, self.split_dir,
                                                 self.mask_rect, self.mask_shape,
                                                 self.mask_data, trim_s, trim_e)

        self.split_worker.progress.connect(lambda c, t, s: self._pb(self.pbar1, self.lbl1, c, t, s))
        self.split_worker.finished.connect(self._on_split_done)
        self.split_worker.start()

    def _on_split_done(self, ids):
        self.mouse_ids = sorted(ids)
        self.split_done = True
        self.btn_split.setEnabled(True)
        self.lbl1.setText(f"分割完成: {len(self.mouse_ids)} 个视频文件")

        # v0.3.2: 填充文件管理表格 + 展开面板（不再自动跳转 Tab2）
        self._populate_file_table()
        self._grp_file_mgmt.setVisible(True)

        # 更新 Tab2 状态
        self._lbl2_split_status.setText(f"已分割: {len(self.mouse_ids)} 个视频文件 — 请点击开始追踪")
        self.btn_track.setEnabled(True)

    # ========================= TAB 2: 追踪 =========================
    def _build_tab2(self):
        w = QWidget()
        l = QVBoxLayout(w)
        f = QFont("Microsoft YaHei", 10)

        g1 = QGroupBox("分割状态")
        g1l = QVBoxLayout(g1)
        self._lbl2_split_status = QLabel("请在 Tab1 完成视频分割")
        self._lbl2_split_status.setFont(f)
        g1l.addWidget(self._lbl2_split_status)
        l.addWidget(g1)

        g2 = QGroupBox("追踪设置")
        g2l = QVBoxLayout(g2)
        hh = QHBoxLayout()
        self.btn_track = QPushButton("2. 开始追踪")
        self.btn_track.clicked.connect(self._run_track)
        self.btn_track.setStyleSheet("background:#4CAF50;color:white;font-weight:bold;padding:8px")
        self.btn_track.setEnabled(False)
        hh.addWidget(self.btn_track)
        g2l.addLayout(hh)
        self.pbar2 = QProgressBar(); self.pbar2.setVisible(False)
        g2l.addWidget(self.pbar2)
        self.lbl2 = QLabel(""); self.lbl2.setFont(f)
        g2l.addWidget(self.lbl2)
        l.addWidget(g2)

        # 或：加载已分割视频直接追踪
        g_split = QGroupBox("或：加载已分割视频")
        gs_l = QGridLayout(g_split)
        gs_l.addWidget(QLabel("已分割视频目录:"), 0, 0)
        self.t2_split = QTextEdit(); self.t2_split.setMaximumHeight(26)
        gs_l.addWidget(self.t2_split, 0, 1)
        gs_l.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self.t2_split)), 0, 2)
        gs_l.addWidget(QLabel("输出目录:"), 1, 0)
        self.t2_out = QTextEdit(); self.t2_out.setMaximumHeight(26)
        gs_l.addWidget(self.t2_out, 1, 1)
        gs_l.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self.t2_out)), 1, 2)
        gs_l.addWidget(QPushButton("使用已分割视频追踪", clicked=self._use_split_track), 2, 0, 1, 3)
        l.addWidget(g_split)
        l.addStretch()
        self.tabs.addTab(w, "2. 追踪")

    def _run_track(self):
        if not self.split_done:
            QMessageBox.warning(self, "错误", "请先在 Tab1 完成视频分割")
            return
        if not self.split_dir or not os.path.isdir(self.split_dir):
            QMessageBox.warning(self, "错误", "split 目录不存在")
            return
        self.btn_track.setEnabled(False)
        self.pbar2.setVisible(True)
        os.makedirs(self.bg_dir, exist_ok=True)
        os.makedirs(self.csv_dir, exist_ok=True)
        self.track_worker = TrackWorker(self.split_dir, self.bg_dir, self.csv_dir, mask_dir=self.mask_dir)
        self.track_worker.progress.connect(lambda c, t, s: self._pb(self.pbar2, self.lbl2, c, t, s))
        self.track_worker.finished.connect(self._on_track_done)
        self.track_worker.start()

    def _on_track_done(self):
        self.track_done = True
        self.lbl2.setText("追踪完成")
        self.btn_track.setEnabled(True)
        # 自动检测标定小鼠列表
        self._refresh_calib_mice()
        # 自动填充 3CT 数据源
        self._sync_3ct_sources()
        self.tabs.setCurrentIndex(2)

    def _use_split_track(self):
        """加载已分割视频并开始追踪"""
        split_dir = self.t2_split.toPlainText().strip()
        out_dir = self.t2_out.toPlainText().strip() or self.t1_out.toPlainText().strip()
        if not split_dir or not out_dir:
            QMessageBox.warning(self, "错误", "请填写已分割视频目录和输出目录")
            return
        if not os.path.isdir(split_dir):
            QMessageBox.warning(self, "错误", "split 目录无效")
            return
        self.split_dir = split_dir
        self.out_dir = out_dir
        self._derive_paths(out_dir)
        os.makedirs(self.bg_dir, exist_ok=True)
        os.makedirs(self.csv_dir, exist_ok=True)
        os.makedirs(self.analyzed_dir, exist_ok=True)
        self.split_done = True
        self.mouse_ids = sorted(
            set(os.path.basename(f).rsplit('.', 1)[0] for f in
                glob.glob(os.path.join(split_dir, "**", "*.mp4"), recursive=True) +
                glob.glob(os.path.join(split_dir, "**", "*.avi"), recursive=True)))
        self._lbl2_split_status.setText(f"已加载分割视频: {len(self.mouse_ids)} 个")
        self.btn_track.setEnabled(True)
        # 直接开始追踪
        self._run_track()

    def _use_existing(self):
        csv = self.t3_csv.toPlainText().strip()
        bg = self.t3_bg.toPlainText().strip()
        out = self.t3_out2.toPlainText().strip() or self.t1_out.toPlainText().strip()
        if not csv or not bg or not out:
            QMessageBox.warning(self, "错误", "请填写CSV、背景图和输出目录")
            return
        if not os.path.isdir(csv) or not os.path.isdir(bg):
            QMessageBox.warning(self, "错误", "CSV 或背景图目录无效")
            return
        self.csv_dir = csv; self.bg_dir = bg; self.out_dir = out
        self._derive_paths(out)
        os.makedirs(self.split_dir, exist_ok=True)
        os.makedirs(self.analyzed_dir, exist_ok=True)
        self.split_done = self.track_done = True
        csv_files = [f for f in os.listdir(csv) if f.endswith('.csv')]
        # 去重：去掉 _phase1/_phase2/_phase3 等后缀，仅保留唯一切片ID
        seen = set()
        mouse_ids = []
        for f in csv_files:
            mid = f.replace('.csv', '')
            # 剥离已知后缀
            for suffix in ['_phase1', '_phase2', '_phase3', '_old', '_new', '_OF', '_crop']:
                if mid.endswith(suffix):
                    mid = mid[:-len(suffix)]
                    break
            if mid not in seen:
                seen.add(mid)
                mouse_ids.append(mid)
        self.mouse_ids = sorted(mouse_ids)
        self.lbl2.setText(f"已加载: {len(self.mouse_ids)} 个文件")
        self._refresh_calib_mice()
        self._sync_3ct_sources()
        self.tabs.setCurrentIndex(2)

    def _refresh_calib_mice(self):
        """刷新 Tab3 中可标定小鼠列表"""
        if "3CT" in self.behavior_type and self.csv_dir and os.path.isdir(self.csv_dir):
            self._calib_mice = self._get_3ct_mice()
        elif self.bg_dir and os.path.isdir(self.bg_dir):
            self._calib_mice = sorted([
                f.replace('.png', '') for f in os.listdir(self.bg_dir)
                if f.endswith('.png') and not f.startswith('~$')
            ])
        if not self._calib_mice and self.csv_dir and os.path.isdir(self.csv_dir):
            self._calib_mice = sorted([
                f.replace('.csv', '') for f in os.listdir(self.csv_dir)
                if f.endswith('.csv') and not f.startswith('~$')
            ])
        if self._calib_mice:
            self._calib_cur_idx = 0
            self._load_calibs_from_disk()
            self._update_tab3_nav()

    # ========================= TAB 3: 区域参数配置及分析 =========================
    def _build_tab3(self):
        w = QWidget()
        l = QVBoxLayout(w)
        f = QFont("Microsoft YaHei", 10)

        # 行为学类型选择
        g_type = QGroupBox("行为学类型")
        type_l = QHBoxLayout(g_type)
        type_l.addWidget(QLabel("选择类型:"))
        self.combo_type = QComboBox()
        self.combo_type.addItems(["旷场 (OF)", "新物体识别 (NOR)", "十字高架 (EPM)", "三箱社交 (3CT)"])
        self.combo_type.currentTextChanged.connect(self._on_type_changed)
        type_l.addWidget(self.combo_type, 1)
        type_l.addStretch()
        l.addWidget(g_type)

        # 或：使用已有追踪数据
        g_load = QGroupBox("或：跳过Tab1-2，直接加载已有数据")
        gl_load = QGridLayout(g_load)
        gl_load.addWidget(QLabel("CSV目录:"), 0, 0)
        self.t3_csv = QTextEdit(); self.t3_csv.setMaximumHeight(26)
        gl_load.addWidget(self.t3_csv, 0, 1)
        gl_load.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self.t3_csv)), 0, 2)
        gl_load.addWidget(QLabel("背景图目录:"), 1, 0)
        self.t3_bg = QTextEdit(); self.t3_bg.setMaximumHeight(26)
        gl_load.addWidget(self.t3_bg, 1, 1)
        gl_load.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self.t3_bg)), 1, 2)
        gl_load.addWidget(QLabel("输出目录:"), 2, 0)
        self.t3_out2 = QTextEdit(); self.t3_out2.setMaximumHeight(26)
        gl_load.addWidget(self.t3_out2, 2, 1)
        gl_load.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self.t3_out2)), 2, 2)
        gl_load.addWidget(QPushButton("使用已有数据", clicked=self._use_existing), 3, 0, 1, 3)
        l.addWidget(g_load)

        # 状态行
        self._lbl3_status = QLabel("请先在 Tab1-2 完成视频处理，或加载已有数据")
        self._lbl3_status.setFont(f)
        l.addWidget(self._lbl3_status)

        # 区域标定区（根据行为学类型动态变化）
        self._calib_group = QGroupBox("区域参数配置")
        self._calib_layout = QVBoxLayout(self._calib_group)

        # 导航栏
        nav_h = QHBoxLayout()
        self._btn3_prev = QPushButton("◀ 上一只")
        self._btn3_prev.clicked.connect(self._calib_nav_prev)
        nav_h.addWidget(self._btn3_prev)
        self._lbl3_mouse = QLabel("无数据")
        self._lbl3_mouse.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        nav_h.addWidget(self._lbl3_mouse, 1)
        self._btn3_next = QPushButton("下一只 ▶")
        self._btn3_next.clicked.connect(self._calib_nav_next)
        nav_h.addWidget(self._btn3_next)
        self._calib_layout.addLayout(nav_h)

        # OF/NOR/EPM 共有的操作按钮区域
        self._calib_op_layout = QHBoxLayout()
        self._calib_layout.addLayout(self._calib_op_layout)

        # QGraphicsView
        self._calib_scene = QGraphicsScene()
        self._calib_view = QGraphicsView(self._calib_scene)
        self._calib_view.setMinimumSize(640, 350)
        self._calib_view.setFocusPolicy(Qt.StrongFocus)
        self._calib_layout.addWidget(self._calib_view, 1)

        # 微调面板
        fine_g = QGroupBox("微调（选中矩形后操作）")
        fine_l = QGridLayout(fine_g)
        fine_l.addWidget(QLabel("选中:"), 0, 0)
        self._lbl3_selected = QLabel("无")
        fine_l.addWidget(self._lbl3_selected, 0, 1, 1, 7)
        self._spin_x1 = QDoubleSpinBox(); self._spin_x1.setRange(0, 9999); self._spin_x1.setDecimals(1)
        self._spin_y1 = QDoubleSpinBox(); self._spin_y1.setRange(0, 9999); self._spin_y1.setDecimals(1)
        self._spin_x2 = QDoubleSpinBox(); self._spin_x2.setRange(0, 9999); self._spin_x2.setDecimals(1)
        self._spin_y2 = QDoubleSpinBox(); self._spin_y2.setRange(0, 9999); self._spin_y2.setDecimals(1)
        fine_l.addWidget(QLabel("X1:"), 1, 0); fine_l.addWidget(self._spin_x1, 1, 1)
        fine_l.addWidget(QLabel("Y1:"), 1, 2); fine_l.addWidget(self._spin_y1, 1, 3)
        fine_l.addWidget(QLabel("X2:"), 1, 4); fine_l.addWidget(self._spin_x2, 1, 5)
        fine_l.addWidget(QLabel("Y2:"), 1, 6); fine_l.addWidget(self._spin_y2, 1, 7)
        self._spin_x1.valueChanged.connect(self._on_spin_rect)
        self._spin_y1.valueChanged.connect(self._on_spin_rect)
        self._spin_x2.valueChanged.connect(self._on_spin_rect)
        self._spin_y2.valueChanged.connect(self._on_spin_rect)
        fine_l.addWidget(QLabel("方向键=微移 | Shift+方向=大步 | 拖四角=缩放"), 2, 0, 1, 8)
        self._calib_layout.addWidget(fine_g)
        self._spin_updating = False

        # 底部按钮
        bot_h = QHBoxLayout()
        self._btn_save_calibs = QPushButton("保存全部标定")
        self._btn_save_calibs.setStyleSheet("background:#4CAF50;color:white;")
        self._btn_save_calibs.clicked.connect(self._save_all_calibs)
        bot_h.addWidget(self._btn_save_calibs)
        self._btn_apply_all = QPushButton("应用到全部")
        self._btn_apply_all.setStyleSheet("background:#E91E63;color:white;")
        self._btn_apply_all.clicked.connect(self._apply_all_calibs)
        bot_h.addWidget(self._btn_apply_all)
        bot_h.addStretch()
        self._calib_layout.addLayout(bot_h)

        l.addWidget(self._calib_group)

        # 分析区域
        g_analysis = QGroupBox("运行分析")
        ana_l = QVBoxLayout(g_analysis)
        ana_p = QHBoxLayout()
        ana_p.addWidget(QLabel("实验时长(分钟):"))
        self._t3_time = QLineEdit("5")
        self._t3_time.setMaximumWidth(60)
        ana_p.addWidget(self._t3_time)
        ana_p.addStretch()
        ana_l.addLayout(ana_p)

        self._btn_analyze = QPushButton("运行分析")
        self._btn_analyze.setFont(QFont("Microsoft YaHei", 13))
        self._btn_analyze.setStyleSheet("background:#4CAF50;color:white;padding:10px")
        self._btn_analyze.clicked.connect(self._run_analysis)
        ana_l.addWidget(self._btn_analyze)

        self._pbar3 = QProgressBar(); self._pbar3.setVisible(False)
        ana_l.addWidget(self._pbar3)
        self._lbl3_result = QLabel("")
        self._lbl3_result.setWordWrap(True)
        ana_l.addWidget(self._lbl3_result)
        l.addWidget(g_analysis)

        l.addStretch()
        self.tabs.addTab(w, "3. 参数配置与分析")

        # 初始化场景事件
        self._calib_scene.selectionChanged.connect(self._on_calib_selection_changed)
        self._on_type_changed(self.combo_type.currentText())

    def _on_type_changed(self, text):
        self.behavior_type = text
        # 清理旧的3CT状态标签（避免重复添加）
        if hasattr(self, '_lbl_3ct_status') and self._lbl_3ct_status is not None:
            self._lbl_3ct_status.deleteLater()
            self._lbl_3ct_status = None
        # 清理旧的3CT数据源面板（避免残留在非3CT界面）
        if hasattr(self, '_grp_3ct_source') and self._grp_3ct_source is not None:
            self._grp_3ct_source.deleteLater()
            self._grp_3ct_source = None
        # 断开旧社交侧下拉框信号，防止访问已销毁控件
        if hasattr(self, '_combo_social_side') and self._combo_social_side is not None:
            try:
                self._combo_social_side.currentTextChanged.disconnect()
            except Exception:
                pass
            self._combo_social_side = None
        # 清理操作区
        while self._calib_op_layout.count():
            item = self._calib_op_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self._calib_rects.clear()
        self._calib_scene.clear()
        self._lbl3_selected.setText("无")
        self._calib_p2cm = None

        if "OF" in text:
            self._build_of_ops()
        elif "NOR" in text:
            self._build_nor_ops()
        elif "EPM" in text:
            self._build_epm_ops()
        elif "3CT" in text:
            self._build_3ct_ops()
            self._build_3ct_data_source()

        # 重新加载与当前类型匹配的标定数据
        self._load_calibs_from_disk()
        self._update_tab3_nav()

    def _build_of_ops(self):
        """旷场：一个 Arena 矩形 + 比例尺"""
        btn_draw_arena = QPushButton("画旷场矩形")
        btn_draw_arena.clicked.connect(lambda: self._start_draw_rect("arena"))
        self._calib_op_layout.addWidget(btn_draw_arena)

        btn_auto = QPushButton("自动检测")
        btn_auto.setStyleSheet("background:#FF9800;color:white;")
        btn_auto.clicked.connect(self._auto_detect_arena)
        self._calib_op_layout.addWidget(btn_auto)

        self._calib_op_layout.addWidget(QLabel("  Arena宽度(cm):"))
        self._t3_arena_cm = QLineEdit("40")
        self._t3_arena_cm.setMaximumWidth(50)
        self._calib_op_layout.addWidget(self._t3_arena_cm)

        btn_scale = QPushButton("画比例尺线")
        btn_scale.clicked.connect(lambda: self._start_draw_rect("scale"))
        self._calib_op_layout.addWidget(btn_scale)

        btn_confirm = QPushButton("确认比例尺")
        btn_confirm.clicked.connect(self._confirm_scale)
        self._calib_op_layout.addWidget(btn_confirm)

        self._calib_op_layout.addStretch()

    def _build_nor_ops(self):
        """NOR：两个物体圆圈的矩形标定（用矩形框选旧/新物体区域）"""
        btn_old = QPushButton("标记旧物体")
        btn_old.setStyleSheet("color:magenta;font-weight:bold;")
        btn_old.clicked.connect(lambda: self._start_draw_rect("old_object"))
        self._calib_op_layout.addWidget(btn_old)

        btn_new = QPushButton("标记新物体")
        btn_new.setStyleSheet("color:#00CCCC;font-weight:bold;")
        btn_new.clicked.connect(lambda: self._start_draw_rect("new_object"))
        self._calib_op_layout.addWidget(btn_new)

        btn_arena = QPushButton("画Arena矩形")
        btn_arena.clicked.connect(lambda: self._start_draw_rect("arena"))
        self._calib_op_layout.addWidget(btn_arena)

        self._calib_op_layout.addWidget(QLabel("  Arena宽度(cm):"))
        self._t3_arena_cm = QLineEdit("40")
        self._t3_arena_cm.setMaximumWidth(50)
        self._calib_op_layout.addWidget(self._t3_arena_cm)

        btn_scale = QPushButton("画比例尺线")
        btn_scale.clicked.connect(lambda: self._start_draw_rect("scale"))
        self._calib_op_layout.addWidget(btn_scale)

        btn_confirm = QPushButton("确认比例尺")
        btn_confirm.clicked.connect(self._confirm_scale)
        self._calib_op_layout.addWidget(btn_confirm)

        self._calib_op_layout.addStretch()

    def _build_epm_ops(self):
        """EPM：开臂框 + 闭臂框 + 比例尺"""
        btn_open = QPushButton("画开臂框")
        btn_open.setStyleSheet("background:#E91E63;color:white;")
        btn_open.clicked.connect(lambda: self._start_draw_rect("open_arm"))
        self._calib_op_layout.addWidget(btn_open)

        btn_del_open = QPushButton("删上一个开臂")
        btn_del_open.clicked.connect(self._del_last_open)
        self._calib_op_layout.addWidget(btn_del_open)

        btn_close = QPushButton("画闭臂框")
        btn_close.setStyleSheet("background:#2196F3;color:white;")
        btn_close.clicked.connect(lambda: self._start_draw_rect("close_arm"))
        self._calib_op_layout.addWidget(btn_close)

        btn_del_close = QPushButton("删上一个闭臂")
        btn_del_close.clicked.connect(self._del_last_close)
        self._calib_op_layout.addWidget(btn_del_close)

        btn_finish = QPushButton("完成绘制")
        btn_finish.setStyleSheet("background:#4CAF50;color:white;")
        btn_finish.clicked.connect(self._finish_drawing)
        self._calib_op_layout.addWidget(btn_finish)

        self._calib_op_layout.addWidget(QLabel("  比例尺(cm):"))
        self._t3_arena_cm = QLineEdit("40")
        self._t3_arena_cm.setMaximumWidth(50)
        self._calib_op_layout.addWidget(self._t3_arena_cm)

        btn_scale = QPushButton("画比例尺线")
        btn_scale.clicked.connect(lambda: self._start_draw_rect("scale"))
        self._calib_op_layout.addWidget(btn_scale)

        btn_confirm = QPushButton("确认比例尺")
        btn_confirm.clicked.connect(self._confirm_scale)
        self._calib_op_layout.addWidget(btn_confirm)

        # 计数
        self._lbl_open_cnt = QLabel("开:0")
        self._calib_op_layout.addWidget(self._lbl_open_cnt)
        self._lbl_close_cnt = QLabel("闭:0")
        self._calib_op_layout.addWidget(self._lbl_close_cnt)

        self._calib_op_layout.addStretch()

    def _build_3ct_ops(self):
        """三箱社交：左/右腔室 + 左/右交互区 + 社交侧选择 + 比例尺"""
        # 社交侧初始化
        if not hasattr(self, '_combo_social_side'):
            self._combo_social_side = None
        if not hasattr(self, '_lbl_3ct_status'):
            self._lbl_3ct_status = None

        btn_left = QPushButton("画左腔室")
        btn_left.setStyleSheet("background:#FFD54F;font-weight:bold;")
        btn_left.clicked.connect(lambda: self._start_draw_rect("left_chamber"))
        self._calib_op_layout.addWidget(btn_left)

        btn_right = QPushButton("画右腔室")
        btn_right.setStyleSheet("background:#FFD54F;font-weight:bold;")
        btn_right.clicked.connect(lambda: self._start_draw_rect("right_chamber"))
        self._calib_op_layout.addWidget(btn_right)

        btn_left_zone = QPushButton("画左交互区")
        btn_left_zone.setStyleSheet("color:red;font-weight:bold;")
        btn_left_zone.clicked.connect(lambda: self._start_draw_rect("left_zone"))
        self._calib_op_layout.addWidget(btn_left_zone)

        btn_right_zone = QPushButton("画右交互区")
        btn_right_zone.setStyleSheet("color:#2196F3;font-weight:bold;")
        btn_right_zone.clicked.connect(lambda: self._start_draw_rect("right_zone"))
        self._calib_op_layout.addWidget(btn_right_zone)

        self._calib_op_layout.addWidget(QLabel("  社交侧:"))
        self._combo_social_side = QComboBox()
        self._combo_social_side.addItems(["左侧", "右侧"])
        self._calib_op_layout.addWidget(self._combo_social_side)

        self._calib_op_layout.addWidget(QLabel("  比例尺(cm):"))
        self._t3_arena_cm = QLineEdit("40")
        self._t3_arena_cm.setMaximumWidth(50)
        self._calib_op_layout.addWidget(self._t3_arena_cm)

        btn_scale = QPushButton("画比例尺线")
        btn_scale.clicked.connect(lambda: self._start_draw_rect("scale"))
        self._calib_op_layout.addWidget(btn_scale)

        btn_confirm = QPushButton("确认比例尺")
        btn_confirm.clicked.connect(self._confirm_scale)
        self._calib_op_layout.addWidget(btn_confirm)

        self._calib_op_layout.addStretch()

        # 状态标签
        self._lbl_3ct_status = QLabel("左腔❌ 右腔❌ 左区❌ 右区❌")
        self._calib_layout.addWidget(self._lbl_3ct_status)

    def _build_3ct_data_source(self):
        """构建三箱三阶段数据源输入区域（追加到 calib_layout 底部）"""
        # 清理旧的
        if hasattr(self, '_grp_3ct_source') and self._grp_3ct_source:
            self._grp_3ct_source.deleteLater()
            self._grp_3ct_source = None

        grp = QGroupBox("三阶段数据源")
        gl = QGridLayout(grp)

        # Phase 1
        gl.addWidget(QLabel("Phase 1 CSV:"), 0, 0)
        self._t3_p1_csv = QTextEdit(); self._t3_p1_csv.setMaximumHeight(26)
        gl.addWidget(self._t3_p1_csv, 0, 1)
        gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_p1_csv)), 0, 2)

        # Phase 2
        gl.addWidget(QLabel("Phase 2 CSV:"), 1, 0)
        self._t3_p2_csv = QTextEdit(); self._t3_p2_csv.setMaximumHeight(26)
        gl.addWidget(self._t3_p2_csv, 1, 1)
        gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_p2_csv)), 1, 2)

        # Phase 3
        gl.addWidget(QLabel("Phase 3 CSV:"), 2, 0)
        self._t3_p3_csv = QTextEdit(); self._t3_p3_csv.setMaximumHeight(26)
        gl.addWidget(self._t3_p3_csv, 2, 1)
        gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_p3_csv)), 2, 2)

        # 背景图目录
        gl.addWidget(QLabel("背景图目录:"), 3, 0)
        self._t3_3ct_bg = QTextEdit(); self._t3_3ct_bg.setMaximumHeight(26)
        gl.addWidget(self._t3_3ct_bg, 3, 1)
        gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_3ct_bg)), 3, 2)

        # 同目录模式复选框
        self._chk_single_dir = QCheckBox("三阶段在同一目录下（使用 _phase1/2/3 后缀匹配）")
        self._chk_single_dir.toggled.connect(self._on_3ct_dir_mode_changed)
        gl.addWidget(self._chk_single_dir, 4, 0, 1, 3)

        self._calib_layout.addWidget(grp)
        self._grp_3ct_source = grp

    def _on_3ct_dir_mode_changed(self, checked):
        """勾选"同目录"时禁用 P2/P3 输入框，复用 P1 路径"""
        if self._t3_p2_csv:
            self._t3_p2_csv.setEnabled(not checked)
        if self._t3_p3_csv:
            self._t3_p3_csv.setEnabled(not checked)
        if checked and self._t3_p1_csv:
            p1 = self._t3_p1_csv.toPlainText().strip()
            if p1:
                if self._t3_p2_csv:
                    self._t3_p2_csv.setText(p1)
                if self._t3_p3_csv:
                    self._t3_p3_csv.setText(p1)

    # ---- 标定导航 ----
    def _update_tab3_nav(self):
        if self._calib_mice:
            if not self.split_done:
                self._refresh_calib_mice()
            if self._calib_cur_idx < 0:
                self._calib_cur_idx = 0
            self._calib_nav_to(self._calib_cur_idx)
            self._lbl3_status.setText(
                f"类型: {self.behavior_type} | 已标定: {len(self._calibs)} 只")

    def _calib_nav_to(self, idx):
        if idx < 0 or idx >= len(self._calib_mice):
            return
        self._auto_save_calib_current()
        self._calib_cur_idx = idx
        mouse = self._calib_mice[idx]
        self._lbl3_mouse.setText(f"{mouse}  ({idx+1}/{len(self._calib_mice)})")

        # 加载背景图
        if "3CT" in self.behavior_type:
            # 优先使用三目录模式下的独立背景图目录
            bg_dir_3ct = (self._t3_3ct_bg.toPlainText().strip()
                          if hasattr(self, '_t3_3ct_bg') and self._t3_3ct_bg else "")
            if bg_dir_3ct and os.path.isdir(bg_dir_3ct):
                bg_path = os.path.join(bg_dir_3ct, mouse + '.png')
            elif self.bg_dir:
                bg_path = os.path.join(self.bg_dir, mouse + '_phase1.png')
            else:
                bg_path = None
        else:
            bg_path = os.path.join(self.bg_dir, mouse + '.png') if self.bg_dir else None
        if not bg_path or not os.path.exists(bg_path):
            # 回退到标定帧目录
            calib_frame_dir = os.path.join(self.out_dir, "tracked", "calib_frames")
            bg_path = os.path.join(calib_frame_dir, mouse + '.png')
        if bg_path and os.path.exists(bg_path):
            img = QImage(bg_path)
            if not img.isNull():
                self._calib_scene.clear()
                self._calib_rects.clear()
                self._calib_scene.addPixmap(QPixmap.fromImage(img))
                self._calib_view.setSceneRect(QPixmap.fromImage(img).rect())
        else:
            self._calib_scene.clear()
            self._calib_rects.clear()

        # 加载已有标定
        calib = self._calibs.get(mouse, {})
        if "OF" in self.behavior_type:
            if calib.get('arena'):
                a = calib['arena']
                self._add_calib_rect(a['x1'], a['y1'], a['x2'], a['y2'], "arena")
        elif "NOR" in self.behavior_type:
            if calib.get('arena'):
                a = calib['arena']
                self._add_calib_rect(a['x1'], a['y1'], a['x2'], a['y2'], "arena")
            if calib.get('old_object'):
                o = calib['old_object']
                self._add_calib_rect(o['cx'] - o['r'], o['cy'] - o['r'],
                                     o['cx'] + o['r'], o['cy'] + o['r'], "old_object")
            if calib.get('new_object'):
                n = calib['new_object']
                self._add_calib_rect(n['cx'] - n['r'], n['cy'] - n['r'],
                                     n['cx'] + n['r'], n['cy'] + n['r'], "new_object")
        elif "EPM" in self.behavior_type:
            for arm in calib.get('open_arms', []):
                self._add_calib_rect(arm['x1'], arm['y1'], arm['x2'], arm['y2'], "open_arm")
            for arm in calib.get('close_arms', []):
                self._add_calib_rect(arm['x1'], arm['y1'], arm['x2'], arm['y2'], "close_arm")
        elif "3CT" in self.behavior_type:
            for tag in ['left_chamber', 'right_chamber', 'left_zone', 'right_zone']:
                if calib.get(tag):
                    r = calib[tag]
                    self._add_calib_rect(r['x1'], r['y1'], r['x2'], r['y2'], tag)
            # 恢复社交侧下拉框
            if hasattr(self, '_combo_social_side') and self._combo_social_side:
                social = calib.get('social_side', 'left')
                self._combo_social_side.setCurrentIndex(0 if social == 'left' else 1)
            self._update_3ct_status()

        if calib.get('pixel2cm'):
            self._calib_p2cm = calib['pixel2cm']

        self._update_calib_counts()

    def _calib_nav_prev(self):
        self._calib_nav_to(max(0, self._calib_cur_idx - 1))

    def _calib_nav_next(self):
        self._calib_nav_to(min(len(self._calib_mice) - 1, self._calib_cur_idx + 1))

    def _auto_save_calib_current(self):
        if self._calib_cur_idx < 0 or not self._calib_mice:
            return
        mouse = self._calib_mice[self._calib_cur_idx]
        cfg = self._build_calib_from_rects()
        if cfg:
            cfg['pixel2cm'] = self._calib_p2cm or 1.0
            self._calibs[mouse] = cfg

    def _build_calib_from_rects(self):
        """从当前场景矩形构建标定配置"""
        if "OF" in self.behavior_type:
            for r in self._calib_rects:
                if r.data(0) == "arena":
                    return {'arena': {'x1': r.x1, 'y1': r.y1, 'x2': r.x2, 'y2': r.y2}}
        elif "NOR" in self.behavior_type:
            cfg = {}
            for r in self._calib_rects:
                if r.data(0) == "arena":
                    cfg['arena'] = {'x1': r.x1, 'y1': r.y1, 'x2': r.x2, 'y2': r.y2}
                elif r.data(0) == "old_object":
                    cfg['old_object'] = {
                        'cx': (r.x1 + r.x2) / 2, 'cy': (r.y1 + r.y2) / 2,
                        'r': max(r.x2 - r.x1, r.y2 - r.y1) / 2,
                        'inner_r': max(r.x2 - r.x1, r.y2 - r.y1) * 0.35
                    }
                elif r.data(0) == "new_object":
                    cfg['new_object'] = {
                        'cx': (r.x1 + r.x2) / 2, 'cy': (r.y1 + r.y2) / 2,
                        'r': max(r.x2 - r.x1, r.y2 - r.y1) / 2,
                        'inner_r': max(r.x2 - r.x1, r.y2 - r.y1) * 0.35
                    }
            return cfg if cfg else None
        elif "EPM" in self.behavior_type:
            cfg = {}
            open_arms = []; close_arms = []
            for r in self._calib_rects:
                arm = {'x1': r.x1, 'y1': r.y1, 'x2': r.x2, 'y2': r.y2}
                if r.data(0) == "open_arm":
                    open_arms.append(arm)
                elif r.data(0) == "close_arm":
                    close_arms.append(arm)
            if open_arms: cfg['open_arms'] = open_arms
            if close_arms: cfg['close_arms'] = close_arms
            return cfg if (open_arms or close_arms) else None
        elif "3CT" in self.behavior_type:
            return self._build_3ct_calib_from_rects()
        return None

    # ---- 矩形绘制 ----
    def _add_calib_rect(self, x1, y1, x2, y2, tag):
        """添加标定矩形到场景"""
        if tag == "arena":
            color = (255, 255, 0, 150)
        elif tag == "old_object":
            color = (200, 0, 200, 150)
        elif tag == "new_object":
            color = (0, 180, 180, 150)
        elif tag == "open_arm":
            color = (255, 50, 50, 180)
        elif tag == "close_arm":
            color = (50, 50, 255, 180)
        elif tag == "left_chamber":
            color = (255, 215, 0, 180)
        elif tag == "right_chamber":
            color = (255, 215, 0, 180)
        elif tag == "left_zone":
            color = (255, 0, 0, 180)
        elif tag == "right_zone":
            color = (0, 0, 255, 180)
        else:
            color = (255, 255, 0, 150)
        r = MovableRect(x1, y1, x2, y2, color)
        r.setData(0, tag)
        self._calib_rects.append(r)
        self._calib_scene.addItem(r)

    def _start_draw_rect(self, tag):
        self._draw_mode = tag
        self._click_points = []
        self._calib_view.setCursor(Qt.CrossCursor)
        self._orig_mouse = self._calib_view.mousePressEvent
        self._calib_view.mousePressEvent = self._draw_mouse_press

    # ---- 3CT 辅助方法 ----
    def _build_3ct_calib_from_rects(self):
        """从当前场景矩形构建 3CT 标定配置"""
        cfg = {}
        for r in self._calib_rects:
            tag = r.data(0)
            if tag in ("left_chamber", "right_chamber", "left_zone", "right_zone"):
                cfg[tag] = {"x1": r.x1, "y1": r.y1, "x2": r.x2, "y2": r.y2}

        # 提取社交侧
        if hasattr(self, '_combo_social_side') and self._combo_social_side:
            cfg["social_side"] = "left" if self._combo_social_side.currentIndex() == 0 else "right"
        else:
            cfg["social_side"] = "left"

        # 自动计算 arena = 左右腔室包围盒
        if "left_chamber" in cfg and "right_chamber" in cfg:
            lc = cfg["left_chamber"]; rc = cfg["right_chamber"]
            cfg["arena"] = {
                "x1": min(lc["x1"], rc["x1"]), "y1": min(lc["y1"], rc["y1"]),
                "x2": max(lc["x2"], rc["x2"]), "y2": max(lc["y2"], rc["y2"]),
            }
        cfg["pixel2cm"] = self._calib_p2cm or 1.0
        return cfg if len(cfg) > 2 else None

    def _update_3ct_status(self):
        """更新3CT标定状态标签"""
        if not hasattr(self, '_lbl_3ct_status') or self._lbl_3ct_status is None:
            return
        tags = {r.data(0) for r in self._calib_rects}
        parts = []
        for tag, label in [("left_chamber", "左腔"), ("right_chamber", "右腔"),
                            ("left_zone", "左区"), ("right_zone", "右区")]:
            parts.append(f"{label}{'✅' if tag in tags else '❌'}")
        self._lbl_3ct_status.setText(" ".join(parts))

    def _get_3ct_mice(self):
        """从 csv_dir 或三目录数据源提取三阶段完整的小鼠 ID"""
        import glob as _glob
        mice = []
        # 检查是否配置了三目录模式
        p1_dir = (self._t3_p1_csv.toPlainText().strip()
                  if hasattr(self, '_t3_p1_csv') and self._t3_p1_csv else "")
        p2_dir = (self._t3_p2_csv.toPlainText().strip()
                  if hasattr(self, '_t3_p2_csv') and self._t3_p2_csv else "")
        p3_dir = (self._t3_p3_csv.toPlainText().strip()
                  if hasattr(self, '_t3_p3_csv') and self._t3_p3_csv else "")
        is_single = (hasattr(self, '_chk_single_dir') and self._chk_single_dir
                     and self._chk_single_dir.isChecked())

        if p1_dir and p2_dir and p3_dir and not is_single:
            # 三目录模式：取同名 CSV 交集
            def csv_names(d):
                return {os.path.basename(f).replace('.csv', '')
                        for f in _glob.glob(os.path.join(d, '*.csv'))
                        if not os.path.basename(f).startswith('~$')}
            mice = sorted(csv_names(p1_dir) & csv_names(p2_dir) & csv_names(p3_dir))
        elif p1_dir:
            csv_dir = p1_dir
        else:
            csv_dir = self.csv_dir if hasattr(self, 'csv_dir') else ""
        if not mice:
            for f in sorted(_glob.glob(os.path.join(csv_dir if 'csv_dir' in dir() else ".", "*_phase1.csv"))):
                base = os.path.basename(f).replace("_phase1.csv", "")
                p2 = os.path.join(csv_dir, f"{base}_phase2.csv")
                p3 = os.path.join(csv_dir, f"{base}_phase3.csv")
                if os.path.exists(p2) and os.path.exists(p3):
                    mice.append(base)
        return mice

    def _draw_mouse_press(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = self._calib_view.mapToScene(event.position().toPoint())
        # 比例尺模式：收集两个点确认距离
        if self._draw_mode == "scale":
            self._click_points.append(pos)
            if len(self._click_points) == 1:
                self._lbl3_selected.setText(f"比例尺第一个点: ({pos.x():.0f}, {pos.y():.0f}) — 点击第二个点")
            elif len(self._click_points) == 2:
                self._calib_scale_start = (self._click_points[0].x(), self._click_points[0].y())
                self._calib_scale_end = (self._click_points[1].x(), self._click_points[1].y())
                self._lbl3_selected.setText(
                    f"比例尺: ({self._calib_scale_start[0]:.0f},{self._calib_scale_start[1]:.0f}) → "
                    f"({self._calib_scale_end[0]:.0f},{self._calib_scale_end[1]:.0f}) 点击\"确认比例尺\"")
                self._click_points = []
                self._finish_drawing()
            return
        # 矩形绘制模式
        self._click_points.append(pos)
        self._lbl3_selected.setText(f"画{self._draw_mode} — 点击两点")
        if len(self._click_points) == 2:
            p0, p1 = self._click_points
            x1, x2 = sorted([p0.x(), p1.x()])
            y1, y2 = sorted([p0.y(), p1.y()])
            self._add_calib_rect(x1, y1, x2, y2, self._draw_mode)
            self._click_points = []
            self._update_calib_counts()
            if "3CT" in self.behavior_type:
                self._update_3ct_status()
            # EPM 模式不结束，允许连续画框
            if "EPM" not in self.behavior_type:
                self._finish_drawing()

    def _finish_drawing(self):
        self._draw_mode = None
        self._click_points = []
        self._calib_view.setCursor(Qt.ArrowCursor)
        if hasattr(self, '_orig_mouse') and self._orig_mouse:
            self._calib_view.mousePressEvent = self._orig_mouse
        self._lbl3_selected.setText("无")

    def _del_last_open(self):
        for r in reversed(self._calib_rects):
            if r.data(0) == "open_arm":
                self._calib_scene.removeItem(r)
                self._calib_rects.remove(r)
                self._update_calib_counts()
                return

    def _del_last_close(self):
        for r in reversed(self._calib_rects):
            if r.data(0) == "close_arm":
                self._calib_scene.removeItem(r)
                self._calib_rects.remove(r)
                self._update_calib_counts()
                return

    def _update_calib_counts(self):
        if "EPM" in self.behavior_type and hasattr(self, '_lbl_open_cnt'):
            no = sum(1 for r in self._calib_rects if r.data(0) == "open_arm")
            nc = sum(1 for r in self._calib_rects if r.data(0) == "close_arm")
            self._lbl_open_cnt.setText(f"开:{no}")
            self._lbl_close_cnt.setText(f"闭:{nc}")

    # ---- 比例尺 ----
    def _confirm_scale(self):
        if self._calib_scale_start is None or self._calib_scale_end is None:
            QMessageBox.warning(self, "错误", "请先画比例尺线")
            return
        try:
            cm = float(self._t3_arena_cm.text().strip())
        except ValueError:
            QMessageBox.warning(self, "错误", "请输入有效数值")
            return
        px = ((self._calib_scale_start[0] - self._calib_scale_end[0])**2 +
              (self._calib_scale_start[1] - self._calib_scale_end[1])**2)**0.5
        self._calib_p2cm = cm / px if px > 0 else 1.0
        QMessageBox.information(self, "完成", f"比例尺: {self._calib_p2cm:.4f} pixel/cm")

    def _auto_detect_arena(self):
        if self._calib_cur_idx < 0:
            return
        csv_dir = self.csv_dir
        if not csv_dir or not os.path.isdir(csv_dir):
            QMessageBox.warning(self, "错误", "无CSV数据")
            return
        mouse = self._calib_mice[self._calib_cur_idx]
        csv_path = os.path.join(csv_dir, mouse + '.csv')
        if not os.path.exists(csv_path):
            QMessageBox.warning(self, "错误", f"无CSV: {mouse}")
            return
        df = pd.read_csv(csv_path)
        if 'X' not in df.columns:
            return
        xs = df['X'].dropna().values; ys = df['Y'].dropna().values
        ax1, ax2 = np.percentile(xs, [1, 99])
        ay1, ay2 = np.percentile(ys, [1, 99])
        mx = (ax2 - ax1) * 0.02; my = (ay2 - ay1) * 0.02
        self._add_calib_rect(ax1 - mx, ay1 - my, ax2 + mx, ay2 + my, "arena")

    def _on_calib_selection_changed(self):
        sel = self._calib_scene.selectedItems()
        if sel and isinstance(sel[0], MovableRect):
            r = sel[0]
            self._spin_updating = True
            self._spin_x1.setValue(r.x1); self._spin_y1.setValue(r.y1)
            self._spin_x2.setValue(r.x2); self._spin_y2.setValue(r.y2)
            self._lbl3_selected.setText(f"{r.data(0)} 矩形")
            self._spin_updating = False
        else:
            self._lbl3_selected.setText("无")

    def _on_spin_rect(self):
        if self._spin_updating:
            return
        sel = self._calib_scene.selectedItems()
        if not sel or not isinstance(sel[0], MovableRect):
            return
        r = sel[0]
        r.set_bounds(self._spin_x1.value(), self._spin_y1.value(),
                     self._spin_x2.value(), self._spin_y2.value())

    # ---- 标定保存/加载 ----
    def _save_all_calibs(self):
        self._auto_save_calib_current()
        if "OF" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "of_calibrations")
        elif "NOR" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "calibrations")
        elif "EPM" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "epm_calibrations")
        elif "3CT" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "3ct_calibrations")
        else:
            calib_dir = os.path.join(self.out_dir, "calibrations")
        os.makedirs(calib_dir, exist_ok=True)
        for mid, cfg in self._calibs.items():
            with open(os.path.join(calib_dir, f"{mid}.json"), 'w', encoding='utf-8') as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        QMessageBox.information(self, "完成", f"已保存 {len(self._calibs)} 只小鼠的标定")

    def _apply_all_calibs(self):
        self._auto_save_calib_current()
        if self._calib_cur_idx < 0:
            return
        mouse = self._calib_mice[self._calib_cur_idx]
        cfg = self._calibs.get(mouse)
        if not cfg:
            QMessageBox.warning(self, "错误", "当前小鼠无标定")
            return
        import copy
        for mid in self._calib_mice:
            self._calibs[mid] = copy.deepcopy(cfg)
        self._save_all_calibs()
        QMessageBox.information(self, "完成", f"已应用至 {len(self._calib_mice)} 只小鼠")

    def _load_calibs_from_disk(self):
        self._calibs = {}
        if "OF" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "of_calibrations")
        elif "NOR" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "calibrations")
        elif "EPM" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "epm_calibrations")
        elif "3CT" in self.behavior_type:
            calib_dir = os.path.join(self.out_dir, "3ct_calibrations")
        else:
            calib_dir = os.path.join(self.out_dir, "calibrations")
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(glob.glob(os.path.join(calib_dir, "*.json"))):
                try:
                    with open(f, 'r', encoding='utf-8') as fp:
                        self._calibs[os.path.basename(f).replace('.json', '')] = json.load(fp)
                except Exception:
                    pass

    # ---- 分析执行 ----
    def _run_analysis(self):
        if not self.csv_dir or not os.path.isdir(self.csv_dir):
            QMessageBox.warning(self, "错误", "无追踪数据，请先完成 Tab1-2")
            return
        self._auto_save_calib_current()
        try:
            total_min = int(self._t3_time.text().strip())
        except ValueError:
            total_min = 5

        bt = self.behavior_type
        if "OF" in bt:
            self._run_of_analysis(total_min)
        elif "NOR" in bt:
            self._run_nor_analysis(total_min)
        elif "EPM" in bt:
            self._run_epm_analysis(total_min)
        elif "3CT" in bt:
            self._run_3ct_analysis(total_min)

    def _run_of_analysis(self, total_min):
        from of_plugin import OFAnalysisWorker
        os.makedirs(self.analyzed_dir, exist_ok=True)
        try:
            arena_cm = float(self._t3_arena_cm.text().strip() or "40")
        except ValueError:
            arena_cm = 40.0

        self._btn_analyze.setEnabled(False)
        self._pbar3.setVisible(True)
        self._worker = OFAnalysisWorker(self.csv_dir, self.bg_dir, self.analyzed_dir,
                                         self._calibs, total_min, arena_cm)
        self._worker.progress.connect(lambda c, t, s: self._pb(self._pbar3, self._lbl3_result, c, t, s))
        self._worker.finished.connect(self._on_of_done)
        self._worker.start()

    def _on_of_done(self, results, combined):
        self._btn_analyze.setEnabled(True)
        errors = [r for r in results if 'error' in r]
        good = [r for r in results if 'error' not in r]
        if not good:
            QMessageBox.warning(self, "分析失败", f"旷场分析全部失败!\n{len(errors)} 只小鼠出错")
        else:
            QMessageBox.information(self, "完成", f"旷场分析完成! {len(good)} 只小鼠")

    def _run_nor_analysis(self, total_min):
        from nor_plugin import NORAnalysisWorker
        os.makedirs(self.analyzed_dir, exist_ok=True)
        self._btn_analyze.setEnabled(False)
        self._pbar3.setVisible(True)
        self._worker = NORAnalysisWorker(self.csv_dir, self.bg_dir, self.analyzed_dir,
                                          self._calibs, total_min)
        self._worker.progress.connect(lambda c, t, s: self._pb(self._pbar3, self._lbl3_result, c, t, s))
        self._worker.finished.connect(self._on_nor_done)
        self._worker.start()

    def _on_nor_done(self, results, di_df):
        self._btn_analyze.setEnabled(True)
        errors = [r for r in results if 'error' in r]
        good = [r for r in results if 'error' not in r]
        if not good:
            QMessageBox.warning(self, "分析失败", f"NOR分析全部失败!\n{len(errors)} 只小鼠出错")
            return
        msg = f"NOR分析完成! {len(good)} 只小鼠"
        if di_df is not None and not di_df.empty:
            mean_di = di_df['DI'].mean()
            msg += f"\n平均 DI: {mean_di:.3f}"
        QMessageBox.information(self, "完成", msg)

    def _run_epm_analysis(self, total_min):
        from epm_plugin import EPMAnalysisWorker
        os.makedirs(self.analyzed_dir, exist_ok=True)
        self._btn_analyze.setEnabled(False)
        self._pbar3.setVisible(True)
        self._worker = EPMAnalysisWorker(self.csv_dir, self.bg_dir, self.analyzed_dir,
                                          self._calibs, total_min)
        self._worker.progress.connect(lambda c, t, s: self._pb(self._pbar3, self._lbl3_result, c, t, s))
        self._worker.finished.connect(self._on_epm_done)
        self._worker.start()

    def _on_epm_done(self, results, combined):
        self._btn_analyze.setEnabled(True)
        errors = [r for r in results if 'error' in r]
        good = [r for r in results if 'error' not in r]
        if not good:
            QMessageBox.warning(self, "分析失败", f"EPM分析全部失败!\n{len(errors)} 只小鼠出错")
        else:
            QMessageBox.information(self, "完成", f"EPM分析完成! {len(good)} 只小鼠")

    def _run_3ct_analysis(self, phase_min):
        from three_chamber_plugin import ThreeChamberAnalysisWorker

        self._auto_save_calib_current()

        # 加载所有标定
        calib_map = {}
        calib_dir = os.path.join(self.out_dir, "3ct_calibrations")
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(glob.glob(os.path.join(calib_dir, "*.json"))):
                try:
                    with open(f, 'r', encoding='utf-8') as fp:
                        calib_map[os.path.basename(f).replace('.json', '')] = json.load(fp)
                except Exception:
                    pass

        if not calib_map:
            QMessageBox.warning(self, "错误", "无3CT标定数据，请先完成标定并保存")
            return

        # 根据复选框决定模式
        is_single = (hasattr(self, '_chk_single_dir') and self._chk_single_dir
                     and self._chk_single_dir.isChecked())

        if is_single:
            # 模式 B：单目录（兼容旧命名约定）
            csv_dir = self._t3_p1_csv.toPlainText().strip() if self._t3_p1_csv else ""
            if not csv_dir or not os.path.isdir(csv_dir):
                QMessageBox.warning(self, "错误", "请填写 Phase 1 CSV 目录")
                return
            bg_dir = (self._t3_3ct_bg.toPlainText().strip()
                      if self._t3_3ct_bg else self.bg_dir)
            worker = ThreeChamberAnalysisWorker(
                csv_dir_p1=csv_dir,
                csv_dir_p2=None, csv_dir_p3=None,
                bg_dir=bg_dir,
                output_dir=self.analyzed_dir,
                calib_map=calib_map,
                phase_min=phase_min,
            )
        else:
            # 模式 A：三目录（任意文件名）
            p1 = self._t3_p1_csv.toPlainText().strip() if self._t3_p1_csv else ""
            p2 = self._t3_p2_csv.toPlainText().strip() if self._t3_p2_csv else ""
            p3 = self._t3_p3_csv.toPlainText().strip() if self._t3_p3_csv else ""
            if not all([p1, p2, p3]):
                QMessageBox.warning(self, "错误", "请填写全部三个 Phase CSV 目录")
                return
            bg_dir = (self._t3_3ct_bg.toPlainText().strip()
                      if self._t3_3ct_bg else self.bg_dir)
            worker = ThreeChamberAnalysisWorker(
                csv_dir_p1=p1, csv_dir_p2=p2, csv_dir_p3=p3,
                bg_dir=bg_dir,
                output_dir=self.analyzed_dir,
                calib_map=calib_map,
                phase_min=phase_min,
            )

        self._btn_analyze.setEnabled(False)
        self._pbar3.setVisible(True)
        self._worker = worker
        self._worker.progress.connect(lambda c, t, s: self._pb(self._pbar3, self._lbl3_result, c, t, s))
        self._worker.finished.connect(self._on_3ct_done)
        self._worker.start()

    def _on_3ct_done(self, results, combined):
        self._btn_analyze.setEnabled(True)
        errors = [r for r in results if 'error' in r]
        good = [r for r in results if 'error' not in r]

        if not good:
            QMessageBox.warning(self, "分析失败", f"3CT分析全部失败!\n{len(errors)} 只小鼠出错")
            return

        # 计算摘要统计
        si_values = [r.get('P2_SI', 0) for r in good if 'P2_SI' in r]
        npi_values = [r.get('P3_NPI', 0) for r in good if 'P3_NPI' in r]
        n_normal_si = sum(1 for s in si_values if s > 0.2)
        n_normal_npi = sum(1 for s in npi_values if s > 0.2)

        msg = f"3CT分析完成! {len(good)} 只小鼠"
        if si_values:
            msg += f"\n平均 SI: {np.mean(si_values):.3f} (n={len(si_values)}, 社交正常: {n_normal_si}/{len(si_values)})"
        if npi_values:
            msg += f"\n平均 NPI: {np.mean(npi_values):.3f} (n={len(npi_values)}, 新奇偏好正常: {n_normal_npi}/{len(npi_values)})"

        if errors:
            msg += f"\n{len(errors)} 只失败"

        QMessageBox.information(self, "完成", msg)

    # ========================= Tab1 Metadata 方法 =========================

    def _init_t1_meta_table(self):
        """初始化 Tab1 metadata 表格（v0.3.2 改为可选工具，不再自动填充）"""
        cols = ["名称", "象限"] + ['Cage', 'Sex', 'Genotype', 'Treatment']
        self.t1_meta_table.setColumnCount(len(cols))
        self.t1_meta_table.setHorizontalHeaderLabels(cols)

    # ========================= Tab1 文件管理方法（v0.3.2 新增）=========================

    def _load_split_dir(self):
        """断点入口（v0.3.4）：加载已有分割目录，直接进入文件管理"""
        split_dir = self._t1_load_split.toPlainText().strip()
        if not split_dir:
            QMessageBox.warning(self, "错误", "请选择分割文件目录")
            return
        if not os.path.isdir(split_dir):
            QMessageBox.warning(self, "错误", f"目录不存在: {split_dir}")
            return

        out = self._t1_load_out.toPlainText().strip()
        if not out:
            out = os.path.dirname(split_dir)

        self.split_dir = split_dir
        self.out_dir = out
        self._derive_paths(out)
        self.split_done = True

        video_files = glob.glob(os.path.join(split_dir, "**", "*.mp4"), recursive=True) + \
                      glob.glob(os.path.join(split_dir, "**", "*.avi"), recursive=True)
        self.mouse_ids = sorted(set(os.path.basename(f).rsplit('.', 1)[0] for f in video_files))

        self._populate_file_table()
        self._grp_file_mgmt.setVisible(True)

        self.lbl1.setText(f"已加载: {len(self.mouse_ids)} 个视频文件")
        self._lbl2_split_status.setText(f"已加载分割视频: {len(self.mouse_ids)} 个 — 请点击开始追踪")
        self.btn_track.setEnabled(True)
        QMessageBox.information(self, "加载完成", f"已加载 {len(self.mouse_ids)} 个视频文件\n可进行重命名、归类操作")

    FILE_TABLE_COLS = ["源视频", "象限", "当前文件名", "新文件名", "目标子目录",
                       "Cage", "Sex", "Genotype", "Treatment"]

    def _populate_file_table(self):
        """扫描 split/ 目录，填充文件管理表格"""
        table = self.t1_file_table
        cols = self.FILE_TABLE_COLS
        table.setColumnCount(len(cols))
        table.setHorizontalHeaderLabels(cols)

        split_dir = self.split_dir
        videos = glob.glob(os.path.join(split_dir, "**", "*.mp4"), recursive=True) + \
                 glob.glob(os.path.join(split_dir, "**", "*.avi"), recursive=True)

        self._file_ops = []
        for v in sorted(videos):
            fn = os.path.basename(v)
            name_no_ext = fn.rsplit('.', 1)[0]

            quad = ""
            source = name_no_ext
            m = re.match(r'(.+)_([1-4])$', name_no_ext)
            if m:
                source = m.group(1)
                quad = m.group(2)

            self._file_ops.append({
                "src_path": v,
                "src_name": name_no_ext,
                "quadrant": quad,
                "source_video": source,
                "new_name": "",
                "target_subdir": "",
                "cage": "", "sex": "", "genotype": "", "treatment": "",
            })

        table.setRowCount(len(self._file_ops))
        for i, op in enumerate(self._file_ops):
            # 只读列（灰色背景）
            for j, key in enumerate(["source_video", "quadrant", "src_name"]):
                item = QTableWidgetItem(op[key])
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                item.setBackground(QColor("#f0f0f0"))
                table.setItem(i, j, item)
            # 可编辑列
            for j, key in enumerate(["new_name", "target_subdir", "cage", "sex", "genotype", "treatment"], start=3):
                table.setItem(i, j, QTableWidgetItem(op[key]))

        table.resizeColumnsToContents()

    def _read_file_table_edits(self):
        """将表格中的编辑同步回 self._file_ops"""
        table = self.t1_file_table
        edit_keys = ["new_name", "target_subdir", "cage", "sex", "genotype", "treatment"]
        for i, op in enumerate(self._file_ops):
            for j, key in enumerate(edit_keys, start=3):
                item = table.item(i, j)
                if item:
                    op[key] = item.text().strip()

    def _apply_file_operations(self):
        """执行文件重命名和归类操作"""
        self._read_file_table_edits()

        if not self._file_ops:
            return

        split_dir = self.split_dir
        renamed = 0
        moved = 0
        errors = []
        metadata_rows = []

        for op in self._file_ops:
            src = op["src_path"]
            if not os.path.exists(src):
                continue

            meta_row = {
                "mouse_id": op["new_name"] or op["src_name"],
                "Cage": op["cage"],
                "Sex": op["sex"],
                "Genotype": op["genotype"],
                "Treatment": op["treatment"],
            }
            metadata_rows.append(meta_row)

            current_path = src
            ext = os.path.splitext(src)[1]

            # Step 1: 重命名
            if op["new_name"]:
                new_path = os.path.join(os.path.dirname(src), op["new_name"] + ext)
                try:
                    os.rename(current_path, new_path)
                    current_path = new_path
                    renamed += 1
                except OSError as e:
                    errors.append(f"重命名失败: {os.path.basename(src)} → {op['new_name']}: {e}")
                    continue

            # Step 2: 移动到子目录
            if op["target_subdir"]:
                subdir = os.path.join(split_dir, op["target_subdir"])
                os.makedirs(subdir, exist_ok=True)
                dest = os.path.join(subdir, os.path.basename(current_path))
                try:
                    os.rename(current_path, dest)
                    op["src_path"] = dest
                    moved += 1
                except OSError as e:
                    errors.append(f"移动失败: {os.path.basename(current_path)} → {op['target_subdir']}: {e}")

        # 保存 metadata CSV
        if metadata_rows:
            df = pd.DataFrame(metadata_rows)
            meta_path = os.path.join(os.path.dirname(split_dir), "mice_metadata.csv")
            df.to_csv(meta_path, index=False)

        # 刷新表格显示
        self._populate_file_table()

        # v0.3.3: 去重聚合识别 → metadata 表 + 展开面板
        self._aggregate_meta_from_files()
        self._grp_meta.setVisible(True)

        msg = f"完成: {renamed} 个重命名, {moved} 个移动"
        if errors:
            msg += f"\n{len(errors)} 个错误:\n" + "\n".join(errors[:5])
        QMessageBox.information(self, "应用完成", msg)

    def _file_table_group_by_video(self):
        """自动按源视频填充目标子目录（源视频名作为子目录名）"""
        self._read_file_table_edits()

        for op in self._file_ops:
            if not op["target_subdir"]:
                op["target_subdir"] = op["source_video"]

        # 回写到表格
        table = self.t1_file_table
        for i, op in enumerate(self._file_ops):
            item = table.item(i, 4)  # 目标子目录列
            if item:
                item.setText(op["target_subdir"])

    def _file_table_auto_detect(self):
        """动态模式检测（v0.3.4）：分析文件名 → 弹出验证对话框 → 提取列"""
        from common_utils import detect_filename_pattern, extract_by_pattern

        table = self.t1_file_table
        base_cols = len(self.FILE_TABLE_COLS)

        # 1. 收集所有当前文件名
        filenames = []
        for i in range(table.rowCount()):
            item = table.item(i, 2)  # "当前文件名"列
            if item and item.text().strip():
                filenames.append(item.text().strip())

        if not filenames:
            QMessageBox.warning(self, "提示", "没有可分析的文件名")
            return

        # 2. 检测模式
        pattern_info = detect_filename_pattern(filenames)
        if not pattern_info or not pattern_info.get("segments"):
            QMessageBox.information(self, "提示", "无法检测到明显的命名模式\n请手动编辑文件管理表格")
            return

        # 3. 弹出验证对话框
        dlg = PatternVerifyDialog(pattern_info, self)
        if dlg.exec() != QDialog.Accepted:
            return

        # 4. 获取确认后的模式
        confirmed_segments = dlg.get_confirmed_segments()
        confirmed_delim = dlg.get_confirmed_delimiter()

        if not confirmed_segments:
            return

        # 5. 提取数据
        extracted = extract_by_pattern(filenames, confirmed_segments, confirmed_delim)
        if not extracted:
            return

        # 6. 列名 = 所有非"固定文本"的 label
        extract_labels = [seg["label"] for seg in confirmed_segments
                          if seg["label"] not in ("固定文本", "空")]

        # 7. 移除之前的识别列
        while table.columnCount() > base_cols:
            table.setColumnCount(table.columnCount() - 1)

        # 8. 追加新列
        new_count = base_cols + len(extract_labels)
        table.setColumnCount(new_count)
        headers = self.FILE_TABLE_COLS + extract_labels
        table.setHorizontalHeaderLabels(headers)

        for i in range(min(len(extracted), table.rowCount())):
            row_data = extracted[i]
            for j, label in enumerate(extract_labels):
                val = row_data.get(label, "")
                item = QTableWidgetItem(val)
                item.setBackground(QColor("#e3f2fd"))  # 淡蓝色 = 自动识别
                table.setItem(i, base_cols + j, item)

        table.resizeColumnsToContents()

        # 9. 更新分类下拉
        self._cmb_classify.clear()
        self._cmb_classify.addItem("— 选择列 —")
        self._cmb_classify.addItem("同小鼠（按当前文件名）")
        for col in extract_labels:
            self._cmb_classify.addItem(col)
        self._cmb_classify.addItem("源视频")
        self._cmb_classify.addItem("新文件名")
        self._cmb_classify.addItem("目标子目录")

    def _file_table_classify(self):
        """按选中列的值填充目标子目录"""
        choice = self._cmb_classify.currentText()
        if choice == "— 选择列 —":
            return

        table = self.t1_file_table
        headers = [table.horizontalHeaderItem(j).text() if table.horizontalHeaderItem(j) else ""
                   for j in range(table.columnCount())]

        if choice == "同小鼠（按当前文件名）":
            for i in range(table.rowCount()):
                item = table.item(i, 2)
                if item:
                    table.setItem(i, 4, QTableWidgetItem(item.text().strip()))
        else:
            try:
                col_idx = headers.index(choice)
            except ValueError:
                return
            for i in range(table.rowCount()):
                item = table.item(i, col_idx)
                if item and item.text().strip():
                    table.setItem(i, 4, QTableWidgetItem(item.text().strip()))

        table.resizeColumnsToContents()

    def _aggregate_meta_from_files(self):
        """扫描 split/ 去重 mouse_id，聚合自动识别结果，填充 metadata 表"""
        videos = glob.glob(os.path.join(self.split_dir, "**", "*.mp4"), recursive=True) + \
                 glob.glob(os.path.join(self.split_dir, "**", "*.avi"), recursive=True)

        unique_ids = sorted(set(os.path.basename(v).rsplit('.', 1)[0] for v in videos))

        from common_utils import auto_detect_meta
        meta_rows = []
        for mid in unique_ids:
            row = {"名称": mid, "Cage": "", "Sex": "", "Genotype": "", "Treatment": ""}
            for v in videos:
                if os.path.basename(v).rsplit('.', 1)[0] == mid:
                    detected = auto_detect_meta(os.path.basename(v))
                    if detected["性别"] and not row["Sex"]:
                        row["Sex"] = detected["性别"]
                    if detected["基因型"] and not row["Genotype"]:
                        row["Genotype"] = detected["基因型"]
                    if row["Sex"] and row["Genotype"]:
                        break
            meta_rows.append(row)

        table = self.t1_meta_table
        cols = ["名称", "Cage", "Sex", "Genotype", "Treatment"]
        table.setColumnCount(len(cols))
        table.setHorizontalHeaderLabels(cols)
        table.setRowCount(len(meta_rows))
        for i, row in enumerate(meta_rows):
            for j, key in enumerate(cols):
                table.setItem(i, j, QTableWidgetItem(row.get(key, "")))
        table.resizeColumnsToContents()

    def _sync_3ct_sources(self):
        """自动填充 3CT 数据源（Phase CSV 目录和背景图目录）"""
        if not self.csv_dir or not os.path.isdir(self.csv_dir):
            return
        # 分别在 csv_dir 下查找 _phase1/_phase2/_phase3 csv
        p1_csv = glob.glob(os.path.join(self.csv_dir, "**", "*_phase1.csv"), recursive=True)
        p2_csv = glob.glob(os.path.join(self.csv_dir, "**", "*_phase2.csv"), recursive=True)
        p3_csv = glob.glob(os.path.join(self.csv_dir, "**", "*_phase3.csv"), recursive=True)

        if p1_csv and hasattr(self, '_t3_p1_csv') and self._t3_p1_csv:
            self._t3_p1_csv.setText(os.path.dirname(p1_csv[0]) if p1_csv else "")
        if p2_csv and hasattr(self, '_t3_p2_csv') and self._t3_p2_csv:
            self._t3_p2_csv.setText(os.path.dirname(p2_csv[0]) if p2_csv else "")
        if p3_csv and hasattr(self, '_t3_p3_csv') and self._t3_p3_csv:
            self._t3_p3_csv.setText(os.path.dirname(p3_csv[0]) if p3_csv else "")

        if self.bg_dir and hasattr(self, '_t3_3ct_bg') and self._t3_3ct_bg:
            self._t3_3ct_bg.setText(self.bg_dir)

    def _t1_meta_add_row(self):
        self.t1_meta_table.setRowCount(self.t1_meta_table.rowCount() + 1)

    def _t1_meta_del_row(self):
        if self.t1_meta_table.rowCount() > 0:
            self.t1_meta_table.setRowCount(self.t1_meta_table.rowCount() - 1)

    def _t1_meta_add_col(self):
        name, ok = QInputDialog.getText(self, "添加列", "列名:")
        if ok and name:
            c = self.t1_meta_table.columnCount()
            self.t1_meta_table.setColumnCount(c + 1)
            self.t1_meta_table.setHorizontalHeaderItem(c, QTableWidgetItem(name))

    def _t1_meta_del_col(self):
        c = self.t1_meta_table.columnCount()
        if c > 1: self.t1_meta_table.setColumnCount(c - 1)

    def _t1_save_meta(self):
        r, c = self.t1_meta_table.rowCount(), self.t1_meta_table.columnCount()
        if r == 0: return
        hdrs = [self.t1_meta_table.horizontalHeaderItem(j).text()
                if self.t1_meta_table.horizontalHeaderItem(j) else f"Col{j}"
                for j in range(c)]
        data = [[(self.t1_meta_table.item(i, j).text() if self.t1_meta_table.item(i, j) else "")
                 for j in range(c)] for i in range(r)]
        df = pd.DataFrame(data, columns=hdrs)
        save_dir = self.out_dir or os.path.expanduser("~")
        os.makedirs(save_dir, exist_ok=True)
        p = os.path.join(save_dir, "mice_metadata.csv")
        df.to_csv(p, index=False)
        QMessageBox.information(self, "完成", f"已保存: {p}")

    def _t1_load_meta(self):
        """加载 metadata CSV，若旧格式无"视频序号"列则自动补齐为第一列"""
        d = self.out_dir or os.path.expanduser("~")
        p, _ = QFileDialog.getOpenFileName(self, "加载", d, "CSV (*.csv)")
        if not p: return
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        cols = list(df.columns)
        # 旧版 CSV 无"视频序号"列，自动补齐为第一列
        if "视频序号" not in cols:
            cols.insert(0, "视频序号")
        self.t1_meta_table.setColumnCount(len(cols))
        self.t1_meta_table.setHorizontalHeaderLabels(cols)
        self.t1_meta_table.setRowCount(len(df))
        for i, (_, row) in enumerate(df.iterrows()):
            for j, col in enumerate(cols):
                val = str(row[col]) if col in row and not isinstance(row[col], float) else ""
                self.t1_meta_table.setItem(i, j, QTableWidgetItem(val))
        self.t1_meta_table.resizeColumnsToContents()
        QMessageBox.information(self, "完成", "加载完成")

    # ========================= 公用工具 =========================
    def _pick_dir(self, edit):
        d = QFileDialog.getExistingDirectory(self, "选择")
        if d: edit.setText(d)

    def _pb(self, bar, lbl, c, t, s):
        bar.setMaximum(max(1, t))
        bar.setValue(c)
        lbl.setText(s)

    def _init_meta_table(self):
        DEFAULT_COLS = ['Cage', 'Number', 'Sex', 'Age', 'Genotype', 'Treatment']
        base_ids = []
        seen = set()
        for mid in self.mouse_ids:
            base = mid.replace('_old', '').replace('_new', '').replace('_OF', '').replace('_crop', '')
            if base not in seen:
                seen.add(base); base_ids.append(base)
        meta_csv = os.path.join(self.out_dir, "mice_metadata.csv")
        meta_dict = {}
        if os.path.exists(meta_csv):
            try:
                df = pd.read_csv(meta_csv, dtype=str, keep_default_na=False)
                id_col = None
                for c in ['file', 'Video', 'Mouse_ID']:
                    if c in df.columns: id_col = c; break
                if id_col:
                    cols = [c for c in df.columns if c != id_col]
                    for _, row in df.iterrows():
                        meta_dict[row[id_col]] = {c: row[c] for c in cols}
                    if cols: DEFAULT_COLS = cols
            except Exception: pass
        self.table.setRowCount(len(base_ids))
        self.table.setColumnCount(len(DEFAULT_COLS) + 1)
        self.table.setHorizontalHeaderLabels(['Video'] + DEFAULT_COLS)
        for i, mid in enumerate(base_ids):
            self.table.setItem(i, 0, QTableWidgetItem(mid))
            self.table.item(i, 0).setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            vals = dict(meta_dict.get(mid, {}))
            for j, col in enumerate(DEFAULT_COLS):
                self.table.setItem(i, j + 1, QTableWidgetItem(vals.get(col, '')))
        self.table.resizeColumnsToContents()

    def _save_meta(self):
        r, c = self.table.rowCount(), self.table.columnCount()
        if r == 0: return
        hdrs = [self.table.horizontalHeaderItem(j).text() for j in range(c)]
        data = [[(self.table.item(i, j).text() if self.table.item(i, j) else "") for j in range(c)] for i in range(r)]
        df = pd.DataFrame(data, columns=hdrs)
        save_dir = self.out_dir or os.path.expanduser("~")
        os.makedirs(save_dir, exist_ok=True)
        p = os.path.join(save_dir, "mice_metadata.csv")
        df.to_csv(p, index=False)
        QMessageBox.information(self, "完成", f"已保存: {p}")

    def _load_meta(self):
        d = self.out_dir or os.path.expanduser("~")
        p, _ = QFileDialog.getOpenFileName(self, "加载", d, "CSV (*.csv)")
        if not p: return
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        id_col = 'Video' if 'Video' in df.columns else ('file' if 'file' in df.columns else df.columns[0])
        cols = [c for c in df.columns if c != id_col]
        self.table.setColumnCount(len(cols) + 1)
        self.table.setHorizontalHeaderLabels(['Video'] + cols)
        rows_n = self.table.rowCount()
        for _, row in df.iterrows():
            fn = row[id_col]
            for i in range(rows_n):
                item = self.table.item(i, 0)
                if item and item.text() == fn:
                    for j, c2 in enumerate(cols):
                        self.table.setItem(i, j + 1, QTableWidgetItem(str(row[c2])))
                    break
        self.table.resizeColumnsToContents()
        QMessageBox.information(self, "完成", "加载完成")

    def _add_col(self):
        name, ok = QInputDialog.getText(self, "添加列", "列名:")
        if ok and name:
            c = self.table.columnCount()
            self.table.setColumnCount(c + 1)
            self.table.setHorizontalHeaderItem(c, QTableWidgetItem(name))

    def _del_col(self):
        c = self.table.columnCount()
        if c > 1: self.table.setColumnCount(c - 1)


if __name__ == '__main__':
    app = QApplication([])
    win = BehaviorApp()
    win.show()
    sys.exit(app.exec())
