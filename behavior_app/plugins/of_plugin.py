# -*- coding: utf-8 -*-
"""Open Field 旷场分析插件 — ROI配置 + 分析 + 绘图"""

import os, json, glob
import cv2
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter

from PySide6.QtCore import Qt, QRectF, Signal, QThread
from PySide6.QtGui import QPen, QColor, QBrush, QPixmap, QImage, QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QPushButton, QLabel, QLineEdit, QProgressBar, QFileDialog, QMessageBox,
    QGraphicsView, QGraphicsScene, QGraphicsRectItem, QGraphicsPixmapItem,
    QDoubleSpinBox,
)
from behavior_app.core.file_utils import imread_cn, imwrite_cn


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


# ==================== 分析核心 ====================

def analyze_one_mouse_of(csv_path, bg_path, save_dir, total_min=10, arena_width_cm=40.0, roi_config=None):
    """分析一只小鼠的旷场数据

    roi_config: 可选，包含 arena: {x1,y1,x2,y2} 和 pixel2cm 的标定配置
    """
    name = os.path.basename(csv_path).replace('.csv', '')
    df = pd.read_csv(csv_path, index_col=0)

    # 1. arena 边界：优先标定，回退轨迹分位
    if roi_config and roi_config.get('arena'):
        a = roi_config['arena']
        x1, y1, x2, y2 = a['x1'], a['y1'], a['x2'], a['y2']
        p2cm = roi_config.get('pixel2cm', arena_width_cm / (x2-x1) if (x2-x1) > 0 else 1.0)
    else:
        x1, x2 = np.percentile(df['X'], [1, 99])
        y1, y2 = np.percentile(df['Y'], [1, 99])
        p2cm = arena_width_cm / (x2 - x1) if (x2 - x1) > 0 else 1.0

    # 2. center = 内50%矩形 (inner 50% rectangle)
    margin_x = (x2 - x1) * 0.25
    margin_y = (y2 - y1) * 0.25
    cx1, cx2 = x1 + margin_x, x2 - margin_x
    cy1, cy2 = y1 + margin_y, y2 - margin_y

    s1, s2 = x2 - x1, y2 - y1

    # 3. 标记 center / periphery (point-in-rectangle)
    labels = []
    for _, row in df.iterrows():
        px, py = row['X'], row['Y']
        if cx1 <= px <= cx2 and cy1 <= py <= cy2:
            labels.append('center')
        else:
            labels.append('periphery')
    df['location'] = labels

    # 4. 距离与速度
    xs, ys = df['X'].values, df['Y'].values
    pdist = np.sqrt(np.diff(xs, prepend=xs[0])**2 + np.diff(ys, prepend=ys[0])**2)
    freq = len(df) / (total_min * 60)
    adist = pdist * p2cm
    vel = adist * freq
    df['actual_dist'] = adist
    df['velocity'] = vel

    dv = df.iloc[1:]  # 去掉第一帧

    # 5. 按区域分组统计
    s1g = dv.groupby('location')['velocity'].mean()
    s2g = dv.groupby('location')['actual_dist'].sum()
    s3g = dv.groupby('location').size() / freq
    s3g.name = 'time'
    s4g = dv[dv['velocity'] == 0].groupby('location').size() / freq
    s4g.name = 'immobility_time'
    df_sep = pd.concat([s1g, s2g, s3g, s4g], axis=1)
    df_sep['file'] = name
    df_sep.to_csv(os.path.join(save_dir, f'{name}_sep.csv'))

    # 6. 提取结果字段
    center_time = df_sep.loc['center', 'time'] if 'center' in df_sep.index else 0.0
    periphery_time = df_sep.loc['periphery', 'time'] if 'periphery' in df_sep.index else 0.0
    center_dist = df_sep.loc['center', 'actual_dist'] if 'center' in df_sep.index else 0.0
    center_entries = int(np.sum((dv['location'].values[:-1] == 'periphery') &
                                 (dv['location'].values[1:] == 'center')))

    result = {
        'file': name,
        'total_dist': dv['actual_dist'].sum(),
        'velocity': dv['velocity'].mean(),
        'velocity_mov': dv.loc[dv.velocity != 0, 'velocity'].mean() if (dv.velocity != 0).any() else 0.0,
        'immobility_time': (dv['velocity'] == 0).sum() / freq,
        'center_time': center_time,
        'periphery_time': periphery_time,
        'center_dist': center_dist,
        'center_entries': center_entries,
    }
    pd.DataFrame([result]).to_csv(os.path.join(save_dir, f'{name}_all.csv'), index=False)

    # 7. 绘制轨迹图 + 热力图
    if bg_path and os.path.exists(bg_path):
        try:
            _draw_of_route(df, xs, ys, name, bg_path, save_dir, x1, y1, x2, y2, cx1, cy1, cx2, cy2)
            _draw_of_heatmap(df, name, bg_path, save_dir, x1, y1, x2, y2, cx1, cy1, cx2, cy2)
        except Exception as e:
            print(f"  [!] 绘图失败 {name}: {e}")

    return result


def _draw_of_route(df, xs, ys, name, bg_path, save_dir, x1, y1, x2, y2, cx1, cy1, cx2, cy2):
    """绘制旷场轨迹图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]
    overlay = bg_img.copy()

    # arena 外框（灰色虚线）
    arena_pts = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], np.int32).reshape((-1, 1, 2))
    cv2.polylines(overlay, [arena_pts], True, (128, 128, 128), 1, cv2.LINE_AA)

    # center 框（黄色实线）
    center_pts = np.array([[cx1, cy1], [cx2, cy1], [cx2, cy2], [cx1, cy2]], np.int32).reshape((-1, 1, 2))
    cv2.polylines(overlay, [center_pts], True, (255, 255, 0), 2, cv2.LINE_AA)

    # 轨迹线（降采样）
    step = max(1, len(df) // 8000)
    ld = df['location'].values[::step]
    xs_s = xs[::step].astype(np.int32)
    ys_s = ys[::step].astype(np.int32)

    for i in range(1, len(xs_s)):
        color = (200, 50, 200) if ld[i] == 'center' else (50, 50, 255)
        cv2.line(overlay, (xs_s[i-1], ys_s[i-1]), (xs_s[i], ys_s[i]), color, 1)

    cv2.putText(overlay, name, (20, 50), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)
    overlay_2x = cv2.resize(overlay, (w*2, h*2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(save_dir, f'{name}_route.png'), overlay_2x)


def _draw_of_heatmap(df, name, bg_path, save_dir, x1, y1, x2, y2, cx1, cy1, cx2, cy2):
    """绘制旷场热力图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]

    heat, _, _ = np.histogram2d(df['X'].values, df['Y'].values, bins=200,
                                 range=[[0, w], [0, h]])
    heat = gaussian_filter(heat, sigma=5)
    heat_norm = (heat / (heat.max() + 1e-8) * 255).astype(np.uint8)
    heat_color = cv2.applyColorMap(heat_norm, cv2.COLORMAP_JET)
    heat_color = cv2.resize(heat_color, (w, h))
    heat_blend = cv2.addWeighted(bg_img, 0.5, heat_color, 0.5, 0)

    # center 框
    center_pts = np.array([[cx1, cy1], [cx2, cy1], [cx2, cy2], [cx1, cy2]], np.int32).reshape((-1, 1, 2))
    cv2.polylines(heat_blend, [center_pts], True, (255, 255, 255), 2, cv2.LINE_AA)

    cv2.putText(heat_blend, name + ' heatmap', (20, 50), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)
    heat_2x = cv2.resize(heat_blend, (w*2, h*2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(save_dir, f'{name}_heatmap.png'), heat_2x)


def combine_of_results(analyzed_dir, meta_csv=None):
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
    # 提取 mouse_id 并放在第一列
    if 'file' in combined.columns:
        combined['mouse_id'] = combined['file'].str.replace('_OF', '')
        combined = combined.drop(columns=['file'])
    # mouse_id 放到第一列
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

class OFAnalysisWorker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(list, object)

    def __init__(self, csv_dir, bg_dir, save_dir, calib_map=None, total_min=10, arena_width_cm=40.0):
        super().__init__()
        self.csv_dir = csv_dir
        self.bg_dir = bg_dir
        self.save_dir = save_dir
        self.calib_map = calib_map or {}
        self.total_min = total_min
        self.arena_width_cm = arena_width_cm

    def run(self):
        os.makedirs(self.save_dir, exist_ok=True)
        csv_files = sorted(glob.glob(os.path.join(self.csv_dir, "**", "*.csv"), recursive=True))
        total = len(csv_files)
        results = []

        for i, csv_path in enumerate(csv_files):
            name = os.path.basename(csv_path).replace('.csv', '')
            from behavior_app.core.file_utils import find_file_recursive
            bg_path = find_file_recursive(self.bg_dir, name + '.png')
            if not bg_path:
                bg_path = find_file_recursive(self.bg_dir, name.replace('_OF', '') + '.png')

            # 查找标定
            mouse_id = name.replace('_OF', '')
            roi = self.calib_map.get(mouse_id, self.calib_map.get(name, {}))
            if not roi and len(self.calib_map) > 0:
                self.progress.emit(i + 1, total, f"跳过(无标定): {name}")
                continue

            try:
                r = analyze_one_mouse_of(csv_path, bg_path, self.save_dir,
                                         self.total_min, self.arena_width_cm, roi)
                results.append(r)
            except Exception as e:
                results.append({'file': name, 'error': str(e)})

            self.progress.emit(i + 1, total, f"分析: {name}")

        combined = combine_of_results(self.save_dir, meta_csv=os.path.join(os.path.dirname(self.save_dir), "mice_metadata.csv"))
        self.progress.emit(total, total, f"分析完成! {len(results)} 只小鼠")
        self.finished.emit(results, combined)


# ==================== 插件类 ====================

class OFPlugin:
    name = "旷场 (Open Field)"

    def __init__(self, main_window):
        self._main = main_window
        self._roi_config = {}      # 兼容旧代码
        self._all_calibs = {}       # {mouse_id: {arena, pixel2cm}}
        self._of_mice = []          # 只含 _OF 后缀的小鼠
        self._cur_idx = -1
        self._bg_path = None
        self._bg_pixmap = None
        self._scene = None
        self._view = None
        self._arena_rect = None
        self._pixel2cm = None
        self._scale_start = None
        self._scale_end = None
        self._drawing_mode = None
        self._click_points = []

    def _init_from_main(self):
        """Tab1 处理完成后调用，准备小鼠列表"""
        self._init_of_mice()

    def _init_of_mice(self):
        """从 bg_dir 收集所有 _OF 背景图"""
        self._of_mice = []
        bg = self._main.bg_dir if hasattr(self._main, 'bg_dir') and self._main.bg_dir else None
        if bg and os.path.isdir(bg):
            for f in sorted(glob.glob(os.path.join(bg, "*_OF.png"))):
                self._of_mice.append(os.path.basename(f).replace('.png', ''))
        if not self._of_mice:
            return
        self._cur_idx = 0
        self._load_calibs_from_disk()
        self._nav_to(0)

    def is_ready(self):
        return len(self._all_calibs) > 0

    def _get_roi_config(self):
        """返回当前小鼠的 ROI 配置（兼容旧接口）"""
        self._sync_rect()
        self._auto_save_current()
        mouse = self._of_mice[self._cur_idx] if self._cur_idx >= 0 and self._of_mice else "unknown"
        return self._all_calibs.get(mouse, {})

    def _sync_rect(self):
        if self._arena_rect:
            # x1/y1/x2/y2 由 itemChange 和 mouseMove 自动同步
            pass

    # ==================== Tab 2: ROI/Arena 逐只配置 ====================

    def build_roi_config_tab(self, parent):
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
        self._btn_auto = QPushButton("自动检测旷场")
        self._btn_auto.setStyleSheet("background:#FF9800;color:white;")
        self._btn_auto.clicked.connect(self._auto_detect_arena)
        op_h.addWidget(self._btn_auto)
        self._btn_auto_all = QPushButton("全部自动检测")
        self._btn_auto_all.clicked.connect(self._auto_detect_all)
        op_h.addWidget(self._btn_auto_all)
        self._btn_draw_arena = QPushButton("画旷场矩形")
        self._btn_draw_arena.clicked.connect(self._start_draw_arena)
        op_h.addWidget(self._btn_draw_arena)
        self._btn_scale = QPushButton("画比例尺线")
        self._btn_scale.clicked.connect(self._start_scale)
        op_h.addWidget(self._btn_scale)
        self._btn_confirm_scale = QPushButton("确认比例尺")
        self._btn_confirm_scale.clicked.connect(self._confirm_scale)
        op_h.addWidget(self._btn_confirm_scale)
        op_h.addWidget(QLabel(" p/cm:"))
        self._lbl_p2cm = QLabel("未设置")
        op_h.addWidget(self._lbl_p2cm)
        l.addLayout(op_h)

        # Arena宽度
        h1 = QHBoxLayout()
        h1.addWidget(QLabel("旷场宽度(cm):"))
        self._arena_cm_input = QLineEdit("40")
        self._arena_cm_input.setMaximumWidth(60)
        h1.addWidget(self._arena_cm_input)
        h1.addStretch()
        l.addLayout(h1)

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
        self._spin_ax1 = QDoubleSpinBox(); self._spin_ax1.setRange(0, 9999); self._spin_ax1.setDecimals(1)
        self._spin_ay1 = QDoubleSpinBox(); self._spin_ay1.setRange(0, 9999); self._spin_ay1.setDecimals(1)
        self._spin_ax2 = QDoubleSpinBox(); self._spin_ax2.setRange(0, 9999); self._spin_ax2.setDecimals(1)
        self._spin_ay2 = QDoubleSpinBox(); self._spin_ay2.setRange(0, 9999); self._spin_ay2.setDecimals(1)
        fine_l.addWidget(QLabel("X1:"), 1, 0); fine_l.addWidget(self._spin_ax1, 1, 1)
        fine_l.addWidget(QLabel("Y1:"), 1, 2); fine_l.addWidget(self._spin_ay1, 1, 3)
        fine_l.addWidget(QLabel("X2:"), 1, 4); fine_l.addWidget(self._spin_ax2, 1, 5)
        fine_l.addWidget(QLabel("Y2:"), 1, 6); fine_l.addWidget(self._spin_ay2, 1, 7)
        self._spin_ax1.valueChanged.connect(self._on_spin_arena)
        self._spin_ay1.valueChanged.connect(self._on_spin_arena)
        self._spin_ax2.valueChanged.connect(self._on_spin_arena)
        self._spin_ay2.valueChanged.connect(self._on_spin_arena)
        fine_l.addWidget(QLabel("拖拽=移动 | 拖四角=缩放 | 方向键=微移"), 2, 0, 1, 8)
        l.addWidget(fine_g)
        self._spin_updating = False

        # 底部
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

        return w, self._get_roi_config

    # ---- 导航 ----
    def _nav_to(self, idx):
        if idx < 0 or idx >= len(self._of_mice):
            return
        self._auto_save_current()
        self._cur_idx = idx
        mouse = self._of_mice[idx]
        self._lbl_mouse.setText(f"{mouse}  ({idx+1}/{len(self._of_mice)})")
        bg_dir = self._main.bg_dir if hasattr(self._main, 'bg_dir') else ""
        from behavior_app.core.file_utils import find_file_recursive
        bg_path = find_file_recursive(bg_dir, mouse + '.png') if bg_dir else None
        if bg_path and os.path.exists(bg_path):
            img = QImage(bg_path)
            if not img.isNull():
                self._scene.clear()
                self._arena_rect = None
                self._bg_pixmap = QPixmap.fromImage(img)
                self._scene.addPixmap(self._bg_pixmap)
                self._view.setSceneRect(self._bg_pixmap.rect())
        calib = self._all_calibs.get(mouse, {})
        if calib.get('arena'):
            a = calib['arena']
            self._draw_arena_rect(a['x1'], a['y1'], a['x2'], a['y2'])
        if calib.get('pixel2cm'):
            self._pixel2cm = calib['pixel2cm']
            self._lbl_p2cm.setText(f"{self._pixel2cm:.4f}")

    def _nav_prev(self):
        self._nav_to(max(0, self._cur_idx - 1))

    def _nav_next(self):
        self._nav_to(min(len(self._of_mice) - 1, self._cur_idx + 1))

    def _auto_save_current(self):
        """自动保存当前小鼠arena到内存"""
        self._sync_rect()
        if self._cur_idx < 0 or not self._arena_rect:
            return
        mouse = self._of_mice[self._cur_idx]
        cfg = {
            'arena': {'x1': self._arena_rect.x1, 'y1': self._arena_rect.y1,
                      'x2': self._arena_rect.x2, 'y2': self._arena_rect.y2},
            'pixel2cm': self._pixel2cm or 1.0,
        }
        self._all_calibs[mouse] = cfg

    def _save_all_calibs(self):
        self._auto_save_current()
        calib_dir = os.path.join(self._main.out_dir, "of_calibrations") if self._main.out_dir else None
        if not calib_dir:
            return
        os.makedirs(calib_dir, exist_ok=True)
        for mid, cfg in self._all_calibs.items():
            with open(os.path.join(calib_dir, f"{mid}.json"), 'w') as f:
                json.dump(cfg, f, indent=2)
        QMessageBox.information(None, "完成", f"已保存 {len(self._all_calibs)} 只小鼠的配置")

    def _load_calibs_from_disk(self):
        calib_dir = os.path.join(self._main.out_dir, "of_calibrations") if self._main.out_dir else None
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(glob.glob(os.path.join(calib_dir, "*.json"))):
                try:
                    with open(f, 'r') as fp:
                        self._all_calibs[os.path.basename(f).replace('.json', '')] = json.load(fp)
                except Exception:
                    pass

    def _apply_all(self):
        self._auto_save_current()
        if self._cur_idx < 0:
            return
        cfg = self._all_calibs.get(self._of_mice[self._cur_idx])
        if not cfg:
            return
        for mid in self._of_mice:
            self._all_calibs[mid] = dict(cfg)
        self._save_all_calibs()
        QMessageBox.information(None, "完成", f"已应用至 {len(self._of_mice)} 只小鼠")

    def _auto_detect_all(self):
        for mouse in self._of_mice:
            self._nav_to(self._of_mice.index(mouse))
            self._auto_detect_arena()
        self._save_all_calibs()
        QMessageBox.information(None, "完成", f"全部自动检测完成: {len(self._of_mice)} 只")

    # ---- 原有方法 ----
    def _load_background(self):
        p, _ = QFileDialog.getOpenFileName(None, "选择背景图", "", "Images (*.png *.jpg *.bmp)")
        if not p:
            return
        self._bg_path = p
        img = QImage(p)
        if img.isNull():
            QMessageBox.warning(None, "错误", "无法加载图片")
            return
        self._scene.clear()
        self._arena_rect = None
        self._bg_pixmap = QPixmap.fromImage(img)
        self._scene.addPixmap(self._bg_pixmap)
        self._view.setSceneRect(self._bg_pixmap.rect())

    def _start_scale(self):
        self._drawing_mode = 'scale'
        self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._view.mousePressEvent = self._scale_mouse_press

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
            self._view.mousePressEvent = None
            QMessageBox.information(None, "提示", "比例尺已设置，点击'确认比例尺'计算")

    def _confirm_scale(self):
        if self._scale_start is None or self._scale_end is None:
            QMessageBox.warning(None, "错误", "请先画比例尺线")
            return
        try:
            cm = float(self._arena_cm_input.text().strip())
        except ValueError:
            QMessageBox.warning(None, "错误", "请输入有效的比例尺长度")
            return
        px = ((self._scale_start.x() - self._scale_end.x())**2 +
              (self._scale_start.y() - self._scale_end.y())**2)**0.5
        self._pixel2cm = cm / px if px > 0 else 1.0
        self._lbl_p2cm.setText(f"{self._pixel2cm:.4f}")

    def _start_draw_arena(self):
        self._drawing_mode = 'arena'
        self._click_points = []
        self._view.setCursor(Qt.CrossCursor)
        self._view.mousePressEvent = self._arena_mouse_press

    def _arena_mouse_press(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = self._view.mapToScene(event.position().toPoint())
        self._click_points.append(pos)
        if len(self._click_points) == 2:
            p0 = self._click_points[0]
            p1 = self._click_points[1]
            x1, x2 = sorted([p0.x(), p1.x()])
            y1, y2 = sorted([p0.y(), p1.y()])
            self._draw_arena_rect(x1, y1, x2, y2)
            self._click_points = []
            self._drawing_mode = None
            self._view.setCursor(Qt.ArrowCursor)
            self._view.mousePressEvent = None

    def _draw_arena_rect(self, x1, y1, x2, y2):
        if self._arena_rect:
            self._scene.removeItem(self._arena_rect)
        self._arena_rect = MovableRect(x1, y1, x2, y2)
        self._arena_rect.setData(0, 'arena')
        self._scene.addItem(self._arena_rect)

    def _on_selection_changed(self):
        sel = self._scene.selectedItems()
        if sel and isinstance(sel[0], MovableRect):
            r = sel[0]
            self._spin_updating = True
            self._spin_ax1.setValue(r.x1); self._spin_ay1.setValue(r.y1)
            self._spin_ax2.setValue(r.x2); self._spin_ay2.setValue(r.y2)
            self._lbl_selected.setText("Arena 矩形")
            self._spin_updating = False
        else:
            self._lbl_selected.setText("无")

    def _on_spin_arena(self):
        if self._spin_updating or not self._arena_rect:
            return
        x1 = self._spin_ax1.value(); y1 = self._spin_ay1.value()
        x2 = self._spin_ax2.value(); y2 = self._spin_ay2.value()
        self._arena_rect.set_bounds(x1, y1, x2, y2)

    def _auto_detect_arena(self):
        """从轨迹CSV自动检测arena边界"""
        if self._cur_idx < 0 or not self._of_mice:
            QMessageBox.warning(None, "错误", "请先在Tab1完成处理")
            return

        csv_dir = self._main.csv_dir if hasattr(self._main, 'csv_dir') else ""
        if not csv_dir or not os.path.isdir(csv_dir):
            QMessageBox.warning(None, "错误", "未找到CSV目录")
            return

        mouse = self._of_mice[self._cur_idx]
        csv_path = os.path.join(csv_dir, mouse + '.csv')
        if not os.path.exists(csv_path):
            base_id = mouse.replace('_OF', '')
            for f in glob.glob(os.path.join(csv_dir, base_id + '*.csv')):
                csv_path = f; break
        if not os.path.exists(csv_path):
            QMessageBox.warning(None, "错误", f"未找到CSV: {mouse}")
            return

        try:
            df = pd.read_csv(csv_path)
            xs = df['X'].dropna().values
            ys = df['Y'].dropna().values
        except Exception as e:
            QMessageBox.warning(None, "错误", f"读取CSV失败: {e}")
            return

        ax1, ax2 = np.percentile(xs, [1, 99])
        ay1, ay2 = np.percentile(ys, [1, 99])

        # 略外扩
        mx = (ax2 - ax1) * 0.02
        my = (ay2 - ay1) * 0.02
        ax1 -= mx
        ax2 += mx
        ay1 -= my
        ay2 += my

        try:
            cm = float(self._arena_cm_input.text().strip() or "40")
        except ValueError:
            cm = 40.0

        self._draw_arena_rect(ax1, ay1, ax2, ay2)
        self._pixel2cm = cm / (ax2 - ax1) if (ax2 - ax1) > 0 else 1.0
        self._lbl_p2cm.setText(f"{self._pixel2cm:.4f}")

    def _save_config(self):
        cfg = self._get_roi_config()
        if not cfg:
            QMessageBox.warning(None, "错误", "没有可保存的配置")
            return
        p, _ = QFileDialog.getSaveFileName(None, "保存ROI配置", "", "JSON (*.json)")
        if p:
            with open(p, 'w') as f:
                json.dump(cfg, f, indent=2)

    def _load_config(self):
        p, _ = QFileDialog.getOpenFileName(None, "加载ROI配置", "", "JSON (*.json)")
        if not p:
            return
        with open(p, 'r') as f:
            cfg = json.load(f)

        # 加载背景图（从配置路径推导或手动加载）
        arena = cfg.get('arena', {})
        if arena:
            ax1 = arena['x1']; ay1 = arena['y1']
            ax2 = arena['x2']; ay2 = arena['y2']
            self._draw_arena_rect(ax1, ay1, ax2, ay2)
        if cfg.get('pixel2cm'):
            self._pixel2cm = cfg['pixel2cm']
            self._lbl_p2cm.setText(f"{self._pixel2cm:.4f}")

    # ==================== Tab 3: 分析 ====================

    def build_analysis_tab(self, parent):
        w = QWidget(parent)
        l = QVBoxLayout(w)

        g = QGroupBox("分析参数")
        gg = QGridLayout(g)
        gg.addWidget(QLabel("实验时长(分钟):"), 0, 0)
        self._t3_time = QLineEdit("10")
        self._t3_time.setMaximumWidth(80)
        gg.addWidget(self._t3_time, 0, 1)
        gg.addWidget(QLabel("旷场宽度(cm):"), 1, 0)
        self._t3_width = QLineEdit("40")
        self._t3_width.setMaximumWidth(80)
        gg.addWidget(self._t3_width, 1, 1)
        gg.addWidget(QLabel("当前ROI配置:"), 2, 0)
        self._lbl_roi_status = QLabel("未配置")
        gg.addWidget(self._lbl_roi_status, 2, 1)
        l.addWidget(g)

        self._btn_analyze = QPushButton("运行旷场分析")
        self._btn_analyze.setFont(QFont("Microsoft YaHei", 12))
        self._btn_analyze.setStyleSheet("background:#4CAF50;color:white;padding:10px")
        self._btn_analyze.clicked.connect(self._run_analysis)
        l.addWidget(self._btn_analyze)

        self._pbar = QProgressBar()
        self._pbar.setVisible(False)
        l.addWidget(self._pbar)
        self._lbl_status = QLabel("")
        l.addWidget(self._lbl_status)
        l.addStretch()

        return w

    def _run_analysis(self):
        csv_dir = self._main.csv_dir if hasattr(self._main, 'csv_dir') else ""
        bg_dir = self._main.bg_dir if hasattr(self._main, 'bg_dir') else ""
        save_dir = self._main.analyzed_dir if hasattr(self._main, 'analyzed_dir') else ""

        if not csv_dir or not os.path.isdir(csv_dir):
            QMessageBox.warning(None, "错误", "请先在Tab1完成视频处理或加载已有数据")
            return

        try:
            tmin = int(self._t3_time.text().strip())
        except ValueError:
            tmin = 10
        try:
            aw = float(self._t3_width.text().strip())
        except ValueError:
            aw = 40.0

        self._btn_analyze.setEnabled(False)
        self._pbar.setVisible(True)
        self._pbar.setValue(0)

        # 加载逐只标定
        calib_map = {}
        calib_dir = os.path.join(self._main.out_dir, "of_calibrations") if self._main.out_dir else None
        if calib_dir and os.path.isdir(calib_dir):
            for f in sorted(glob.glob(os.path.join(calib_dir, "*.json"))):
                try:
                    with open(f, 'r') as fp:
                        calib_map[os.path.basename(f).replace('.json', '')] = json.load(fp)
                except Exception:
                    pass

        self._lbl_roi_status.setText(f"已加载 {len(calib_map)} 只小鼠的标定")

        self._worker = OFAnalysisWorker(csv_dir, bg_dir, save_dir, calib_map, tmin, aw)
        self._worker.progress.connect(lambda c, t, s: self._on_progress(c, t, s))
        self._worker.finished.connect(self._on_done)
        self._worker.start()

    def _on_progress(self, c, t, s):
        self._pbar.setMaximum(t)
        self._pbar.setValue(c)
        self._lbl_status.setText(s)

    def _on_done(self, results, combined):
        self._btn_analyze.setEnabled(True)
        errors = [r for r in results if 'error' in r]
        good = [r for r in results if 'error' not in r]
        if not good:
            QMessageBox.warning(None, "分析失败", f"旷场分析全部失败!\n{len(errors)} 只小鼠出错")
            return
        msg = f"分析完成! {len(good)} 只小鼠"
        if combined is not None:
            msg += f"\n合并结果: {len(combined)} 行"
        if errors:
            msg += f"\n{len(errors)} 只失败"
        QMessageBox.information(None, "完成", msg)

    def run_analysis(self, csv_dir, bg_dir, save_dir, calib_map, total_min, arena_width_cm=None):
        """同步执行分析，返回 (results_list, combined_df)"""
        os.makedirs(save_dir, exist_ok=True)
        csv_files = sorted(glob.glob(os.path.join(csv_dir, "**", "*.csv"), recursive=True))
        calib_map = calib_map or {}
        results = []

        for csv_path in csv_files:
            name = os.path.basename(csv_path).replace('.csv', '')
            from behavior_app.core.file_utils import find_file_recursive
            bg_path = find_file_recursive(bg_dir, name + '.png')
            if not bg_path:
                bg_path = find_file_recursive(bg_dir, name.replace('_OF', '') + '.png')
            mouse_id = name.replace('_OF', '')
            roi = calib_map.get(mouse_id, calib_map.get(name, {}))
            try:
                r = analyze_one_mouse_of(csv_path, bg_path, save_dir, total_min, arena_width_cm or 40.0, roi)
                results.append(r)
            except Exception as e:
                results.append({'file': name, 'error': str(e)})

        combined = combine_of_results(save_dir, meta_csv=os.path.join(os.path.dirname(save_dir), "mice_metadata.csv"))
        return results, combined
