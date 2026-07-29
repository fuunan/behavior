# -*- coding: utf-8 -*-
"""EPM 十字高架 原生 QGraphicsView 标定控件
用于替代 Web Canvas，提供更精准的 ROI 绘制体验
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QLabel, QGraphicsView, QGraphicsScene,
    QGraphicsRectItem, QDoubleSpinBox, QGridLayout,
)
from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QPen, QColor, QBrush, QPixmap, QPainter


class MovableRect(QGraphicsRectItem):
    """可拖拽矩形 — 支持四角缩放、方向键微移"""

    HANDLE_SIZE = 10

    def __init__(self, x1, y1, x2, y2, color=(255, 50, 50)):
        w, h = x2 - x1, y2 - y1
        super().__init__(QRectF(0, 0, w, h))
        self.setPos(x1, y1)
        self.x1, self.y1 = x1, y1
        self.x2, self.y2 = x2, y2
        self.setFlag(QGraphicsRectItem.ItemIsMovable, True)
        self.setFlag(QGraphicsRectItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsRectItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self._dragging_corner = -1
        self._color = color

        pen = QPen(QColor(*color))
        pen.setWidth(1)
        pen.setStyle(Qt.DashLine)
        self.setPen(pen)

    def paint(self, painter, option, widget):
        if self.isSelected():
            pen = QPen(QColor(255, 255, 0))
            pen.setWidth(2)
            self.setPen(pen)
            painter.setBrush(QBrush(QColor(255, 255, 0, 80)))
            painter.setPen(Qt.NoPen)
            for cx, cy in self._corners():
                painter.drawRect(QRectF(cx - self.HANDLE_SIZE/2, cy - self.HANDLE_SIZE/2,
                                        self.HANDLE_SIZE, self.HANDLE_SIZE))
        else:
            pen = QPen(QColor(*self._color))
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
            pos = event.scenePos()
            cx, cy = pos.x(), pos.y()
            if self._dragging_corner == 0:
                self.x1, self.y1 = cx, cy
            elif self._dragging_corner == 1:
                self.x2, self.y1 = cx, cy
            elif self._dragging_corner == 2:
                self.x2, self.y2 = cx, cy
            elif self._dragging_corner == 3:
                self.x1, self.y2 = cx, cy
            if self.x1 > self.x2:
                self.x1, self.x2 = self.x2, self.x1
            if self.y1 > self.y2:
                self.y1, self.y2 = self.y2, self.y1
            self.setRect(QRectF(0, 0, self.x2 - self.x1, self.y2 - self.y1))
            self.setPos(self.x1, self.y1)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging_corner >= 0:
            self._dragging_corner = -1
            self.setFlag(QGraphicsRectItem.ItemIsMovable, True)
            self.setSelected(True)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def hoverMoveEvent(self, event):
        pos = event.scenePos()
        if self._corner_hit(pos.x(), pos.y()) >= 0:
            self.setCursor(Qt.SizeFDiagCursor)
        else:
            self.setCursor(Qt.SizeAllCursor)
        super().hoverMoveEvent(event)

    def itemChange(self, change, value):
        if change == QGraphicsRectItem.ItemPositionHasChanged:
            w = self.rect().width()
            h = self.rect().height()
            self.x1 = value.x()
            self.y1 = value.y()
            self.x2 = self.x1 + w
            self.y2 = self.y1 + h
        return super().itemChange(change, value)

    def set_bounds(self, x1, y1, x2, y2):
        self.x1, self.y1 = x1, y1
        self.x2, self.y2 = x2, y2
        self.setRect(QRectF(0, 0, x2 - x1, y2 - y1))
        self.setPos(x1, y1)

    def keyPressEvent(self, event):
        step = 5 if event.modifiers() & Qt.ShiftModifier else 1
        if event.key() == Qt.Key_Left:
            self.moveBy(-step, 0)
        elif event.key() == Qt.Key_Right:
            self.moveBy(step, 0)
        elif event.key() == Qt.Key_Up:
            self.moveBy(0, -step)
        elif event.key() == Qt.Key_Down:
            self.moveBy(0, step)
        else:
            super().keyPressEvent(event)


class CalibrationWidget(QWidget):
    """EPM ROI 标定控件 — 绘制开臂/闭臂矩形 + 微调面板"""

    calibration_saved = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._open_rects = []
        self._close_rects = []
        self._drawing_mode = None
        self._click_points = []
        self._spin_updating = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 工具栏
        op_h = QHBoxLayout()
        btn_open = QPushButton("画开臂")
        btn_open.setStyleSheet("background:#E91E63;color:white;")
        btn_open.clicked.connect(self._start_draw_open)
        op_h.addWidget(btn_open)
        btn_close = QPushButton("画闭臂")
        btn_close.setStyleSheet("background:#2196F3;color:white;")
        btn_close.clicked.connect(self._start_draw_close)
        op_h.addWidget(btn_close)
        btn_del = QPushButton("删上一个")
        btn_del.clicked.connect(self._del_last)
        op_h.addWidget(btn_del)
        btn_finish = QPushButton("完成绘制")
        btn_finish.setStyleSheet("background:#4CAF50;color:white;")
        btn_finish.clicked.connect(self._finish_drawing)
        op_h.addWidget(btn_finish)
        op_h.addStretch()
        self._lbl_count = QLabel("开臂:0 闭臂:0")
        op_h.addWidget(self._lbl_count)
        layout.addLayout(op_h)

        # QGraphicsView
        self._scene = QGraphicsScene()
        self._view = QGraphicsView(self._scene)
        self._view.setMinimumSize(640, 400)
        self._view.setFocusPolicy(Qt.StrongFocus)
        self._view.mousePressEvent = self._view_mouse_press
        layout.addWidget(self._view, 1)

        # 微调面板
        fine_g = QGroupBox("微调（点击矩形选中后调节）")
        fine_l = QGridLayout(fine_g)
        fine_l.addWidget(QLabel("选中:"), 0, 0)
        self._lbl_selected = QLabel("无")
        fine_l.addWidget(self._lbl_selected, 0, 1, 1, 7)
        self._spin_x1 = QDoubleSpinBox(); self._spin_x1.setRange(0, 9999); self._spin_x1.setDecimals(1)
        self._spin_y1 = QDoubleSpinBox(); self._spin_y1.setRange(0, 9999); self._spin_y1.setDecimals(1)
        self._spin_x2 = QDoubleSpinBox(); self._spin_x2.setRange(0, 9999); self._spin_x2.setDecimals(1)
        self._spin_y2 = QDoubleSpinBox(); self._spin_y2.setRange(0, 9999); self._spin_y2.setDecimals(1)
        fine_l.addWidget(QLabel("X1:"), 1, 0); fine_l.addWidget(self._spin_x1, 1, 1)
        fine_l.addWidget(QLabel("Y1:"), 1, 2); fine_l.addWidget(self._spin_y1, 1, 3)
        fine_l.addWidget(QLabel("X2:"), 1, 4); fine_l.addWidget(self._spin_x2, 1, 5)
        fine_l.addWidget(QLabel("Y2:"), 1, 6); fine_l.addWidget(self._spin_y2, 1, 7)
        self._spin_x1.valueChanged.connect(self._on_spin)
        self._spin_y1.valueChanged.connect(self._on_spin)
        self._spin_x2.valueChanged.connect(self._on_spin)
        self._spin_y2.valueChanged.connect(self._on_spin)
        layout.addWidget(fine_g)

    def load_background(self, bg_path: str):
        """加载背景图"""
        pixmap = QPixmap(bg_path)
        if pixmap.isNull():
            return
        self._scene.clear()
        self._open_rects.clear()
        self._close_rects.clear()
        self._scene.addPixmap(pixmap)
        self._view.setSceneRect(pixmap.rect())
        self._update_count()

    def get_calibration(self) -> dict:
        """获取标定数据"""
        return {
            "open_arms": [{"x1": r.x1, "y1": r.y1, "x2": r.x2, "y2": r.y2} for r in self._open_rects],
            "close_arms": [{"x1": r.x1, "y1": r.y1, "x2": r.x2, "y2": r.y2} for r in self._close_rects],
        }

    def _start_draw_open(self):
        self._drawing_mode = 'open'; self._click_points = []

    def _start_draw_close(self):
        self._drawing_mode = 'close'; self._click_points = []

    def _del_last(self):
        if self._open_rects:
            r = self._open_rects.pop()
        elif self._close_rects:
            r = self._close_rects.pop()
        else:
            return
        self._scene.removeItem(r)
        self._update_count()

    def _finish_drawing(self):
        self._drawing_mode = None; self._click_points = []
        self._lbl_selected.setText("无")

    def _view_mouse_press(self, event):
        if event.button() != Qt.LeftButton or not self._drawing_mode:
            return QGraphicsView.mousePressEvent(self._view, event)
        pos = self._view.mapToScene(event.pos())
        self._click_points.append(pos)
        if len(self._click_points) == 2:
            p0, p1 = self._click_points[0], self._click_points[1]
            x1, x2 = sorted([p0.x(), p1.x()])
            y1, y2 = sorted([p0.y(), p1.y()])
            if self._drawing_mode == 'open':
                r = MovableRect(x1, y1, x2, y2, (255, 50, 50))
                self._open_rects.append(r)
            else:
                r = MovableRect(x1, y1, x2, y2, (50, 50, 255))
                self._close_rects.append(r)
            self._scene.addItem(r)
            self._click_points = []
            self._update_count()

    def _update_count(self):
        self._lbl_count.setText(f"开臂:{len(self._open_rects)} 闭臂:{len(self._close_rects)}")

    def _on_spin(self):
        if self._spin_updating:
            return
        sel = self._scene.selectedItems()
        if not sel or not isinstance(sel[0], MovableRect):
            return
        r = sel[0]
        r.set_bounds(self._spin_x1.value(), self._spin_y1.value(),
                     self._spin_x2.value(), self._spin_y2.value())

    def _on_selection_changed(self):
        sel = self._scene.selectedItems()
        if sel and isinstance(sel[0], MovableRect):
            r = sel[0]
            self._spin_updating = True
            self._spin_x1.setValue(r.x1); self._spin_y1.setValue(r.y1)
            self._spin_x2.setValue(r.x2); self._spin_y2.setValue(r.y2)
            self._spin_updating = False
