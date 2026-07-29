# -*- coding: utf-8 -*-
"""可视化 — 轨迹图/热力图生成"""
import os
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter
from backend.app.pipeline.file_utils import imread_cn, imwrite_cn


def draw_route(df, name, bg_path, save_dir, paradigm, roi_config=None):
    """根据范式类型绘制轨迹图"""
    if paradigm == "OF":
        _draw_of_route(df, name, bg_path, save_dir, roi_config)
    elif paradigm == "NOR":
        _draw_nor_route(df, name, bg_path, save_dir, roi_config)
    elif paradigm == "EPM":
        _draw_epm_route(df, name, bg_path, save_dir, roi_config)
    # 3CT 暂无绘图


def draw_heatmap(df, name, bg_path, save_dir, paradigm, roi_config=None):
    """根据范式类型绘制热力图"""
    if paradigm == "OF":
        _draw_of_heatmap(df, name, bg_path, save_dir, roi_config)
    elif paradigm == "NOR":
        _draw_nor_heatmap(df, name, bg_path, save_dir, roi_config)
    elif paradigm == "EPM":
        _draw_epm_heatmap(df, name, bg_path, save_dir, roi_config)
    # 3CT 暂无绘图


# ==================== OF 绘图函数 ====================

def _draw_of_route(df, name, bg_path, save_dir, roi_config):
    """绘制旷场轨迹图

    roi_config: dict with keys x1, y1, x2, y2, cx1, cy1, cx2, cy2
    """
    x1, y1, x2, y2 = roi_config['x1'], roi_config['y1'], roi_config['x2'], roi_config['y2']
    cx1, cy1, cx2, cy2 = roi_config['cx1'], roi_config['cy1'], roi_config['cx2'], roi_config['cy2']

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
    xs = df['X'].values
    ys = df['Y'].values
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


def _draw_of_heatmap(df, name, bg_path, save_dir, roi_config):
    """绘制旷场热力图

    roi_config: dict with keys x1, y1, x2, y2, cx1, cy1, cx2, cy2
    """
    x1, y1, x2, y2 = roi_config['x1'], roi_config['y1'], roi_config['x2'], roi_config['y2']
    cx1, cy1, cx2, cy2 = roi_config['cx1'], roi_config['cy1'], roi_config['cx2'], roi_config['cy2']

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


# ==================== NOR 绘图函数 ====================

def _draw_nor_route(df, name, bg_path, save_dir, roi_config):
    """绘制 NOR 轨迹图

    roi_config: dict with keys roi_old, roi_new (each a dict with cx, cy, r, inner_r)
    """
    roi_old = roi_config['roi_old']
    roi_new = roi_config['roi_new']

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
    xs = df['X'].values
    ys = df['Y'].values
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


def _draw_nor_heatmap(df, name, bg_path, save_dir, roi_config):
    """绘制 NOR 热力图

    roi_config: dict with keys roi_old, roi_new
    """
    roi_old = roi_config['roi_old']
    roi_new = roi_config['roi_new']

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


# ==================== EPM 绘图函数 ====================

def _draw_epm_route(df, name, bg_path, save_dir, roi_config):
    """绘制 EPM 轨迹图

    roi_config: dict with keys open_polys, close_polys, x1, y1, x2, y2
    """
    open_polys = roi_config['open_polys']
    close_polys = roi_config['close_polys']
    x1 = roi_config.get('x1')
    y1 = roi_config.get('y1')
    x2 = roi_config.get('x2')
    y2 = roi_config.get('y2')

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


def _draw_epm_heatmap(df, name, bg_path, save_dir, roi_config):
    """绘制 EPM 热力图

    roi_config: dict with keys open_polys, close_polys, x1, y1, x2, y2
    """
    open_polys = roi_config['open_polys']
    close_polys = roi_config['close_polys']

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
