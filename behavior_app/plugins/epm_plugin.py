# -*- coding: utf-8 -*-
"""十字高架 (Elevated Plus Maze) 分析插件 — 开臂/闭臂/中心区 校准 + 分析"""

import os, json, glob
import cv2
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter
from shapely.geometry import Point, Polygon

from PySide6.QtCore import Qt, QRectF, Signal, QThread
from PySide6.QtGui import QPen, QColor, QBrush, QPixmap, QImage, QFont, QPolygonF, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QPushButton, QLabel, QLineEdit, QProgressBar, QFileDialog, QMessageBox,
    QGraphicsView, QGraphicsScene, QGraphicsRectItem, QGraphicsPixmapItem,
    QDoubleSpinBox,
)
from behavior_app.core.file_utils import imread_cn, imwrite_cn, find_file_recursive


# ==================== MovableRect ====================

class MovableRect(QGraphicsRectItem):
    """可拖拽矩形 — 支持四角缩放、方向键微移"""

    HANDLE_SIZE = 10

    def __init__(self, x1, y1, x2, y2):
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
        self._default_pen = None
        self.setZValue(0)

    def set_default_pen(self, color, width=1, style=Qt.DashLine):
        pen = QPen(QColor(*color))
        pen.setWidth(width)
        pen.setStyle(style)
        self._default_pen = pen
        self.setPen(pen)

    def paint(self, painter, option, widget):
        if self.isSelected() and self._default_pen:
            pen = QPen(self._default_pen.color())
            pen.setWidth(2)
            pen.setStyle(self._default_pen.style())
            self.setPen(pen)
            painter.setBrush(QBrush(self._default_pen.color()))
            painter.setPen(Qt.NoPen)
            for cx, cy in self._corners():
                painter.drawRect(QRectF(cx - self.HANDLE_SIZE / 2, cy - self.HANDLE_SIZE / 2,
                                        self.HANDLE_SIZE, self.HANDLE_SIZE))
        elif self._default_pen:
            self.setPen(self._default_pen)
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


# ==================== 分析核心 ====================

def classify_epm_zone(px, py, open_polys, close_polys):
    """判断一个点在 EPM 中的位置

    open_polys / close_polys: list of shapely Polygon 或 None

    规则（参考 legacy EPM.py）：
    - open:  质心在任一开臂多边形内 且 不在任一闭臂多边形内
    - close: 质心在任一闭臂多边形内 且 不在任一开臂多边形内
    - center: 其他（含开闭臂重叠区 + 中间方形区域）

    注意：使用的是小鼠跟踪质心（centroid）判定，不是"全身进入"。
    这是行为学软件（EthoVision、ANY-maze 等）的通用标准——
    质心进入 ≈ 身体大部分进入，实际使用中与人工评分高度一致。
    """
    pt = Point(px, py)
    in_open = any(p.contains(pt) for p in open_polys) if open_polys else False
    in_close = any(p.contains(pt) for p in close_polys) if close_polys else False

    if in_open and not in_close:
        return 'open'
    elif in_close and not in_open:
        return 'close'
    else:
        return 'center'


def rect_to_polygon(x1, y1, x2, y2):
    """矩形 → shapely Polygon"""
    if x1 == x2 or y1 == y2:
        return None
    return Polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])


def _compute_center_rects(open_arms, close_arms):
    """从开臂/闭臂矩形自动推算中心交叉区域

    EPM 的 4 条臂分别绘制，中间可能不重叠形成缺口。
    中心区域 = 开臂与闭臂在 x/y 方向各自的重叠范围取交集。
    返回 [{'x1','y1','x2','y2'}] 或空列表。
    """
    if not open_arms or not close_arms:
        return []

    oa_x1 = min(a['x1'] for a in open_arms)
    oa_x2 = max(a['x2'] for a in open_arms)
    oa_y1 = min(a['y1'] for a in open_arms)
    oa_y2 = max(a['y2'] for a in open_arms)

    ca_x1 = min(a['x1'] for a in close_arms)
    ca_x2 = max(a['x2'] for a in close_arms)
    ca_y1 = min(a['y1'] for a in close_arms)
    ca_y2 = max(a['y2'] for a in close_arms)

    cx1 = max(oa_x1, ca_x1)
    cx2 = min(oa_x2, ca_x2)
    cy1 = max(oa_y1, ca_y1)
    cy2 = min(oa_y2, ca_y2)

    if cx1 >= cx2 or cy1 >= cy2:
        return []  # 臂未交叉，返回空

    return [{'x1': cx1, 'y1': cy1, 'x2': cx2, 'y2': cy2}]


def analyze_one_mouse_epm(csv_path, bg_path, save_dir, total_min=5, roi_config=None):
    """分析一只小鼠的 EPM 数据

    roi_config: {'open_arms': [{...}], 'close_arms': [{...}], 'center_rects': [{...}], 'pixel2cm': float}
    区域外的跟踪点（不在 open+close+center 并集内）被标记为 'outside'，不参与统计。
    """
    name = os.path.basename(csv_path).replace('.csv', '')
    df = pd.read_csv(csv_path, index_col=0)
    if 'X' not in df.columns or 'Y' not in df.columns:
        raise ValueError(f"CSV 缺少 X/Y 列: {csv_path}")

    # ---- 去噪：帧间异常跳跃过滤 ----
    # 追踪已通过十字掩膜限定区域，不再需要区域外过滤
    xs = df['X'].values.astype(float)
    ys = df['Y'].values.astype(float)
    n = len(xs)

    # 帧间跳跃 >80px（跟踪器瞬间跳到错误位置）
    steps = np.sqrt(np.diff(xs) ** 2 + np.diff(ys) ** 2)
    bad = np.zeros(n, dtype=bool)
    bad[1:] = steps > 80

    xs_fixed = xs.copy()
    ys_fixed = ys.copy()
    for i in range(1, n):
        if bad[i]:
            prev = i - 1
            while prev >= 0 and bad[prev]:
                prev -= 1
            nxt = i + 1
            while nxt < n and bad[nxt]:
                nxt += 1
            if prev >= 0 and nxt < n:
                t = (i - prev) / (nxt - prev)
                xs_fixed[i] = xs_fixed[prev] + (xs[nxt] - xs_fixed[prev]) * t
                ys_fixed[i] = ys_fixed[prev] + (ys[nxt] - ys_fixed[prev]) * t
            elif prev >= 0:
                xs_fixed[i] = xs_fixed[prev]
                ys_fixed[i] = ys_fixed[prev]
            elif nxt < n:
                xs_fixed[i] = xs[nxt]
                ys_fixed[i] = ys[nxt]

    df['X'] = xs_fixed
    df['Y'] = ys_fixed
    if bad.sum() > 0:
        print(f"  [去噪] {name}: 修正 {bad.sum()} 帧 (跳跃)")

    # ---- 构建区域多边形 ----
    open_polys = []
    close_polys = []
    x1_a = x2_a = y1_a = y2_a = None

    if roi_config:
        for oa in roi_config.get('open_arms', []):
            p = rect_to_polygon(oa['x1'], oa['y1'], oa['x2'], oa['y2'])
            if p: open_polys.append(p)
        for ca in roi_config.get('close_arms', []):
            p = rect_to_polygon(ca['x1'], ca['y1'], ca['x2'], ca['y2'])
            if p: close_polys.append(p)
        all_rects = (roi_config.get('open_arms', []) +
                     roi_config.get('close_arms', []) +
                     roi_config.get('center_rects', []))
        if all_rects:
            x1_a = min(r['x1'] for r in all_rects)
            y1_a = min(r['y1'] for r in all_rects)
            x2_a = max(r['x2'] for r in all_rects)
            y2_a = max(r['y2'] for r in all_rects)
        p2cm = roi_config.get('pixel2cm', 1.0)
    else:
        x1_a, x2_a = np.percentile(df['X'], [1, 99])
        y1_a, y2_a = np.percentile(df['Y'], [1, 99])
        p2cm = 40.0 / (x2_a - x1_a) if (x2_a - x1_a) > 0 else 1.0

    # ---- 逐帧分类（无 outside，每帧必然是 open/close/center 之一） ----
    labels = [classify_epm_zone(r['X'], r['Y'], open_polys, close_polys)
              for _, r in df.iterrows()]
    df['location'] = labels

    # ---- 距离/速度 ----
    xs, ys = df['X'].values, df['Y'].values
    pdist = np.sqrt(np.diff(xs, prepend=xs[0]) ** 2 + np.diff(ys, prepend=ys[0]) ** 2)
    freq = len(df) / (total_min * 60) if total_min > 0 else 1.0
    adist = pdist * p2cm
    vel = adist * freq
    df['actual_dist'] = adist
    df['velocity'] = vel

    dv = df.iloc[1:]

    # ---- 按区域统计 ----
    s1g = dv.groupby('location')['velocity'].mean()
    s2g = dv.groupby('location')['actual_dist'].sum()
    s3g = dv.groupby('location').size() / freq
    s3g.name = 'time'
    s4g = dv[dv['velocity'] == 0].groupby('location').size() / freq
    s4g.name = 'immobility_time'
    df_sep = pd.concat([s1g, s2g, s3g, s4g], axis=1)
    df_sep['file'] = name
    df_sep.to_csv(os.path.join(save_dir, f'{name}_sep.csv'))

    # ---- 汇总指标 ----
    def _zone_time(zone):
        return df_sep.loc[zone, 'time'] if zone in df_sep.index else 0.0

    if len(dv) > 1:
        open_entries = int(np.sum(
            (dv['location'].values[:-1] != 'open') &
            (dv['location'].values[1:] == 'open')))
        close_entries = int(np.sum(
            (dv['location'].values[:-1] != 'close') &
            (dv['location'].values[1:] == 'close')))
    else:
        open_entries = close_entries = 0

    ot = _zone_time('open'); ct = _zone_time('close'); cet = _zone_time('center')
    result = {
        'file': name,
        'total_dist': dv['actual_dist'].sum(),
        'velocity': dv['velocity'].mean(),
        'velocity_mov': dv.loc[dv.velocity != 0, 'velocity'].mean() if (dv.velocity != 0).any() else 0.0,
        'immobility_time': (dv['velocity'] == 0).sum() / freq,
        'open_time': ot, 'close_time': ct, 'center_time': cet,
        'open_entries': open_entries, 'close_entries': close_entries,
        'open_pct': ot / ((ot + ct + cet) or 1) * 100,
    }
    pd.DataFrame([result]).to_csv(os.path.join(save_dir, f'{name}_all.csv'), index=False)

    # ---- 绘图 ----
    if bg_path and os.path.exists(bg_path):
        try:
            _draw_epm_route(df, name, bg_path, save_dir,
                            open_polys, close_polys,
                            x1_a, y1_a, x2_a, y2_a)
            _draw_epm_heatmap(df, name, bg_path, save_dir,
                              open_polys, close_polys,
                              x1_a, y1_a, x2_a, y2_a)
        except Exception as e:
            print(f"  [!] 绘图失败 {name}: {e}")

    return result


def _draw_epm_route(df, name, bg_path, save_dir, open_polys, close_polys, x1, y1, x2, y2):
    """绘制 EPM 轨迹图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]
    overlay = bg_img.copy()

    # arena 外框
    if x1 and x2:
        pts = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], np.int32).reshape((-1, 1, 2))
        cv2.polylines(overlay, [pts], True, (128, 128, 128), 1, cv2.LINE_AA)

    # 区域框：open=红色, close=蓝色
    for polys, color in [(open_polys, (50, 50, 255)),
                          (close_polys, (255, 50, 50))]:
        for poly in polys:
            if poly and not poly.is_empty:
                coords = np.array(poly.exterior.coords, np.int32).reshape((-1, 1, 2))
                cv2.polylines(overlay, [coords], True, color, 2, cv2.LINE_AA)

    # 轨迹
    step = max(1, len(df) // 8000)
    ld = df['location'].values[::step]
    xs = df['X'].values[::step].astype(np.int32)
    ys = df['Y'].values[::step].astype(np.int32)

    for i in range(1, len(xs)):
        if ld[i] == 'outside':
            continue  # 跳过噪点
        if ld[i] == 'open':
            color = (50, 50, 255)     # 红
        elif ld[i] == 'close':
            color = (255, 50, 50)     # 蓝
        else:
            color = (50, 200, 50)     # 绿(center)
        cv2.line(overlay, (xs[i - 1], ys[i - 1]), (xs[i], ys[i]), color, 1)

    cv2.putText(overlay, name, (20, 50), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)
    overlay_2x = cv2.resize(overlay, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(save_dir, f'{name}_route.png'), overlay_2x)


def _draw_epm_heatmap(df, name, bg_path, save_dir, open_polys, close_polys, x1, y1, x2, y2):
    """绘制 EPM 热力图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]

    heat, _, _ = np.histogram2d(df['X'].values, df['Y'].values, bins=200,
                                range=[[0, w], [0, h]])
    heat = gaussian_filter(heat, sigma=5)
    heat_norm = (heat / (heat.max() + 1e-8) * 255).astype(np.uint8)
    heat_color = cv2.applyColorMap(heat_norm, cv2.COLORMAP_JET)
    heat_color = cv2.resize(heat_color, (w, h))
    heat_blend = cv2.addWeighted(bg_img, 0.5, heat_color, 0.5, 0)

    for polys in [open_polys, close_polys]:
        for poly in polys:
            if poly and not poly.is_empty:
                coords = np.array(poly.exterior.coords, np.int32).reshape((-1, 1, 2))
                cv2.polylines(heat_blend, [coords], True, (255, 255, 255), 2, cv2.LINE_AA)

    cv2.putText(heat_blend, name + ' heatmap', (20, 50), cv2.FONT_HERSHEY_DUPLEX, 1.0,
                (255, 255, 255), 2)
    heat_2x = cv2.resize(heat_blend, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(save_dir, f'{name}_heatmap.png'), heat_2x)


def combine_epm_results(analyzed_dir, meta_csv=None):
    """合并所有 _all.csv 为 indicator.csv，可选合并元数据"""
    all_files = sorted(glob.glob(os.path.join(analyzed_dir, '*_all.csv')))
    rows = []
    for f in all_files:
        d = pd.read_csv(f)
        if len(d) > 0:
            rows.append(d.iloc[0].to_dict())
    if not rows:
        return None
    combined = pd.DataFrame(rows)
    if 'file' in combined.columns:
        combined['mouse_id'] = combined['file']
        combined = combined.drop(columns=['file'])
    if 'mouse_id' in combined.columns:
        cols = ['mouse_id'] + [c for c in combined.columns if c != 'mouse_id']
        combined = combined[cols]
    # 元数据合并
    from behavior_app.core.file_utils import merge_metadata
    combined = merge_metadata(combined, meta_csv)
    out_path = os.path.join(analyzed_dir, 'indicator.csv')
    combined.to_csv(out_path, index=False)
    return combined


# ==================== 分析工作线程 ====================

class EPMAnalysisWorker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(list, object)

    def __init__(self, csv_dir, bg_dir, save_dir, calib_map=None, total_min=5):
        super().__init__()
        self.csv_dir = csv_dir
        self.bg_dir = bg_dir
        self.save_dir = save_dir
        self.calib_map = calib_map or {}
        self.total_min = total_min

    def run(self):
        os.makedirs(self.save_dir, exist_ok=True)
        csv_files = sorted(glob.glob(os.path.join(self.csv_dir, "**", "*.csv"), recursive=True))
        total = len(csv_files)
        results = []

        for i, csv_path in enumerate(csv_files):
            name = os.path.basename(csv_path).replace('.csv', '')
            bg_path = find_file_recursive(self.bg_dir, name + '.png')

            mouse_id = name
            roi = self.calib_map.get(mouse_id, {})
            if not roi and len(self.calib_map) > 0:
                self.progress.emit(i + 1, total, f"跳过(无标定): {name}")
                continue

            try:
                r = analyze_one_mouse_epm(csv_path, bg_path, self.save_dir,
                                          self.total_min, roi)
                results.append(r)
            except Exception as e:
                results.append({'file': name, 'error': str(e)})

            self.progress.emit(i + 1, total, f"分析: {name}")

        combined = combine_epm_results(self.save_dir, meta_csv=os.path.join(os.path.dirname(self.save_dir), "mice_metadata.csv"))
        self.progress.emit(total, total, f"分析完成! {len(results)} 只小鼠")
        self.finished.emit(results, combined)


# ==================== 插件类 ====================

class EPMPlugin:
    name = "十字高架 (EPM)"

    def __init__(self, main_window):
        self._main = main_window
        self._all_calibs = {}       # {mouse_id: {open_arms, close_arms, center_rects, pixel2cm}}
        self._epm_mice = []         # 小鼠 ID 列表
        self._cur_idx = -1
        self._bg_path = None
        self._bg_pixmap = None
        self._scene = None
        self._view = None
        self._open_rects = []       # list of MovableRect — 开臂
        self._close_rects = []      # list of MovableRect — 闭臂
        self._pixel2cm = None
        self._scale_start = None
        self._scale_end = None
        self._drawing_mode = None
        self._click_points = []
        self._orig_mouse_press = None  # 保存原始 mousePressEvent

    def _init_from_main(self):
        """Tab1 处理完成后调用"""
        self._init_epm_mice()

    def _init_epm_mice(self):
        """收集小鼠 ID：优先从 calib_frames 目录，回退到 bg_dir 背景图"""
        self._epm_mice = []
        # 优先用标定帧（追踪前即可标定）
        calib_dir = os.path.join(self._main.out_dir, "tracked", "calib_frames") if self._main.out_dir else None
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(os.listdir(calib_dir)):
                if f.endswith(('.png', '.jpg', '.bmp')):
                    self._epm_mice.append(os.path.splitext(f)[0])
        # 回退：用背景图
        if not self._epm_mice:
            bg = self._main.bg_dir if hasattr(self._main, 'bg_dir') and self._main.bg_dir else None
            if bg and os.path.isdir(bg):
                for f in sorted(os.listdir(bg)):
                    if f.endswith(('.png', '.jpg', '.bmp')):
                        self._epm_mice.append(os.path.splitext(f)[0])
        # 兜底：用 tracking CSV 对应的 mouse_ids
        if not self._epm_mice and hasattr(self._main, 'mouse_ids'):
            self._epm_mice = list(self._main.mouse_ids)
        if not self._epm_mice:
            return
        self._cur_idx = 0
        self._load_calibs_from_disk()
        self._nav_to(0)

    def is_ready(self):
        return len(self._all_calibs) > 0

    # ==================== Tab 2: ROI 逐只校准 ====================

    def build_calibration_tab(self, parent):
        w = QWidget(parent)
        l = QVBoxLayout(w)

        # 导航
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
        self._btn_draw_open = QPushButton("画开臂框")
        self._btn_draw_open.setStyleSheet("background:#E91E63;color:white;")
        self._btn_draw_open.clicked.connect(self._start_draw_open)
        op_h.addWidget(self._btn_draw_open)
        self._btn_del_open = QPushButton("删上一个")
        self._btn_del_open.clicked.connect(self._del_last_open)
        op_h.addWidget(self._btn_del_open)
        self._btn_draw_close = QPushButton("画闭臂框")
        self._btn_draw_close.setStyleSheet("background:#2196F3;color:white;")
        self._btn_draw_close.clicked.connect(self._start_draw_close)
        op_h.addWidget(self._btn_draw_close)
        self._btn_del_close = QPushButton("删上一个")
        self._btn_del_close.clicked.connect(self._del_last_close)
        op_h.addWidget(self._btn_del_close)
        self._btn_finish = QPushButton("完成绘制")
        self._btn_finish.setStyleSheet("background:#4CAF50;color:white;")
        self._btn_finish.clicked.connect(self._finish_drawing)
        op_h.addWidget(self._btn_finish)
        self._btn_scale = QPushButton("画比例尺线")
        self._btn_scale.setStyleSheet("background:#FF9800;color:white;")
        self._btn_scale.clicked.connect(self._start_scale)
        op_h.addWidget(self._btn_scale)
        self._btn_confirm_scale = QPushButton("确认比例尺")
        self._btn_confirm_scale.clicked.connect(self._confirm_scale)
        op_h.addWidget(self._btn_confirm_scale)
        op_h.addStretch()
        l.addLayout(op_h)

        # 计数行
        cnt_h = QHBoxLayout()
        cnt_h.addWidget(QLabel("开臂框数:"))
        self._lbl_open_cnt = QLabel("0")
        cnt_h.addWidget(self._lbl_open_cnt)
        cnt_h.addWidget(QLabel("  闭臂框数:"))
        self._lbl_close_cnt = QLabel("0")
        cnt_h.addWidget(self._lbl_close_cnt)
        cnt_h.addWidget(QLabel("  (各需≥2，中心区域自动由开闭臂交叉判定)"))
        cnt_h.addStretch()
        l.addLayout(cnt_h)

        # 比例尺信息行
        h2 = QHBoxLayout()
        h2.addWidget(QLabel("比例尺长度(cm):"))
        self._scale_cm_input = QLineEdit("40")
        self._scale_cm_input.setMaximumWidth(60)
        h2.addWidget(self._scale_cm_input)
        h2.addWidget(QLabel("  p/cm:"))
        self._lbl_p2cm = QLabel("未设置")
        h2.addWidget(self._lbl_p2cm)
        h2.addStretch()
        l.addLayout(h2)

        # QGraphicsView
        self._scene = QGraphicsScene()
        self._view = QGraphicsView(self._scene)
        self._view.setMinimumSize(640, 400)
        self._view.setFocusPolicy(Qt.StrongFocus)
        self._scene.selectionChanged.connect(self._on_selection_changed)
        l.addWidget(self._view, 1)

        # 微调面板
        fine_g = QGroupBox("微调（点击矩形选中后调节）")
        fine_l = QGridLayout(fine_g)
        fine_l.addWidget(QLabel("选中:"), 0, 0)
        self._lbl_selected = QLabel("无")
        fine_l.addWidget(self._lbl_selected, 0, 1, 1, 3)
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
        fine_l.addWidget(QLabel("拖拽=移动 | 拖四角=缩放 | 方向键=微移 (Shift+方向=大步)"), 2, 0, 1, 8)
        l.addWidget(fine_g)
        self._spin_updating = False

        # 底部按钮
        bot_h = QHBoxLayout()
        self._btn_save_all = QPushButton("保存全部到磁盘")
        self._btn_save_all.setStyleSheet("background:#4CAF50;color:white;")
        self._btn_save_all.clicked.connect(self._save_all_calibs)
        bot_h.addWidget(self._btn_save_all)
        self._btn_apply_all = QPushButton("应用到全部")
        self._btn_apply_all.setStyleSheet("background:#E91E63;color:white;")
        self._btn_apply_all.clicked.connect(self._apply_all)
        bot_h.addWidget(self._btn_apply_all)
        bot_h.addStretch()
        l.addLayout(bot_h)

        return w

    # ---- 导航 ----

    def _nav_to(self, idx):
        if idx < 0 or idx >= len(self._epm_mice):
            return
        self._auto_save_current()
        self._cur_idx = idx
        mouse = self._epm_mice[idx]
        self._lbl_mouse.setText(f"{mouse}  ({idx + 1}/{len(self._epm_mice)})")

        # 优先加载标定帧（追踪前），回退到背景图（追踪后）
        loaded = False
        calib_dir = os.path.join(self._main.out_dir, "tracked", "calib_frames") if self._main.out_dir else None
        bg_dir = self._main.bg_dir if hasattr(self._main, 'bg_dir') else ""
        for search_dir, exts in [(calib_dir, ['.png', '.jpg', '.bmp']),
                                  (bg_dir, ['.png', '.jpg', '.bmp'])]:
            if not search_dir:
                continue
            for ext in exts:
                img_path = os.path.join(search_dir, mouse + ext)
                if os.path.exists(img_path):
                    img = QImage(img_path)
                    if not img.isNull():
                        self._scene.clear()
                        self._open_rects.clear()
                        self._close_rects.clear()
                        self._bg_pixmap = QPixmap.fromImage(img)
                        self._scene.addPixmap(self._bg_pixmap)
                        self._view.setSceneRect(self._bg_pixmap.rect())
                        loaded = True
                        break
            if loaded:
                break

        if not loaded:
            QMessageBox.warning(None, "提示",
                f"未找到 {mouse} 的标定图像\n请先在 Tab1 完成视频分割。")
            return

        calib = self._all_calibs.get(mouse, {})
        for a in calib.get('open_arms', []):
            self._draw_open_rect(a['x1'], a['y1'], a['x2'], a['y2'])
        for a in calib.get('close_arms', []):
            self._draw_close_rect(a['x1'], a['y1'], a['x2'], a['y2'])
        if calib.get('pixel2cm'):
            self._pixel2cm = calib['pixel2cm']
            self._lbl_p2cm.setText(f"{self._pixel2cm:.4f}")
        else:
            self._lbl_p2cm.setText("未设置")
        self._update_cnt_labels()

    def _nav_prev(self):
        self._nav_to(max(0, self._cur_idx - 1))

    def _nav_next(self):
        self._nav_to(min(len(self._epm_mice) - 1, self._cur_idx + 1))

    def _auto_save_current(self):
        if self._cur_idx < 0 or not self._epm_mice:
            return
        mouse = self._epm_mice[self._cur_idx]
        cfg = {'pixel2cm': self._pixel2cm or 1.0}
        open_arms = []
        for r in self._open_rects:
            open_arms.append({'x1': r.x1, 'y1': r.y1, 'x2': r.x2, 'y2': r.y2})
        cfg['open_arms'] = open_arms
        close_arms = []
        for r in self._close_rects:
            close_arms.append({'x1': r.x1, 'y1': r.y1, 'x2': r.x2, 'y2': r.y2})
        cfg['close_arms'] = close_arms
        self._all_calibs[mouse] = cfg

    def _update_cnt_labels(self):
        self._lbl_open_cnt.setText(str(len(self._open_rects)))
        self._lbl_close_cnt.setText(str(len(self._close_rects)))

    def _save_all_calibs(self):
        self._auto_save_current()
        calib_dir = os.path.join(self._main.out_dir, "epm_calibrations") if self._main.out_dir else None
        if not calib_dir:
            return
        os.makedirs(calib_dir, exist_ok=True)
        for mid, cfg in self._all_calibs.items():
            with open(os.path.join(calib_dir, f"{mid}.json"), 'w', encoding='utf-8') as f:
                json.dump(cfg, f, indent=2)
        # 自动生成十字掩膜
        n_masks = self._generate_all_masks()
        QMessageBox.information(None, "完成",
            f"已保存 {len(self._all_calibs)} 只小鼠的配置\n已生成 {n_masks} 张十字掩膜")

    def _generate_all_masks(self):
        """从标定数据生成十字掩膜，保存到 tracked/masks/，返回生成数量"""
        import cv2
        mask_dir = os.path.join(self._main.out_dir, "tracked", "masks") if self._main.out_dir else None
        if not mask_dir:
            return 0
        os.makedirs(mask_dir, exist_ok=True)

        count = 0
        for mid, cfg in self._all_calibs.items():
            mask_path = os.path.join(mask_dir, f"{mid}.png")
            # 获取图像尺寸
            calib_dir = os.path.join(self._main.out_dir, "tracked", "calib_frames")
            img_path = os.path.join(calib_dir, mid + '.png')
            if not os.path.exists(img_path):
                # 回退到背景图
                bg_dir = self._main.bg_dir if hasattr(self._main, 'bg_dir') else ""
                img_path = os.path.join(bg_dir, mid + '.png')
            if not os.path.exists(img_path):
                continue

            img = imread_cn(img_path)
            if img is None:
                continue
            h, w = img.shape[:2]

            open_arms = cfg.get('open_arms', [])
            close_arms = cfg.get('close_arms', [])
            center_rects = cfg.get('center_rects', [])
            if not center_rects and open_arms and close_arms:
                center_rects = _compute_center_rects(open_arms, close_arms)

            all_rects = open_arms + close_arms + center_rects
            mask = np.zeros((h, w), dtype=np.uint8)
            for r in all_rects:
                x1 = max(0, int(r['x1']))
                y1 = max(0, int(r['y1']))
                x2 = min(w, int(r['x2']))
                y2 = min(h, int(r['y2']))
                if x2 > x1 and y2 > y1:
                    mask[y1:y2, x1:x2] = 255

            cv2.imwrite(mask_path, mask)
            count += 1

        return count

    def _load_calibs_from_disk(self):
        calib_dir = os.path.join(self._main.out_dir, "epm_calibrations") if self._main.out_dir else None
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(glob.glob(os.path.join(calib_dir, "*.json"))):
                try:
                    with open(f, 'r', encoding='utf-8') as fp:
                        self._all_calibs[os.path.basename(f).replace('.json', '')] = json.load(fp)
                except Exception:
                    pass

    def _apply_all(self):
        self._auto_save_current()
        if self._cur_idx < 0:
            return
        cfg = self._all_calibs.get(self._epm_mice[self._cur_idx])
        if not cfg:
            return
        for mid in self._epm_mice:
            self._all_calibs[mid] = dict(cfg)
        self._save_all_calibs()
        QMessageBox.information(None, "完成", f"已应用至 {len(self._epm_mice)} 只小鼠")

    # ---- ROI 绘制 ----

    def _start_draw_open(self):
        self._drawing_mode = 'open_arm'
        self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._orig_mouse_press = self._view.mousePressEvent
        self._view.mousePressEvent = self._rect_mouse_press
        self._lbl_selected.setText("画开臂框 — 点击两点（可重复画多个）")

    def _start_draw_close(self):
        self._drawing_mode = 'close_arm'
        self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._orig_mouse_press = self._view.mousePressEvent
        self._view.mousePressEvent = self._rect_mouse_press
        self._lbl_selected.setText("画闭臂框 — 点击两点（可重复画多个）")

    def _del_last_open(self):
        if self._open_rects:
            r = self._open_rects.pop()
            self._scene.removeItem(r)
            self._update_cnt_labels()

    def _del_last_close(self):
        if self._close_rects:
            r = self._close_rects.pop()
            self._scene.removeItem(r)
            self._update_cnt_labels()

    def _rect_mouse_press(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = self._view.mapToScene(event.position().toPoint())
        self._click_points.append(pos)
        if len(self._click_points) == 2:
            p0, p1 = self._click_points[0], self._click_points[1]
            x1, x2 = sorted([p0.x(), p1.x()])
            y1, y2 = sorted([p0.y(), p1.y()])
            if self._drawing_mode == 'open_arm':
                self._draw_open_rect(x1, y1, x2, y2)
            elif self._drawing_mode == 'close_arm':
                self._draw_close_rect(x1, y1, x2, y2)
            self._click_points = []  # 重置，允许继续画下一个

    def _finish_drawing(self):
        """终止绘图模式，恢复默认鼠标行为"""
        self._drawing_mode = None
        self._click_points = []
        self._view.setCursor(Qt.ArrowCursor)
        if self._orig_mouse_press:
            self._view.mousePressEvent = self._orig_mouse_press
        self._orig_mouse_press = None
        self._lbl_selected.setText("无")

    def _draw_open_rect(self, x1, y1, x2, y2):
        r = MovableRect(x1, y1, x2, y2)
        r.set_default_pen((255, 50, 50, 180), width=1, style=Qt.DashLine)  # 红色=开臂
        r.setData(0, 'open_arm')
        self._open_rects.append(r)
        self._scene.addItem(r)
        self._update_cnt_labels()

    def _draw_close_rect(self, x1, y1, x2, y2):
        r = MovableRect(x1, y1, x2, y2)
        r.set_default_pen((50, 50, 255, 180), width=1, style=Qt.DashLine)  # 蓝色=闭臂
        r.setData(0, 'close_arm')
        self._close_rects.append(r)
        self._scene.addItem(r)
        self._update_cnt_labels()

    # ---- 比例尺 ----

    def _start_scale(self):
        self._drawing_mode = 'scale'
        self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._orig_mouse_press = self._view.mousePressEvent
        self._view.mousePressEvent = self._scale_mouse_press
        self._lbl_selected.setText("画比例尺 — 点击两点")

    def _scale_mouse_press(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = self._view.mapToScene(event.position().toPoint())
        self._click_points.append(pos)
        if len(self._click_points) == 2:
            self._scale_start = self._click_points[0]
            self._scale_end = self._click_points[1]
            self._click_points = []
            self._drawing_mode = None
            self._view.setCursor(Qt.ArrowCursor)
            if self._orig_mouse_press:
                self._view.mousePressEvent = self._orig_mouse_press
            self._orig_mouse_press = None
            self._lbl_selected.setText("无")
            QMessageBox.information(None, "提示", "比例尺已设置，点击'确认比例尺'计算")

    def _confirm_scale(self):
        if self._scale_start is None or self._scale_end is None:
            QMessageBox.warning(None, "错误", "请先画比例尺线")
            return
        try:
            cm = float(self._scale_cm_input.text().strip())
        except ValueError:
            QMessageBox.warning(None, "错误", "请输入有效的比例尺长度")
            return
        px = ((self._scale_start.x() - self._scale_end.x()) ** 2 +
              (self._scale_start.y() - self._scale_end.y()) ** 2) ** 0.5
        self._pixel2cm = cm / px if px > 0 else 1.0
        self._lbl_p2cm.setText(f"{self._pixel2cm:.4f}")

    # ---- 微调 ----

    def _on_selection_changed(self):
        sel = self._scene.selectedItems()
        if sel and isinstance(sel[0], MovableRect):
            r = sel[0]
            self._spin_updating = True
            self._spin_x1.setValue(r.x1); self._spin_y1.setValue(r.y1)
            self._spin_x2.setValue(r.x2); self._spin_y2.setValue(r.y2)
            tag = r.data(0)
            self._lbl_selected.setText("开臂矩形" if tag == 'open_arm' else "闭臂矩形")
            self._spin_updating = False
        else:
            self._lbl_selected.setText("无")

    def _on_spin_rect(self):
        if self._spin_updating:
            return
        sel = self._scene.selectedItems()
        if not sel or not isinstance(sel[0], MovableRect):
            return
        r = sel[0]
        r.set_bounds(self._spin_x1.value(), self._spin_y1.value(),
                     self._spin_x2.value(), self._spin_y2.value())

    # ==================== Tab 3: 分析 ====================

    def build_analysis_tab(self, parent):
        w = QWidget(parent)
        l = QVBoxLayout(w)

        g = QGroupBox("EPM 分析设置")
        gl = QGridLayout(g)
        gl.addWidget(QLabel("实验时长(min):"), 0, 0)
        self._analysis_total_min = QLineEdit("5")
        self._analysis_total_min.setMaximumWidth(60)
        gl.addWidget(self._analysis_total_min, 0, 1)
        gl.addWidget(QLabel("(与校准页一致)"), 0, 2)
        gl.addWidget(QLabel("标定状态:"), 1, 0)
        self._lbl_calib_status = QLabel("未标定")
        gl.addWidget(self._lbl_calib_status, 1, 1, 1, 2)
        l.addWidget(g)

        btn_h = QHBoxLayout()
        self._btn_run = QPushButton("开始分析")
        self._btn_run.setStyleSheet("background:#4CAF50;color:white;font-weight:bold;padding:10px;font-size:14px;")
        self._btn_run.clicked.connect(self._on_run_analysis)
        btn_h.addWidget(self._btn_run)
        l.addLayout(btn_h)

        self._progress = QProgressBar()
        l.addWidget(self._progress)
        self._status_lbl = QLabel("")
        l.addWidget(self._status_lbl)

        l.addStretch()
        return w

    def _on_run_analysis(self):
        if not self._main.out_dir:
            QMessageBox.warning(None, "错误", "请先设置输出目录")
            return
        csv_dir = self._main.csv_dir if hasattr(self._main, 'csv_dir') else ""
        bg_dir = self._main.bg_dir if hasattr(self._main, 'bg_dir') else ""
        save_dir = os.path.join(self._main.out_dir, "analyzed")
        if not csv_dir or not os.path.isdir(csv_dir):
            QMessageBox.warning(None, "错误", "跟踪数据目录不存在")
            return

        # 确保标定已加载
        if not self._all_calibs:
            self._load_calibs_from_disk()

        self._lbl_calib_status.setText(f"已标定: {len(self._all_calibs)} 只")

        try:
            total_min = float(self._analysis_total_min.text().strip())
        except ValueError:
            total_min = 5

        self._worker = EPMAnalysisWorker(csv_dir, bg_dir, save_dir,
                                         self._all_calibs, total_min)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_analysis_done)
        self._btn_run.setEnabled(False)
        self._worker.start()

    def _on_progress(self, cur, total, msg):
        self._progress.setMaximum(total)
        self._progress.setValue(cur)
        self._status_lbl.setText(msg)

    def _on_analysis_done(self, results, combined):
        self._btn_run.setEnabled(True)
        self._progress.setValue(self._progress.maximum())
        errors = [r for r in results if 'error' in r]
        good = [r for r in results if 'error' not in r]
        if not good:
            self._status_lbl.setText(f"全部失败! {len(errors)} 只小鼠出错")
            QMessageBox.warning(None, "分析失败", f"EPM分析全部失败!\n{len(errors)} 只小鼠出错")
            return
        self._status_lbl.setText(f"完成! {len(good)} 只小鼠。indicator.csv 已保存到 analyzed/")
        # 部分失败提示
        if errors:
            QMessageBox.warning(None, "部分失败",
                                f"{len(errors)} 只小鼠分析失败:\n" +
                                "\n".join(f"  {r.get('file','?')}: {r['error']}" for r in errors[:5]))

    def run_analysis(self, csv_dir, bg_dir, save_dir, calib_map=None, total_min=5):
        """同步 API（供外部直接调用）"""
        calib_map = calib_map or self._all_calibs
        if not calib_map:
            self._load_calibs_from_disk()
            calib_map = self._all_calibs
        os.makedirs(save_dir, exist_ok=True)
        csv_files = sorted(glob.glob(os.path.join(csv_dir, "**", "*.csv"), recursive=True))
        results = []
        for csv_path in csv_files:
            name = os.path.basename(csv_path).replace('.csv', '')
            bg_path = find_file_recursive(bg_dir, name + '.png')
            if not bg_path:
                bg_path = find_file_recursive(bg_dir, name.replace('_OF', '') + '.png')
            roi = calib_map.get(name, {})
            r = analyze_one_mouse_epm(csv_path, bg_path, save_dir, total_min, roi)
            results.append(r)
        combine_epm_results(save_dir, meta_csv=os.path.join(os.path.dirname(save_dir), "mice_metadata.csv"))
        return results
