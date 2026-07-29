# -*- coding: utf-8 -*-
"""NOR (Novel Object Recognition) 新物体识别分析插件 — 逐只标定 + 分析 + 绘图"""

import os, json, glob
import cv2
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter
from scipy.cluster.hierarchy import fcluster, linkage

from PySide6.QtCore import Qt, QRectF, Signal, QThread
from PySide6.QtGui import QPen, QColor, QBrush, QPixmap, QImage, QFont, QPainter
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QPushButton, QLabel, QLineEdit, QProgressBar, QFileDialog, QMessageBox,
    QGraphicsView, QGraphicsScene, QGraphicsEllipseItem, QGraphicsRectItem,
    QGraphicsPixmapItem, QGraphicsTextItem, QDoubleSpinBox, QInputDialog,
)
from behavior_app.core.file_utils import imread_cn, imwrite_cn, find_file_recursive

NOR_INTERPRETATION = (
    "DI>0且p<0.05→新物体偏好，认知正常；DI≈0→无法区分，认知损伤；DI<0→恐惧/逃避\n"
    "PI>50%且p<0.05→偏好新物体；PI≈50%→随机选择\n"
    "质控：total_exploration_time<10s→无效数据"
)


# ==================== MovableCircle ====================

class MovableCircle(QGraphicsEllipseItem):
    """可拖拽+可选中+可滚轮缩放的 ROI 圆圈
    坐标系：rect=(-r,-r,2r,2r)，setPos(cx,cy) → pos()即圆心
    """
    def __init__(self, cx, cy, r, color, label, is_inner=False):
        rect = QRectF(-r, -r, 2 * r, 2 * r)
        super().__init__(rect)
        self.setPos(cx, cy)
        self.cx = cx
        self.cy = cy
        self.radius = r
        self.color_val = color
        self.label_text = label
        self.is_inner = is_inner
        pen = QPen(color)
        pen.setWidth(2)
        pen.setStyle(Qt.SolidLine if is_inner else Qt.DashLine)
        self.setPen(pen)
        self.setFlag(QGraphicsEllipseItem.ItemIsMovable, True)
        self.setFlag(QGraphicsEllipseItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsEllipseItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)

    def paint(self, painter, option, widget):
        if self.isSelected():
            pen = QPen(QColor(255, 255, 0))
            pen.setWidth(3)
            self.setPen(pen)
        else:
            pen = QPen(self.color_val)
            pen.setWidth(2)
            pen.setStyle(Qt.SolidLine if self.is_inner else Qt.DashLine)
            self.setPen(pen)
        super().paint(painter, option, widget)

    def itemChange(self, change, value):
        if change == QGraphicsEllipseItem.ItemPositionHasChanged:
            self.cx = value.x()
            self.cy = value.y()
        return super().itemChange(change, value)

    def set_radius(self, new_r):
        self.radius = new_r
        self.setRect(QRectF(-new_r, -new_r, 2 * new_r, 2 * new_r))

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            delta = 2 if event.angleDelta().y() > 0 else -2
            self.set_radius(max(5, self.radius + delta))
            event.accept()
        else:
            super().wheelEvent(event)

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
        elif event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
            self.set_radius(self.radius + step)
        elif event.key() == Qt.Key_Minus:
            self.set_radius(max(5, self.radius - step))
        else:
            super().keyPressEvent(event)


# ==================== MovableRect ====================

class MovableRect(QGraphicsRectItem):
    """可拖拽+可选中+四角拖拽缩放的矩形
    坐标系：rect=(0,0,w,h)，setPos(x1,y1) → pos()即左上角
    """
    HANDLE_SIZE = 10

    def __init__(self, x1, y1, x2, y2):
        w, h = x2 - x1, y2 - y1
        super().__init__(QRectF(0, 0, w, h))
        self.setPos(x1, y1)
        self.x1, self.y1 = x1, y1
        self.x2, self.y2 = x2, y2
        pen = QPen(QColor(255, 255, 0, 150))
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
            pen = QPen(QColor(255, 255, 0, 150))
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


# ==================== 核心分析函数 ====================

def point_in_circle(px, py, cx, cy, r):
    """判断点是否在圆内"""
    return (px - cx) ** 2 + (py - cy) ** 2 <= r ** 2


def _compute_arena_bounds(csv_dir, margin_pct=2.0):
    """从轨迹CSV计算arena边界（含外扩margin）"""
    csv_files = sorted(glob.glob(os.path.join(csv_dir, '**', '*.csv'), recursive=True))
    all_xs, all_ys = [], []
    for cf in csv_files:
        try:
            df = pd.read_csv(cf)
            xs, ys = df['X'].dropna().values, df['Y'].dropna().values
            if len(xs) >= 100:
                all_xs.append(xs)
                all_ys.append(ys)
        except Exception:
            continue
    if not all_xs:
        return None
    xs_all = np.concatenate(all_xs)
    ys_all = np.concatenate(all_ys)
    x1, x2 = np.percentile(xs_all, [1, 99])
    y1, y2 = np.percentile(ys_all, [1, 99])
    mx = (x2 - x1) * (margin_pct / 100)
    my = (y2 - y1) * (margin_pct / 100)
    x1 -= mx; x2 += mx
    y1 -= my; y2 += my
    aw, ah = x2 - x1, y2 - y1
    if aw <= 0 or ah <= 0:
        return None
    return x1, y1, x2, y2, aw, ah


def _build_roi_from_objects(objects_all, x1, y1, x2, y2, aw, ah, p2cm,
                             explore_ring_ratio, min_explore_r, method='unknown'):
    """从多张图的检测结果聚类 + 构建 ROI 配置"""
    centroids = []
    if len(objects_all) >= 3:
        points = np.array([(cx, cy) for cx, cy, _ in objects_all])
        Z = linkage(points, method='ward')
        labels = fcluster(Z, 2, criterion='maxclust')
        clusters = {}
        for (cx, cy, r), lb in zip(objects_all, labels):
            if lb not in clusters:
                clusters[lb] = {'xs': [], 'ys': [], 'radii': []}
            clusters[lb]['xs'].append(cx)
            clusters[lb]['ys'].append(cy)
            clusters[lb]['radii'].append(r)
        for cl in clusters.values():
            centroids.append((np.mean(cl['xs']), np.mean(cl['ys']),
                             np.median(cl['radii']), len(cl['xs'])))
    else:
        centroids = [(cx, cy, r, 1) for cx, cy, r in objects_all]

    if len(centroids) < 2:
        return None
    centroids.sort(key=lambda x: x[3], reverse=True)
    centroids = centroids[:2]
    arena_cx = (x1 + x2) / 2
    arena_cy = (y1 + y2) / 2
    centroids.sort(key=lambda p: (p[1] - arena_cy) * 1.5 + (p[0] - arena_cx))

    detected_r_old = max(centroids[0][2], aw * 0.06)
    detected_r_new = max(centroids[1][2], aw * 0.06)
    inner_r_old = detected_r_old * 1.3
    inner_r_new = detected_r_new * 1.3
    explore_r_old = max(inner_r_old * explore_ring_ratio, min_explore_r)
    explore_r_new = max(inner_r_new * explore_ring_ratio, min_explore_r)

    return {
        'old_object': {'cx': centroids[0][0], 'cy': centroids[0][1],
                       'r': explore_r_old, 'inner_r': inner_r_old},
        'new_object': {'cx': centroids[1][0], 'cy': centroids[1][1],
                       'r': explore_r_new, 'inner_r': inner_r_new},
        'pixel2cm': p2cm,
        'arena': {'x1': float(x1), 'y1': float(y1), 'x2': float(x2), 'y2': float(y2)},
        'auto_detected': True,
        'method': method
    }


def detect_roi_from_background(csv_dir, bg_dir, arena_width_cm=40.0,
                               object_radius_ratio=0.10, explore_ring_ratio=2.2):
    """从背景图像检测物体位置（HoughCircles优先，回退自适应阈值+轮廓）"""
    arena = _compute_arena_bounds(csv_dir)
    if arena is None:
        return None
    x1, y1, x2, y2, aw, ah = arena
    p2cm = arena_width_cm / aw if aw > 0 else 1.0

    bg_files = sorted(glob.glob(os.path.join(bg_dir, '*_new.png')))
    if not bg_files:
        bg_files = sorted(glob.glob(os.path.join(bg_dir, '*.png')))
    if not bg_files:
        return None

    min_explore_r = aw * object_radius_ratio * explore_ring_ratio

    # 方法 A: HoughCircles
    objects_all = []
    for bg_path in bg_files[:5]:
        img = imread_cn(bg_path)
        h_img, w_img = img.shape[:2]
        x1c, y1c = max(0, int(x1)), max(0, int(y1))
        x2c, y2c = min(w_img, int(x2)), min(h_img, int(y2))
        if x2c - x1c <= 10 or y2c - y1c <= 10:
            continue
        crop = img[y1c:y2c, x1c:x2c]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (9, 9), 2)
        circles = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT, dp=1.2, minDist=50,
                                    param1=50, param2=20, minRadius=8, maxRadius=80)
        if circles is not None:
            circles = np.uint16(np.around(circles))
            for cx, cy, r in circles[0]:
                objects_all.append((int(cx) + x1c, int(cy) + y1c, float(r)))
    if len(objects_all) >= 4:
        return _build_roi_from_objects(objects_all, x1, y1, x2, y2, aw, ah, p2cm,
                                        explore_ring_ratio, min_explore_r, method='hough')

    # 方法 B: 自适应阈值 + 轮廓直径
    objects_all = []
    for bg_path in bg_files[:3]:
        img = imread_cn(bg_path)
        h_img, w_img = img.shape[:2]
        x1c, y1c = max(0, int(x1)), max(0, int(y1))
        x2c, y2c = min(w_img, int(x2)), min(h_img, int(y2))
        if x2c - x1c <= 10 or y2c - y1c <= 10:
            continue
        crop = img[y1c:y2c, x1c:x2c]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        ath = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                     cv2.THRESH_BINARY_INV, 61, 8)
        k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        ath = cv2.morphologyEx(ath, cv2.MORPH_CLOSE, k_close)
        ath = cv2.morphologyEx(ath, cv2.MORPH_OPEN, k_open)
        contours, _ = cv2.findContours(ath, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)
        n_added = 0
        for cnt in contours[:5]:
            if n_added >= 2:
                break
            area = cv2.contourArea(cnt)
            crop_area = (x2c - x1c) * (y2c - y1c)
            if area < 30 or area > crop_area * 0.3:
                continue
            (cx_mec, cy_mec), r_mec = cv2.minEnclosingCircle(cnt)
            fill_ratio = area / (np.pi * r_mec ** 2) if r_mec > 0 else 0
            if fill_ratio < 0.2:
                continue
            hull = cv2.convexHull(cnt)
            pts = hull.reshape(-1, 2)
            max_d2 = 0
            for j in range(len(pts)):
                for k in range(j + 1, len(pts)):
                    d2 = (pts[j][0] - pts[k][0]) ** 2 + (pts[j][1] - pts[k][1]) ** 2
                    if d2 > max_d2:
                        max_d2 = d2
            cx = int(np.mean(hull[:, 0, 0])) + x1c
            cy = int(np.mean(hull[:, 0, 1])) + y1c
            r_detected = max_d2 ** 0.5 / 2
            objects_all.append((cx, cy, r_detected))
            n_added += 1
    if len(objects_all) >= 4:
        return _build_roi_from_objects(objects_all, x1, y1, x2, y2, aw, ah, p2cm,
                                        explore_ring_ratio, min_explore_r, method='contour')
    return None


def analyze_one_mouse_nor(csv_path, bg_path, roi_config, save_dir, total_min=5):
    """分析一只小鼠的NOR数据，返回规范化指标dict"""
    name = os.path.basename(csv_path).replace('.csv', '')
    df = pd.read_csv(csv_path, index_col=0)

    roi_old = roi_config['old_object']
    roi_new = roi_config['new_object']
    p2cm = roi_config.get('pixel2cm', 1.0)

    # Arena 范围
    arena = roi_config.get('arena', {})
    if arena:
        ax1, ay1 = arena['x1'], arena['y1']
        ax2, ay2 = arena['x2'], arena['y2']
    else:
        ax1, ax2 = np.percentile(df['X'], [1, 99])
        ay1, ay2 = np.percentile(df['Y'], [1, 99])
    aw, ah = ax2 - ax1, ay2 - ay1
    margin_x = aw * 0.25
    margin_y = ah * 0.25
    cx1, cx2 = ax1 + margin_x, ax2 - margin_x
    cy1, cy2 = ay1 + margin_y, ay2 - margin_y

    # 标记物体区域
    labels = []
    for _, row in df.iterrows():
        px, py = row['X'], row['Y']
        in_old = point_in_circle(px, py, roi_old['cx'], roi_old['cy'], roi_old['r'])
        in_new = point_in_circle(px, py, roi_new['cx'], roi_new['cy'], roi_new['r'])
        if in_old and not in_new:
            labels.append('familiar')
        elif in_new and not in_old:
            labels.append('novel')
        elif in_old and in_new:
            d_old = (px - roi_old['cx'])**2 + (py - roi_old['cy'])**2
            d_new = (px - roi_new['cx'])**2 + (py - roi_new['cy'])**2
            labels.append('familiar' if d_old < d_new else 'novel')
        else:
            labels.append('periphery')
    df['location'] = labels

    # 标记中心/外周
    zone_labels = []
    for _, row in df.iterrows():
        px, py = row['X'], row['Y']
        if cx1 <= px <= cx2 and cy1 <= py <= cy2:
            zone_labels.append('center')
        else:
            zone_labels.append('periphery')
    df['zone'] = zone_labels

    # 距离和速度
    xs, ys = df['X'].values, df['Y'].values
    pdist = np.sqrt(np.diff(xs, prepend=xs[0])**2 + np.diff(ys, prepend=ys[0])**2)
    freq = len(df) / (total_min * 60)
    adist = pdist * p2cm
    vel = adist * freq
    df['actual_dist'] = adist
    df['velocity'] = vel

    dv = df.iloc[1:]

    # 按物体区域统计
    s1 = dv.groupby('location')['velocity'].mean()
    s2 = dv.groupby('location')['actual_dist'].sum()
    s3 = dv.groupby('location').size() / freq
    s3.name = 'time'
    s4 = dv[dv['velocity'] == 0].groupby('location').size() / freq
    s4.name = 'immobility_time'
    df_sep = pd.concat([s1, s2, s3, s4], axis=1)
    df_sep['file'] = name
    df_sep.to_csv(os.path.join(save_dir, f'{name}_sep.csv'))

    # 按中心/外周统计
    z_s3 = dv.groupby('zone').size() / freq
    z_s3.name = 'time'
    z_s2 = dv.groupby('zone')['actual_dist'].sum()
    z_s2.name = 'dist'
    df_zone = pd.concat([z_s3, z_s2], axis=1)

    # 核心指标
    T_familiar = df_sep.loc['familiar', 'time'] if 'familiar' in df_sep.index else 0
    T_novel = df_sep.loc['novel', 'time'] if 'novel' in df_sep.index else 0
    T_total_explore = T_novel + T_familiar
    DI = (T_novel - T_familiar) / T_total_explore if T_total_explore > 0 else 0
    PI = (T_novel / T_total_explore * 100) if T_total_explore > 0 else 50.0

    old_dist = df_sep.loc['familiar', 'actual_dist'] if 'familiar' in df_sep.index else 0
    new_dist = df_sep.loc['novel', 'actual_dist'] if 'novel' in df_sep.index else 0

    center_time = df_zone.loc['center', 'time'] if 'center' in df_zone.index else 0
    periphery_time = df_zone.loc['periphery', 'time'] if 'periphery' in df_zone.index else 0
    center_dist = df_zone.loc['center', 'dist'] if 'center' in df_zone.index else 0
    center_entries = int(np.sum((dv['zone'].values[:-1] == 'periphery') &
                                 (dv['zone'].values[1:] == 'center')))

    result = {
        'file': name,
        'T_familiar': T_familiar,
        'T_novel': T_novel,
        'DI': DI,
        'PI': PI,
        'total_exploration_time': T_total_explore,
        'old_time': T_familiar,
        'new_time': T_novel,
        'discrimination_index': DI,
        'total_dist': dv['actual_dist'].sum(),
        'velocity': dv['velocity'].mean(),
        'velocity_mov': dv.loc[dv.velocity != 0, 'velocity'].mean(),
        'immobility_time': (dv['velocity'] == 0).sum() / freq,
        'old_dist': old_dist,
        'new_dist': new_dist,
        'center_time': center_time,
        'periphery_time': periphery_time,
        'center_dist': center_dist,
        'center_entries': center_entries,
        'valid': T_total_explore >= 10,
    }
    pd.DataFrame([result]).to_csv(os.path.join(save_dir, f'{name}_all.csv'), index=False)

    # 绘图
    if bg_path and os.path.exists(bg_path):
        try:
            _draw_nor_route(df, xs, ys, name, bg_path, save_dir, roi_old, roi_new)
            _draw_nor_heatmap(df, name, bg_path, save_dir, roi_old, roi_new)
        except Exception as e:
            print(f"  [!] 绘图失败 {name}: {e}")

    return result


def _draw_nor_route(df, xs, ys, name, bg_path, save_dir, roi_old, roi_new):
    """绘制 NOR 轨迹图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]
    overlay = bg_img.copy()
    for roi, color, label in [
        (roi_old, (200, 0, 200), 'Familiar'),
        (roi_new, (0, 200, 200), 'Novel')
    ]:
        cx, cy, r = int(roi['cx']), int(roi['cy']), int(roi['r'])
        cv2.circle(overlay, (cx, cy), r, color, 1, cv2.LINE_AA)
        inner_r = int(roi.get('inner_r', r * 0.55))
        cv2.circle(overlay, (cx, cy), inner_r, color, 2, cv2.LINE_AA)
        cv2.putText(overlay, label, (cx + r + 5, cy + 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    step = max(1, len(df) // 8000)
    ld = df['location'].values[::step]
    xs_s = xs[::step].astype(np.int32)
    ys_s = ys[::step].astype(np.int32)
    for i in range(1, len(xs_s)):
        if ld[i] == 'familiar':
            color = (200, 0, 200)
        elif ld[i] == 'novel':
            color = (0, 200, 200)
        else:
            color = (128, 128, 128)
        cv2.line(overlay, (xs_s[i-1], ys_s[i-1]), (xs_s[i], ys_s[i]), color, 1)
    cv2.putText(overlay, name, (20, 50), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)
    overlay_2x = cv2.resize(overlay, (w*2, h*2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(save_dir, f'{name}_route.png'), overlay_2x)


def _draw_nor_heatmap(df, name, bg_path, save_dir, roi_old, roi_new):
    """绘制 NOR 热力图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]
    heat, _, _ = np.histogram2d(df['X'].values, df['Y'].values, bins=200,
                                 range=[[0, w], [0, h]])
    heat = gaussian_filter(heat, sigma=5)
    heat_norm = (heat / (heat.max() + 1e-8) * 255).astype(np.uint8)
    heat_color = cv2.applyColorMap(heat_norm, cv2.COLORMAP_JET)
    heat_color = cv2.resize(heat_color, (w, h))
    heat_blend = cv2.addWeighted(bg_img, 0.5, heat_color, 0.5, 0)
    for roi, color in [(roi_old, (200, 0, 200)), (roi_new, (0, 200, 200))]:
        cx, cy, r = int(roi['cx']), int(roi['cy']), int(roi['r'])
        cv2.circle(heat_blend, (cx, cy), r, color, 2, cv2.LINE_AA)
        inner_r = int(roi.get('inner_r', r * 0.55))
        cv2.circle(heat_blend, (cx, cy), inner_r, color, 2, cv2.LINE_AA)
    cv2.putText(heat_blend, name, (20, 50), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)
    heat_2x = cv2.resize(heat_blend, (w*2, h*2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(save_dir, f'{name}_heatmap.png'), heat_2x)


def combine_nor_results(analyzed_dir, meta_csv=None):
    """合并所有 _all.csv 为 indicator.csv（第一列 mouse_id），可选合并元数据"""
    all_files = sorted(glob.glob(os.path.join(analyzed_dir, '*_all.csv')))
    rows = []
    for f in all_files:
        df = pd.read_csv(f)
        if len(df) > 0:
            rows.append(df.iloc[0].to_dict())
    if not rows:
        return None
    combined = pd.DataFrame(rows)
    if 'file' in combined.columns:
        combined['mouse_id'] = combined['file'].str.replace('_old', '').str.replace('_new', '')
        combined = combined.drop(columns=['file'])
    if 'mouse_id' in combined.columns:
        cols = ['mouse_id'] + [c for c in combined.columns if c != 'mouse_id']
        combined = combined[cols]
    # 元数据合并
    from behavior_app.core.file_utils import merge_metadata
    combined = merge_metadata(combined, meta_csv)
    combined.to_csv(os.path.join(analyzed_dir, 'indicator.csv'), index=False)
    return combined


def compute_discrimination_index(combined_df):
    """从 combined DataFrame 计算辨别指数（仅 _new 文件）"""
    results = []
    for _, row in combined_df.iterrows():
        fname = row['file']
        if not str(fname).endswith('_new'):
            continue
        mouse_id = str(fname)[:-4]
        T_familiar = row.get('T_familiar', row.get('old_time', 0))
        T_novel = row.get('T_novel', row.get('new_time', 0))
        DI = row.get('DI', 0)
        PI = row.get('PI', 50.0)
        total_explore = row.get('total_exploration_time', T_novel + T_familiar)
        valid = row.get('valid', total_explore >= 10)
        results.append({
            'mouse_id': mouse_id,
            'T_familiar': T_familiar, 'T_novel': T_novel,
            'DI': DI, 'PI': PI,
            'total_exploration_time': total_explore, 'valid': valid,
            'total_dist': row.get('total_dist', 0),
            'velocity': row.get('velocity', 0),
            'velocity_mov': row.get('velocity_mov', 0),
            'immobility_time': row.get('immobility_time', 0),
            'center_time': row.get('center_time', 0),
            'periphery_time': row.get('periphery_time', 0),
            'center_dist': row.get('center_dist', 0),
            'center_entries': row.get('center_entries', 0),
        })
    return pd.DataFrame(results)


# ==================== 分析工作线程 ====================

class NORAnalysisWorker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(list, object)  # results_list, di_df

    def __init__(self, csv_dir, bg_dir, save_dir, calib_map, total_min=5):
        super().__init__()
        self.csv_dir = csv_dir
        self.bg_dir = bg_dir
        self.save_dir = save_dir
        self.calib_map = calib_map or {}  # {mouse_id: roi_config}
        self.total_min = total_min

    def run(self):
        os.makedirs(self.save_dir, exist_ok=True)
        csv_files = sorted(glob.glob(os.path.join(self.csv_dir, "**", "*.csv"), recursive=True))
        total = len(csv_files)
        results = []

        for i, csv_path in enumerate(csv_files):
            name = os.path.basename(csv_path).replace('.csv', '')
            bg_path = find_file_recursive(self.bg_dir, name + '.png')
            if not os.path.exists(bg_path):
                bg_path = os.path.join(self.bg_dir,
                    name.replace('_old', '').replace('_new', '') + '.png')

            # 查找该小鼠的标定
            base_id = name.replace('_old', '').replace('_new', '')
            roi_config = self.calib_map.get(name, self.calib_map.get(base_id))
            if not roi_config:
                self.progress.emit(i + 1, total, f"跳过(无标定): {name}")
                continue

            try:
                r = analyze_one_mouse_nor(csv_path, bg_path, roi_config,
                                          self.save_dir, self.total_min)
                results.append(r)
            except Exception as e:
                results.append({'file': name, 'error': str(e)})

            self.progress.emit(i + 1, total, f"分析: {name}")

        # 合并结果
        combined = combine_nor_results(self.save_dir, meta_csv=os.path.join(os.path.dirname(self.save_dir), "mice_metadata.csv"))
        di_df = None
        if combined is not None:
            di_df = compute_discrimination_index(combined)
            if di_df is not None and not di_df.empty:
                di_df.to_csv(os.path.join(self.save_dir, 'NOR_discrimination_index.csv'), index=False)

        self.progress.emit(total, total, f"分析完成! {len(results)} 个视频")
        self.finished.emit(results, di_df)


# ==================== 插件类 ====================

class NORPlugin:
    name = "新物体识别 (NOR)"

    def __init__(self, main_window):
        self._main = main_window
        self._bg_pixmap = None
        self._scene = None
        self._view = None
        self._drawing_mode = None
        self._click_points = []
        self._roi_old = None
        self._roi_new = None
        self._scale_start = None
        self._scale_end = None
        self._pixel2cm = None
        self._roi_items = []
        self._selected_circle = None
        self._spin_updating = False
        self._new_mice = []
        self._cur_idx = -1
        self._all_calibs = {}
        self._arena_rect = None
        self._arena_x1 = self._arena_y1 = self._arena_x2 = self._arena_y2 = 0

    def is_ready(self):
        """检查是否有标定数据可用"""
        return bool(self._all_calibs)

    # ==================== Tab 2: 逐只标定 ====================

    def build_calibration_tab(self, parent):
        w = QWidget(parent)
        l = QVBoxLayout(w)

        # 导航栏
        nav_h = QHBoxLayout()
        self._btn_prev = QPushButton("◀ 上一只")
        self._btn_prev.clicked.connect(self._nav_prev)
        nav_h.addWidget(self._btn_prev)
        self._lbl_mouse = QLabel("请先在Tab1完成处理")
        self._lbl_mouse.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        nav_h.addWidget(self._lbl_mouse, 1)
        self._btn_next = QPushButton("下一只 ▶")
        self._btn_next.clicked.connect(self._nav_next)
        nav_h.addWidget(self._btn_next)
        l.addLayout(nav_h)

        # 操作按钮
        op_h = QHBoxLayout()
        self._btn_auto_cur = QPushButton("自动检测当前")
        self._btn_auto_cur.setStyleSheet("background:#FF9800;color:white;")
        self._btn_auto_cur.clicked.connect(self._auto_detect_current)
        op_h.addWidget(self._btn_auto_cur)
        self._btn_auto_all = QPushButton("全部自动检测")
        self._btn_auto_all.clicked.connect(self._auto_detect_all_mice)
        op_h.addWidget(self._btn_auto_all)
        self._btn_draw_old = QPushButton("绘制旧物体")
        self._btn_draw_old.setStyleSheet("color: magenta; font-weight: bold;")
        self._btn_draw_old.clicked.connect(self._start_draw_old)
        op_h.addWidget(self._btn_draw_old)
        self._btn_draw_new = QPushButton("绘制新物体")
        self._btn_draw_new.setStyleSheet("color: #00CCCC; font-weight: bold;")
        self._btn_draw_new.clicked.connect(self._start_draw_new)
        op_h.addWidget(self._btn_draw_new)
        l.addLayout(op_h)

        # Arena比例尺
        scale_h = QHBoxLayout()
        scale_h.addWidget(QLabel("Arena宽度(cm):"))
        self._t2_arena_cm = QLineEdit("40")
        self._t2_arena_cm.setMaximumWidth(50)
        scale_h.addWidget(self._t2_arena_cm)
        self._btn_draw_scale = QPushButton("画比例尺线")
        self._btn_draw_scale.clicked.connect(self._start_draw_scale)
        scale_h.addWidget(self._btn_draw_scale)
        self._btn_confirm_scale = QPushButton("确认比例尺")
        self._btn_confirm_scale.clicked.connect(self._confirm_scale)
        scale_h.addWidget(self._btn_confirm_scale)
        scale_h.addWidget(QLabel("pixel/cm:"))
        self._lbl_pixel2cm = QLabel("未设置")
        scale_h.addWidget(self._lbl_pixel2cm)
        scale_h.addStretch()
        l.addLayout(scale_h)

        # 图形视图
        self._scene = QGraphicsScene()
        self._view = QGraphicsView(self._scene)
        self._view.setMinimumSize(640, 400)
        self._view.setFocusPolicy(Qt.StrongFocus)
        l.addWidget(self._view, 1)

        # 微调面板
        fine_g = QGroupBox("微调（单击项目选中后操作）")
        fine_l = QGridLayout(fine_g)
        fine_l.addWidget(QLabel("选中:"), 0, 0)
        self._lbl_selected = QLabel("无")
        fine_l.addWidget(self._lbl_selected, 0, 1, 1, 7)

        def _add_spin(grid, row, col, label, attr, rng):
            grid.addWidget(QLabel(label + ":"), row, col * 2)
            spin = QDoubleSpinBox()
            spin.setRange(*rng)
            spin.setDecimals(1)
            setattr(self, attr, spin)
            grid.addWidget(spin, row, col * 2 + 1)
            return spin

        _add_spin(fine_l, 1, 0, "CX", "_spin_cx", (0, 9999))
        _add_spin(fine_l, 1, 1, "CY", "_spin_cy", (0, 9999))
        _add_spin(fine_l, 2, 0, "外圈R", "_spin_r", (5, 500))
        _add_spin(fine_l, 2, 1, "内圈R", "_spin_inner", (3, 300))
        _add_spin(fine_l, 3, 0, "X1", "_spin_ax1", (0, 9999))
        _add_spin(fine_l, 3, 1, "Y1", "_spin_ay1", (0, 9999))
        _add_spin(fine_l, 3, 2, "X2", "_spin_ax2", (0, 9999))
        _add_spin(fine_l, 3, 3, "Y2", "_spin_ay2", (0, 9999))

        self._spin_cx.valueChanged.connect(self._on_spin_cx)
        self._spin_cy.valueChanged.connect(self._on_spin_cy)
        self._spin_r.valueChanged.connect(self._on_spin_r)
        self._spin_inner.valueChanged.connect(self._on_spin_inner)
        self._spin_ax1.valueChanged.connect(self._on_spin_arena)
        self._spin_ay1.valueChanged.connect(self._on_spin_arena)
        self._spin_ax2.valueChanged.connect(self._on_spin_arena)
        self._spin_ay2.valueChanged.connect(self._on_spin_arena)
        fine_l.addWidget(QLabel("拖拽=移动 | Ctrl+滚轮=缩放 | 方向键=微移 | 拖四角=缩放矩形"), 4, 0, 1, 8)
        l.addWidget(fine_g)

        # 底部按钮
        bot_h = QHBoxLayout()
        self._btn_save_cur = QPushButton("保存全部到磁盘")
        self._btn_save_cur.setStyleSheet("background:#4CAF50;color:white;")
        self._btn_save_cur.clicked.connect(self._save_current_calib)
        bot_h.addWidget(self._btn_save_cur)
        self._btn_apply_all = QPushButton("应用当前圈到全部")
        self._btn_apply_all.setStyleSheet("background:#E91E63;color:white;")
        self._btn_apply_all.clicked.connect(self._apply_to_all)
        bot_h.addWidget(self._btn_apply_all)
        self._btn_train = QPushButton("训练模型（聚合全部标定）")
        self._btn_train.setStyleSheet("background:#2196F3;color:white;font-weight:bold;")
        self._btn_train.clicked.connect(self._train_model)
        bot_h.addWidget(self._btn_train)
        self._lbl_roi_status = QLabel("ROI 未配置")
        bot_h.addWidget(self._lbl_roi_status)
        bot_h.addStretch()
        l.addLayout(bot_h)

        self._scene.selectionChanged.connect(self._on_scene_selection_changed)
        return w

    # ---- 导航 ----
    def _init_new_mice_list(self):
        """从 bg_dir 收集所有 _new 背景图"""
        bg_dir = self._get_bg_dir()
        self._new_mice = []
        if bg_dir and os.path.isdir(bg_dir):
            for f in sorted(glob.glob(os.path.join(bg_dir, "*_new.png"))):
                name = os.path.basename(f).replace('.png', '')
                self._new_mice.append(name)
        if not self._new_mice:
            QMessageBox.warning(None, "错误", "背景图目录下找不到 *_new.png 文件")
            return
        self._cur_idx = 0
        self._load_all_calibs()
        self._nav_to(0)

    def _get_bg_dir(self):
        if hasattr(self._main, 'bg_dir'):
            return self._main.bg_dir
        return ""

    def _get_out_dir(self):
        if hasattr(self._main, 'out_dir'):
            return self._main.out_dir
        return ""

    def _get_csv_dir(self):
        if hasattr(self._main, 'csv_dir'):
            return self._main.csv_dir
        return ""

    def _nav_to(self, idx):
        if idx < 0 or idx >= len(self._new_mice):
            return
        self._auto_save_current()
        self._cur_idx = idx
        mouse = self._new_mice[idx]
        self._lbl_mouse.setText(f"{mouse}  ({idx+1}/{len(self._new_mice)})")

        bg_dir = self._get_bg_dir()
        bg_path = find_file_recursive(bg_dir, mouse + '.png')
        if os.path.exists(bg_path):
            img = QImage(bg_path)
            if not img.isNull():
                self._scene.clear()
                for it in list(self._roi_items):
                    self._scene.removeItem(it)
                self._roi_items.clear()
                self._bg_pixmap = QPixmap.fromImage(img)
                self._scene.addPixmap(self._bg_pixmap)
                self._view.setSceneRect(self._bg_pixmap.rect())
        else:
            return

        calib = self._all_calibs.get(mouse)
        if calib:
            self._roi_old = calib.get('old_object')
            self._roi_new = calib.get('new_object')
            self._pixel2cm = calib.get('pixel2cm')
            if self._pixel2cm:
                self._lbl_pixel2cm.setText(f"{self._pixel2cm:.4f}")
        else:
            self._roi_old = None
            self._roi_new = None

        self._arena_rect = None
        if calib and calib.get('arena'):
            a = calib['arena']
            self._arena_x1, self._arena_y1 = a['x1'], a['y1']
            self._arena_x2, self._arena_y2 = a['x2'], a['y2']
            self._draw_arena(a['x1'], a['y1'], a['x2'], a['y2'])
        elif self._arena_x1 != self._arena_x2:
            self._draw_arena(self._arena_x1, self._arena_y1, self._arena_x2, self._arena_y2)

        if self._roi_old:
            self._draw_roi_double(self._roi_old, QColor(200, 0, 200))
        if self._roi_new:
            self._draw_roi_double(self._roi_new, QColor(0, 180, 180))
        self._update_roi_status()

    def _nav_prev(self):
        if self._new_mice:
            self._nav_to(max(0, self._cur_idx - 1))

    def _nav_next(self):
        if self._new_mice:
            self._nav_to(min(len(self._new_mice) - 1, self._cur_idx + 1))

    def _load_all_calibs(self):
        self._all_calibs = {}
        out_dir = self._get_out_dir()
        calib_dir = os.path.join(out_dir, "calibrations") if out_dir else None
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(glob.glob(os.path.join(calib_dir, "*.json"))):
                try:
                    with open(f, 'r') as fp:
                        cfg = json.load(fp)
                    mid = os.path.basename(f).replace('.json', '')
                    self._all_calibs[mid] = cfg
                except Exception:
                    pass

    # ---- 自动检测 ----
    def _auto_detect_current(self):
        if self._cur_idx < 0:
            self._init_new_mice_list()
        if self._cur_idx < 0:
            return
        bg_dir = self._get_bg_dir()
        csv_dir = self._get_csv_dir()
        mouse = self._new_mice[self._cur_idx]
        bg_path = find_file_recursive(bg_dir, mouse + '.png')
        if not os.path.exists(bg_path):
            QMessageBox.warning(None, "错误", f"背景图不存在: {bg_path}")
            return
        try:
            arena_cm = float(self._t2_arena_cm.text().strip() or "40")
        except ValueError:
            arena_cm = 40

        # 尝试训练模型优先
        model = self._load_trained_model()
        cfg = None
        if model:
            cfg = self._predict_with_model(bg_path, model)
        if cfg is None:
            cfg = detect_roi_from_background(csv_dir, bg_dir, arena_cm)

        if cfg is None:
            QMessageBox.warning(None, "错误", "自动检测失败")
            return
        self._roi_old = cfg['old_object']
        self._roi_new = cfg['new_object']
        if cfg.get('pixel2cm'):
            self._pixel2cm = cfg['pixel2cm']
            self._lbl_pixel2cm.setText(f"{self._pixel2cm:.4f}")

        for it in list(self._roi_items):
            self._scene.removeItem(it)
        self._roi_items.clear()
        self._arena_rect = None
        if cfg.get('arena'):
            a = cfg['arena']
            self._arena_x1, self._arena_y1 = a['x1'], a['y1']
            self._arena_x2, self._arena_y2 = a['x2'], a['y2']
            self._draw_arena(a['x1'], a['y1'], a['x2'], a['y2'])
        if self._roi_old:
            self._draw_roi_double(self._roi_old, QColor(200, 0, 200))
        if self._roi_new:
            self._draw_roi_double(self._roi_new, QColor(0, 180, 180))
        self._update_roi_status()

    def _auto_detect_all_mice(self):
        if not self._new_mice:
            self._init_new_mice_list()
        if not self._new_mice:
            return
        bg_dir = self._get_bg_dir()
        csv_dir = self._get_csv_dir()
        count = 0
        model = self._load_trained_model()
        try:
            arena_cm = float(self._t2_arena_cm.text().strip() or "40")
        except ValueError:
            arena_cm = 40

        for mouse in self._new_mice:
            bg_path = find_file_recursive(bg_dir, mouse + '.png')
            if not os.path.exists(bg_path):
                continue
            cfg = None
            if model:
                cfg = self._predict_with_model(bg_path, model)
            if cfg is None:
                cfg = detect_roi_from_background(csv_dir, bg_dir, arena_cm)
            if cfg:
                self._all_calibs[mouse] = cfg
                count += 1

        self._save_all_calibs()
        self._nav_to(self._cur_idx)
        QMessageBox.information(None, "完成", f"全部自动检测完成: {count}/{len(self._new_mice)} 只")

    def _apply_to_all(self):
        self._auto_save_current()
        if self._cur_idx < 0:
            return
        mouse = self._new_mice[self._cur_idx]
        cfg = self._all_calibs.get(mouse)
        if not cfg or not cfg.get('old_object') or not cfg.get('new_object'):
            QMessageBox.warning(None, "错误", "当前小鼠还没有设置圆圈")
            return

        reply = QMessageBox.question(None, "确认",
            f"将 {mouse} 的圈位置应用到全部 {len(self._new_mice)} 只小鼠？",
            QMessageBox.Yes | QMessageBox.No)
        if reply != QMessageBox.Yes:
            return

        count = 0
        for mid in self._new_mice:
            self._all_calibs[mid] = {
                'old_object': cfg['old_object'],
                'new_object': cfg['new_object'],
                'pixel2cm': cfg.get('pixel2cm', 1.0),
                'arena': cfg.get('arena'),
                'calibrated': True,
                'mouse_id': mid,
            }
            count += 1
        self._save_all_calibs()
        self._nav_to(self._cur_idx)

    def _save_current_calib(self):
        self._auto_save_current()
        self._save_all_calibs()
        QMessageBox.information(None, "完成", f"已保存 {len(self._all_calibs)} 只小鼠的标定到磁盘")

    def _auto_save_current(self):
        self._sync_roi_from_circles()
        self._sync_arena_from_rect()
        if self._cur_idx < 0:
            return
        mouse = self._new_mice[self._cur_idx]
        if self._roi_old and self._roi_new:
            self._save_calib_to_dict(mouse)

    def _save_calib_to_dict(self, mouse):
        cfg = {
            'old_object': self._roi_old,
            'new_object': self._roi_new,
            'pixel2cm': self._pixel2cm or 1.0,
            'calibrated': True,
            'mouse_id': mouse,
        }
        if self._arena_x1 != self._arena_x2:
            cfg['arena'] = {
                'x1': self._arena_x1, 'y1': self._arena_y1,
                'x2': self._arena_x2, 'y2': self._arena_y2
            }
        self._all_calibs[mouse] = cfg

    def _save_all_calibs(self):
        out_dir = self._get_out_dir()
        calib_dir = os.path.join(out_dir, "calibrations") if out_dir else None
        if not calib_dir:
            return
        os.makedirs(calib_dir, exist_ok=True)
        for mid, cfg in self._all_calibs.items():
            path = os.path.join(calib_dir, f"{mid}.json")
            with open(path, 'w') as f:
                json.dump(cfg, f, indent=2)

    # ---- 训练模型 ----
    def _train_model(self):
        if len(self._all_calibs) < 2:
            QMessageBox.warning(None, "错误", "至少需要2只小鼠的标定数据才能训练")
            return

        old_cxs, old_cys, old_rs = [], [], []
        new_cxs, new_cys, new_rs = [], [], []
        p2cms = []

        for mid, cfg in self._all_calibs.items():
            o = cfg.get('old_object')
            n = cfg.get('new_object')
            if not o or not n:
                continue
            old_cxs.append(o['cx']); old_cys.append(o['cy']); old_rs.append(o.get('r', 0))
            new_cxs.append(n['cx']); new_cys.append(n['cy']); new_rs.append(n.get('r', 0))
            p2cms.append(cfg.get('pixel2cm', 1.0))

        if len(old_cxs) < 2:
            return

        model = {
            'old_object': {
                'cx_mean': np.mean(old_cxs), 'cx_std': np.std(old_cxs),
                'cy_mean': np.mean(old_cys), 'cy_std': np.std(old_cys),
                'r_mean': np.mean(old_rs), 'r_std': np.std(old_rs),
            },
            'new_object': {
                'cx_mean': np.mean(new_cxs), 'cx_std': np.std(new_cxs),
                'cy_mean': np.mean(new_cys), 'cy_std': np.std(new_cys),
                'r_mean': np.mean(new_rs), 'r_std': np.std(new_rs),
            },
            'pixel2cm_mean': np.mean(p2cms),
            'n_samples': len(old_cxs),
            'mouse_ids': list(self._all_calibs.keys()),
        }

        out_dir = self._get_out_dir()
        model_dir = os.path.join(out_dir, "models") if out_dir else os.path.expanduser("~")
        os.makedirs(model_dir, exist_ok=True)
        path = os.path.join(model_dir, "nor_detection_model.json")
        with open(path, 'w') as f:
            json.dump(model, f, indent=2, default=float)

        msg = (f"模型已训练并保存\n训练样本: {model['n_samples']} 只小鼠\n"
               f"旧物体中心: ({model['old_object']['cx_mean']:.0f}±{model['old_object']['cx_std']:.0f})\n"
               f"新物体中心: ({model['new_object']['cx_mean']:.0f}±{model['new_object']['cx_std']:.0f})")
        QMessageBox.information(None, "训练完成", msg)

    def _load_trained_model(self):
        out_dir = self._get_out_dir()
        model_dir = os.path.join(out_dir, "models") if out_dir else None
        if not model_dir:
            return None
        path = os.path.join(model_dir, "nor_detection_model.json")
        if os.path.exists(path):
            with open(path, 'r') as f:
                return json.load(f)
        return None

    def _predict_with_model(self, bg_path, model):
        """用训练模型预测当前背景图的物体位置"""
        try:
            img = imread_cn(bg_path)
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            blur = cv2.GaussianBlur(gray, (9, 9), 2)
            o_m = model['old_object']; n_m = model['new_object']
            expected_r = int((o_m['r_mean'] + n_m['r_mean']) / 2)

            circles = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT, dp=1.2, minDist=40,
                                        param1=50, param2=15,
                                        minRadius=max(5, expected_r // 2),
                                        maxRadius=expected_r * 2)
            if circles is not None:
                circles = np.uint16(np.around(circles))
                pts = [(c[0], c[1], float(c[2])) for c in circles[0]]
                old_pred = (o_m['cx_mean'], o_m['cy_mean'])
                new_pred = (n_m['cx_mean'], n_m['cy_mean'])

                if len(pts) >= 2:
                    pts.sort(key=lambda p: (p[0] - old_pred[0])**2 + (p[1] - old_pred[1])**2)
                    old_pt = pts[0]
                    pts2 = [p for p in pts if (p[0] - new_pred[0])**2 + (p[1] - new_pred[1])**2 < 10000]
                    if pts2:
                        new_pt = min(pts2, key=lambda p: (p[0] - new_pred[0])**2 + (p[1] - new_pred[1])**2)
                    elif len(pts) >= 2:
                        new_pt = pts[1]
                    else:
                        new_pt = old_pt
                    return {
                        'old_object': {'cx': float(old_pt[0]), 'cy': float(old_pt[1]),
                                       'r': float(old_pt[2]) * 2.2, 'inner_r': float(old_pt[2]) * 1.3},
                        'new_object': {'cx': float(new_pt[0]), 'cy': float(new_pt[1]),
                                       'r': float(new_pt[2]) * 2.2, 'inner_r': float(new_pt[2]) * 1.3},
                        'pixel2cm': model.get('pixel2cm_mean', 1.0),
                        'method': 'model'
                    }
        except Exception:
            pass
        return None

    # ---- ROI 绘制 ----
    def _draw_roi_double(self, roi, color):
        cx, cy, r = roi['cx'], roi['cy'], roi['r']
        inner_r = roi.get('inner_r', 32.5)
        is_old = (color.red() > 100)
        label = "Old" if is_old else "New"

        outer = MovableCircle(cx, cy, r, color, label, False)
        outer.setData(0, 'outer')
        outer.setData(1, label)
        self._scene.addItem(outer)
        self._roi_items.append(outer)

        inner = MovableCircle(cx, cy, inner_r, color, label, True)
        inner.setData(0, 'inner')
        inner.setData(1, label)
        self._scene.addItem(inner)
        self._roi_items.append(inner)

    def _draw_arena(self, x1, y1, x2, y2):
        rect = MovableRect(x1, y1, x2, y2)
        rect.setData(0, 'arena')
        self._scene.addItem(rect)
        self._arena_rect = rect
        self._roi_items.append(rect)

    # ---- 手动绘制 ----
    def _start_draw_old(self):
        self._drawing_mode = 'old'; self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._view.mousePressEvent = self._roi_mouse_press

    def _start_draw_new(self):
        self._drawing_mode = 'new'; self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._view.mousePressEvent = self._roi_mouse_press

    def _start_draw_scale(self):
        self._drawing_mode = 'scale'; self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._view.mousePressEvent = self._scale_mouse_press

    def _roi_mouse_press(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = self._view.mapToScene(event.position().toPoint())
        self._click_points.append(pos)
        if len(self._click_points) == 2:
            center = self._click_points[0]
            roi = {'cx': center.x(), 'cy': center.y(), 'r': 50.0, 'inner_r': 32.5}
            if self._drawing_mode == 'old':
                self._roi_old = roi
                color = QColor(200, 0, 200)
            else:
                self._roi_new = roi
                color = QColor(0, 180, 180)
            self._draw_roi_double(roi, color)
            self._click_points = []; self._drawing_mode = None
            self._view.setCursor(Qt.ArrowCursor)
            self._view.mousePressEvent = None
            self._update_roi_status()

    def _scale_mouse_press(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = self._view.mapToScene(event.position().toPoint())
        self._click_points.append(pos)
        if len(self._click_points) == 2:
            self._scale_start = self._click_points[0]
            self._scale_end = self._click_points[1]
            self._click_points = []; self._drawing_mode = None
            self._view.setCursor(Qt.ArrowCursor)
            self._view.mousePressEvent = None
            QMessageBox.information(None, "提示", "比例尺已设置，点击'确认比例尺'计算")

    def _confirm_scale(self):
        if self._scale_start is None or self._scale_end is None:
            QMessageBox.warning(None, "错误", "请先画比例尺线")
            return
        try:
            cm = float(self._t2_arena_cm.text().strip())
        except ValueError:
            QMessageBox.warning(None, "错误", "请输入有效的比例尺长度")
            return
        px = ((self._scale_start.x() - self._scale_end.x())**2 +
              (self._scale_start.y() - self._scale_end.y())**2)**0.5
        self._pixel2cm = cm / px if px > 0 else 1.0
        self._lbl_pixel2cm.setText(f"{self._pixel2cm:.4f}")

    def _update_roi_status(self):
        parts = []
        if self._roi_old:
            inner = self._roi_old.get('inner_r', 0)
            parts.append(f"旧物: r={inner:.0f}px | 探索: r={self._roi_old['r']:.0f}px")
        if self._roi_new:
            inner = self._roi_new.get('inner_r', 0)
            parts.append(f"新物: r={inner:.0f}px | 探索: r={self._roi_new['r']:.0f}px")
        if self._arena_x1 != self._arena_x2:
            parts.append(f"Arena: {self._arena_x2-self._arena_x1:.0f}x{self._arena_y2-self._arena_y1:.0f}px")
        if self._pixel2cm:
            parts.append(f"p2cm: {self._pixel2cm:.4f}")
        self._lbl_roi_status.setText(" | ".join(parts) if parts else "未配置")

    # ---- 微调控件 ----
    def _on_scene_selection_changed(self):
        selected = self._scene.selectedItems()
        if not selected:
            self._selected_circle = None; self._lbl_selected.setText("无")
            return
        item = selected[0]

        if isinstance(item, MovableRect):
            self._selected_circle = None
            self._spin_updating = True
            self._spin_ax1.setValue(item.x1); self._spin_ay1.setValue(item.y1)
            self._spin_ax2.setValue(item.x2); self._spin_ay2.setValue(item.y2)
            self._lbl_selected.setText("Arena 活动区域")
            self._spin_updating = False
            return

        if not isinstance(item, MovableCircle):
            return
        self._selected_circle = item
        self._spin_updating = True
        self._spin_cx.setValue(item.cx)
        self._spin_cy.setValue(item.cy)
        label = item.data(1)
        if item.data(0) == 'outer':
            self._lbl_selected.setText(f"{'旧' if label=='Old' else '新'}物体 外圈")
            self._spin_r.setValue(item.radius); self._spin_r.setEnabled(True)
            inner_r = 32.5
            for it in self._roi_items:
                if isinstance(it, MovableCircle) and it.data(0) == 'inner' and it.data(1) == label:
                    inner_r = it.radius; break
            self._spin_inner.setValue(inner_r)
        elif item.data(0) == 'inner':
            self._lbl_selected.setText(f"{'旧' if label=='Old' else '新'}物体 内圈")
            self._spin_inner.setValue(item.radius); self._spin_r.setEnabled(False)
        else:
            self._lbl_selected.setText(f"{'旧' if label=='Old' else '新'}")
            self._spin_r.setValue(item.radius); self._spin_r.setEnabled(True)
        self._spin_updating = False

    def _on_spin_cx(self, val):
        if self._spin_updating or not self._selected_circle: return
        self._selected_circle.cx = val
        self._selected_circle.setPos(val, self._selected_circle.cy)
        self._sync_roi_from_circles()

    def _on_spin_cy(self, val):
        if self._spin_updating or not self._selected_circle: return
        self._selected_circle.cy = val
        self._selected_circle.setPos(self._selected_circle.cx, val)
        self._sync_roi_from_circles()

    def _on_spin_r(self, val):
        if self._spin_updating or not self._selected_circle: return
        if self._selected_circle.is_inner: return
        self._selected_circle.set_radius(val)
        self._sync_roi_from_circles()

    def _on_spin_inner(self, val):
        if self._spin_updating or not self._selected_circle: return
        label = self._selected_circle.data(1)
        if self._selected_circle.data(0) == 'inner':
            self._selected_circle.set_radius(val)
        else:
            for it in self._roi_items:
                if isinstance(it, MovableCircle) and it.data(0) == 'inner' and it.data(1) == label:
                    it.set_radius(val); break
        self._sync_roi_from_circles()

    def _sync_roi_from_circles(self):
        for it in self._roi_items:
            if not isinstance(it, MovableCircle) or it.data(0) != 'outer':
                continue
            label = it.data(1)
            roi = {'cx': it.cx, 'cy': it.cy, 'r': it.radius}
            for it2 in self._roi_items:
                if isinstance(it2, MovableCircle) and it2.data(0) == 'inner' and it2.data(1) == label:
                    roi['inner_r'] = it2.radius; break
            if label == 'Old':
                self._roi_old = roi
            elif label == 'New':
                self._roi_new = roi
        self._update_roi_status()

    def _sync_arena_from_rect(self):
        if self._arena_rect:
            self._arena_x1 = self._arena_rect.x1
            self._arena_y1 = self._arena_rect.y1
            self._arena_x2 = self._arena_rect.x2
            self._arena_y2 = self._arena_rect.y2

    def _on_spin_arena(self, val):
        if self._spin_updating or not self._arena_rect:
            return
        self._arena_x1 = self._spin_ax1.value()
        self._arena_y1 = self._spin_ay1.value()
        self._arena_x2 = self._spin_ax2.value()
        self._arena_y2 = self._spin_ay2.value()
        self._arena_rect.set_bounds(self._arena_x1, self._arena_y1, self._arena_x2, self._arena_y2)

    # ==================== Tab 3: 分析 ====================

    def build_analysis_tab(self, parent):
        w = QWidget(parent)
        l = QVBoxLayout(w)

        g = QGroupBox("分析参数")
        gg = QGridLayout(g)
        gg.addWidget(QLabel("实验时长(分钟):"), 0, 0)
        self._t3_time = QLineEdit("5")
        self._t3_time.setMaximumWidth(80)
        gg.addWidget(self._t3_time, 0, 1)
        l.addWidget(g)

        # 标定状态
        g_roi = QGroupBox("标定状态")
        grol = QVBoxLayout(g_roi)
        self._lbl3_roi = QLabel("未检测")
        grol.addWidget(self._lbl3_roi)
        self._btn_check_calibs = QPushButton("检查标定文件")
        self._btn_check_calibs.clicked.connect(self._check_calibs_status)
        grol.addWidget(self._btn_check_calibs)
        l.addWidget(g_roi)

        self._btn_analyze = QPushButton("运行 NOR 分析")
        self._btn_analyze.setFont(QFont("Microsoft YaHei", 12))
        self._btn_analyze.setStyleSheet("background:#4CAF50;color:white;padding:10px")
        self._btn_analyze.clicked.connect(self._run_analysis)
        l.addWidget(self._btn_analyze)

        self._pbar = QProgressBar()
        self._pbar.setVisible(False)
        l.addWidget(self._pbar)
        self._lbl_status = QLabel("")
        l.addWidget(self._lbl_status)

        # 结果预览
        self._lbl3_result = QLabel("")
        self._lbl3_result.setWordWrap(True)
        l.addWidget(self._lbl3_result)
        l.addStretch()

        return w

    def _check_calibs_status(self):
        out_dir = self._get_out_dir()
        if not out_dir:
            self._lbl3_roi.setText("请先在Tab1设置输出目录")
            return
        calib_dir = os.path.join(out_dir, "calibrations")
        if not os.path.isdir(calib_dir):
            self._lbl3_roi.setText(f"标定目录不存在: {calib_dir}")
            return
        calibs = sorted(glob.glob(os.path.join(calib_dir, "*.json")))
        if not calibs:
            self._lbl3_roi.setText("标定目录为空，请先在Tab2标定")
        else:
            self._lbl3_roi.setText(f"已标定 {len(calibs)} 只小鼠")

    def _run_analysis(self):
        csv_dir = self._get_csv_dir()
        bg_dir = self._get_bg_dir()
        save_dir = self._get_save_dir()
        out_dir = self._get_out_dir()

        if not csv_dir or not os.path.isdir(csv_dir):
            QMessageBox.warning(None, "错误", "请先在Tab1完成视频处理或加载已有数据")
            return

        # 加载逐只标定
        calib_map = {}
        calib_dir = os.path.join(out_dir, "calibrations") if out_dir else None
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(glob.glob(os.path.join(calib_dir, "*.json"))):
                try:
                    with open(f, 'r') as fp:
                        cfg = json.load(fp)
                    mid = os.path.basename(f).replace('.json', '')
                    calib_map[mid] = cfg
                except Exception:
                    pass

        # 也合并内存中的标定
        calib_map.update(self._all_calibs)

        self._lbl3_roi.setText(f"加载了 {len(calib_map)} 只小鼠的标定")

        try:
            tmin = int(self._t3_time.text().strip())
        except ValueError:
            tmin = 5

        self._btn_analyze.setEnabled(False)
        self._pbar.setVisible(True)
        self._pbar.setValue(0)

        self._worker = NORAnalysisWorker(csv_dir, bg_dir, save_dir, calib_map, tmin)
        self._worker.progress.connect(lambda c, t, s: self._on_progress(c, t, s))
        self._worker.finished.connect(self._on_done)
        self._worker.start()

    def _get_save_dir(self):
        if hasattr(self._main, 'analyzed_dir'):
            return self._main.analyzed_dir
        out_dir = self._get_out_dir()
        return os.path.join(out_dir, "analyzed", "NOR") if out_dir else ""

    def _on_progress(self, c, t, s):
        self._pbar.setMaximum(t)
        self._pbar.setValue(c)
        self._lbl_status.setText(s)

    def _on_done(self, results, di_df):
        self._btn_analyze.setEnabled(True)
        errors = [r for r in results if 'error' in r]
        good = [r for r in results if 'error' not in r]
        if not good:
            err_names = ", ".join([r.get('file', '?') for r in errors[:5]])
            QMessageBox.warning(None, "分析失败", f"NOR分析全部失败!\n{len(errors)} 个: {err_names}")
            return
        msg = f"分析完成! {len(good)} 个视频"
        if di_df is not None and not di_df.empty:
            mean_di = di_df['DI'].mean()
            mean_pi = di_df['PI'].mean()
            valid_n = int(di_df['valid'].sum()) if 'valid' in di_df.columns else len(di_df)
            msg += (f"\n平均 DI: {mean_di:.3f} | 平均 PI: {mean_pi:.1f}% "
                    f"| 有效数据: {valid_n}/{len(di_df)}")
            self._lbl3_result.setText(
                f"DI = {mean_di:.3f} (n={len(di_df)}, 有效={valid_n})\n"
                f"PI = {mean_pi:.1f}% (随机=50%)\n"
                f"{NOR_INTERPRETATION}"
            )
        if errors:
            err_names = ", ".join([r['file'] for r in errors[:5]])
            msg += f"\n\n{len(errors)} 个失败: {err_names}"
        QMessageBox.information(None, "完成", msg)

    # ==================== 外部调用接口 ====================

    def run_analysis(self, csv_dir, bg_dir, save_dir, calib_map, total_min):
        """同步执行分析（供主窗口直接调用），返回 (results_list, di_df)"""
        os.makedirs(save_dir, exist_ok=True)
        csv_files = sorted(glob.glob(os.path.join(csv_dir, "**", "*.csv"), recursive=True))
        results = []

        for csv_path in csv_files:
            name = os.path.basename(csv_path).replace('.csv', '')
            bg_path = find_file_recursive(bg_dir, name + '.png')
            if not os.path.exists(bg_path):
                bg_path = os.path.join(bg_dir,
                    name.replace('_old', '').replace('_new', '') + '.png')

            base_id = name.replace('_old', '').replace('_new', '')
            roi_config = calib_map.get(name, calib_map.get(base_id)) if calib_map else None
            if not roi_config:
                continue

            try:
                r = analyze_one_mouse_nor(csv_path, bg_path, roi_config, save_dir, total_min)
                results.append(r)
            except Exception as e:
                results.append({'file': name, 'error': str(e)})

        combined = combine_nor_results(save_dir, meta_csv=os.path.join(os.path.dirname(save_dir), "mice_metadata.csv"))
        di_df = None
        if combined is not None:
            di_df = compute_discrimination_index(combined)
            if di_df is not None and not di_df.empty:
                di_df.to_csv(os.path.join(save_dir, 'NOR_discrimination_index.csv'), index=False)

        return results, di_df
