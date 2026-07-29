# -*- coding: utf-8 -*-
"""三箱社交实验 (Three-Chamber Social Test) 分析插件"""

import os, glob
import cv2
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter

from PySide6.QtCore import QThread, Signal
from behavior_app.core.file_utils import imread_cn, imwrite_cn, find_file_recursive


# ==================== 腔室/交互区分类 ====================

def _classify_chamber(px, py, left_rect, right_rect):
    """判断点 (px, py) 位于哪个腔室
    返回: 'left' | 'center' | 'right' | 'outside'
    """
    in_left = (left_rect['x1'] <= px <= left_rect['x2'] and
               left_rect['y1'] <= py <= left_rect['y2'])
    in_right = (right_rect['x1'] <= px <= right_rect['x2'] and
                right_rect['y1'] <= py <= right_rect['y2'])
    if in_left:
        return 'left'
    if in_right:
        return 'right'
    # 中心腔室 = 左右腔室在x方向的间隙，Y范围取交集
    cx1 = min(left_rect['x2'], right_rect['x2'])
    cx2 = max(left_rect['x1'], right_rect['x1'])
    if cx1 < cx2:
        cy1 = max(left_rect['y1'], right_rect['y1'])
        cy2 = min(left_rect['y2'], right_rect['y2'])
        if cx1 <= px <= cx2 and cy1 <= py <= cy2:
            return 'center'
    return 'outside'


def _classify_interaction_zone(px, py, left_zone, right_zone):
    """判断点是否在交互区（网杯附近矩形）内
    返回: 'left_zone' | 'right_zone' | 'none'
    """
    if left_zone:
        lz = left_zone
        if lz['x1'] <= px <= lz['x2'] and lz['y1'] <= py <= lz['y2']:
            return 'left_zone'
    if right_zone:
        rz = right_zone
        if rz['x1'] <= px <= rz['x2'] and rz['y1'] <= py <= rz['y2']:
            return 'right_zone'
    return 'none'


# ==================== 单阶段指标计算 ====================

def _compute_phase_metrics(df, phase_name, social_side, left_rect, right_rect,
                            left_zone, right_zone, freq, p2cm):
    """计算单个 phase 的全量指标

    参数:
        df: 追踪数据 (含 X, Y 列)
        phase_name: 'phase1' | 'phase2' | 'phase3'
        social_side: 'left' | 'right' (Phase2社交侧)
        left_rect, right_rect: 左右腔室矩形
        left_zone, right_zone: 左右交互区矩形
        freq: 采样频率 (Hz)
        p2cm: pixel → cm 换算系数

    返回: dict 包含该 phase 的全部指标
    """
    xs = df['X'].values
    ys = df['Y'].values
    n = len(df)

    # 逐帧分类腔室
    chambers = []
    zones = []
    for px, py in zip(xs, ys):
        chambers.append(_classify_chamber(px, py, left_rect, right_rect))
        zones.append(_classify_interaction_zone(px, py, left_zone, right_zone))
    chambers = np.array(chambers)
    zones = np.array(zones)

    # 距离与速度
    pdist = np.sqrt(np.diff(xs, prepend=xs[0])**2 + np.diff(ys, prepend=ys[0])**2)
    adist = pdist * p2cm
    vel = adist * freq
    df['velocity'] = vel
    df['actual_dist'] = adist
    df['chamber'] = chambers
    df['zone'] = zones

    # 排除第一帧（速度无意义）
    dv = df.iloc[1:]

    # 各腔室统计
    ch_groups = dv.groupby('chamber')
    ch_time = {}
    ch_dist = {}
    ch_vel = {}
    ch_entries = {}
    for ch in ['left', 'center', 'right']:
        if ch in ch_groups.groups:
            g = ch_groups.get_group(ch)
            ch_time[ch] = len(g) / freq
            ch_dist[ch] = g['actual_dist'].sum()
            ch_vel[ch] = g['velocity'].mean()
            # 进入次数：前一帧不在该腔室，当前帧在该腔室
            ch_arr = dv['chamber'].values
            entries = np.sum((ch_arr[:-1] != ch) & (ch_arr[1:] == ch))
            ch_entries[ch] = int(entries)
        else:
            ch_time[ch] = 0.0
            ch_dist[ch] = 0.0
            ch_vel[ch] = 0.0
            ch_entries[ch] = 0

    # 各交互区统计
    zn_groups = dv.groupby('zone')
    zn_time = {}
    for zn in ['left_zone', 'right_zone', 'none']:
        zn_time[zn] = len(zn_groups.get_group(zn)) / freq if zn in zn_groups.groups else 0.0

    # 总体指标
    total_dist = dv['actual_dist'].sum()
    avg_vel = dv['velocity'].mean()
    immobility = (dv['velocity'] == 0).sum() / freq

    # 构建基础指标字典
    prefix = {'phase1': 'P1', 'phase2': 'P2', 'phase3': 'P3'}[phase_name]
    result = {
        f'{prefix}_left_time': ch_time['left'],
        f'{prefix}_center_time': ch_time['center'],
        f'{prefix}_right_time': ch_time['right'],
        f'{prefix}_left_dist': ch_dist['left'],
        f'{prefix}_center_dist': ch_dist['center'],
        f'{prefix}_right_dist': ch_dist['right'],
        f'{prefix}_left_entries': ch_entries['left'],
        f'{prefix}_center_entries': ch_entries['center'],
        f'{prefix}_right_entries': ch_entries['right'],
        f'{prefix}_left_zone_time': zn_time['left_zone'],
        f'{prefix}_right_zone_time': zn_time['right_zone'],
        f'{prefix}_total_dist': total_dist,
        f'{prefix}_velocity': avg_vel,
        f'{prefix}_immobility': immobility,
    }

    # Phase 2: 社交能力指标
    if phase_name == 'phase2':
        # social_side → social, 另一侧 → empty
        if social_side == 'left':
            social_ch = 'left'; empty_ch = 'right'
            social_zn = 'left_zone'; empty_zn = 'right_zone'
        else:
            social_ch = 'right'; empty_ch = 'left'
            social_zn = 'right_zone'; empty_zn = 'left_zone'

        result['P2_social_chamber_time'] = ch_time[social_ch]
        result['P2_empty_chamber_time'] = ch_time[empty_ch]
        result['P2_social_zone_time'] = zn_time[social_zn]
        result['P2_empty_zone_time'] = zn_time[empty_zn]
        result['P2_social_chamber_entries'] = ch_entries[social_ch]
        result['P2_empty_chamber_entries'] = ch_entries[empty_ch]

        # SI = (T_social_zone - T_empty_zone) / (T_social_zone + T_empty_zone)
        denom_si = zn_time[social_zn] + zn_time[empty_zn]
        result['P2_SI'] = ((zn_time[social_zn] - zn_time[empty_zn]) / denom_si
                           if denom_si > 0 else 0.0)

    # Phase 3: 社交新奇偏好指标
    elif phase_name == 'phase3':
        # social_side → familiar（Phase2见的鼠），另一侧 → novel
        if social_side == 'left':
            familiar_ch = 'left'; novel_ch = 'right'
            familiar_zn = 'left_zone'; novel_zn = 'right_zone'
        else:
            familiar_ch = 'right'; novel_ch = 'left'
            familiar_zn = 'right_zone'; novel_zn = 'left_zone'

        result['P3_novel_chamber_time'] = ch_time[novel_ch]
        result['P3_familiar_chamber_time'] = ch_time[familiar_ch]
        result['P3_novel_zone_time'] = zn_time[novel_zn]
        result['P3_familiar_zone_time'] = zn_time[familiar_zn]
        result['P3_novel_chamber_entries'] = ch_entries[novel_ch]
        result['P3_familiar_chamber_entries'] = ch_entries[familiar_ch]

        # NPI = (T_novel_zone - T_familiar_zone) / (T_novel_zone + T_familiar_zone)
        denom_npi = zn_time[novel_zn] + zn_time[familiar_zn]
        result['P3_NPI'] = ((zn_time[novel_zn] - zn_time[familiar_zn]) / denom_npi
                            if denom_npi > 0 else 0.0)

    return result


# ==================== 单只小鼠三阶段分析 ====================

def analyze_one_mouse_3ct(phase_csvs, bg_path, roi_config, output_dir, phase_min=10):
    """单只小鼠三阶段全量分析

    参数:
        phase_csvs:  {"phase1": "/path/to/A1_phase1.csv",
                      "phase2": "/path/to/A1_phase2.csv",
                      "phase3": "/path/to/A1_phase3.csv"}
        bg_path:     Phase1 的背景图路径（用于绘图）
        roi_config:  标定配置 dict
        output_dir:  输出目录
        phase_min:   每阶段时长(分钟)

    返回: dict 包含全部指标
    """
    # 提取 ROI 配置
    left_chamber = roi_config.get('left_chamber', {})
    right_chamber = roi_config.get('right_chamber', {})
    left_zone = roi_config.get('left_zone', {})
    right_zone = roi_config.get('right_zone', {})
    social_side = roi_config.get('social_side', 'left')
    p2cm = roi_config.get('pixel2cm', 1.0)

    # 计算鼠标ID（从 phase1 文件名提取）
    phase1_name = os.path.basename(phase_csvs['phase1']).replace('.csv', '')
    mouse_id = phase1_name.replace('_phase1', '')

    # 逐阶段分析
    result = {'mouse_id': mouse_id}

    # 质量控制标志
    total_all_dist = 0.0
    p2_social_zone = 0.0
    p3_both_zone = 0.0

    for phase_name in ['phase1', 'phase2', 'phase3']:
        csv_path = phase_csvs.get(phase_name)
        if not csv_path or not os.path.exists(csv_path):
            # 缺失该阶段数据，填 NaN
            prefix = {'phase1': 'P1', 'phase2': 'P2', 'phase3': 'P3'}[phase_name]
            for key in ['left_time', 'center_time', 'right_time',
                        'left_dist', 'center_dist', 'right_dist',
                        'left_entries', 'center_entries', 'right_entries',
                        'left_zone_time', 'right_zone_time',
                        'total_dist', 'velocity', 'immobility']:
                result[f'{prefix}_{key}'] = 0.0
            if phase_name == 'phase2':
                for key in ['social_chamber_time', 'empty_chamber_time',
                            'social_zone_time', 'empty_zone_time',
                            'social_chamber_entries', 'empty_chamber_entries', 'SI']:
                    result[f'P2_{key}'] = 0.0
            elif phase_name == 'phase3':
                for key in ['novel_chamber_time', 'familiar_chamber_time',
                            'novel_zone_time', 'familiar_zone_time',
                            'novel_chamber_entries', 'familiar_chamber_entries', 'NPI']:
                    result[f'P3_{key}'] = 0.0
            continue

        df = pd.read_csv(csv_path)
        if 'Frame' in df.columns:
            df = df.set_index('Frame')
        n_frames = len(df)
        total_sec = phase_min * 60
        freq = n_frames / total_sec if total_sec > 0 else 1.0

        phase_metrics = _compute_phase_metrics(
            df, phase_name, social_side, left_chamber, right_chamber,
            left_zone, right_zone, freq, p2cm
        )
        result.update(phase_metrics)

        # 累加质控数据
        prefix = {'phase1': 'P1', 'phase2': 'P2', 'phase3': 'P3'}[phase_name]
        total_all_dist += phase_metrics.get(f'{prefix}_total_dist', 0)
        if phase_name == 'phase2':
            p2_social_zone = phase_metrics.get('P2_social_zone_time', 0)
        elif phase_name == 'phase3':
            p3_both_zone = (phase_metrics.get('P3_novel_zone_time', 0) +
                            phase_metrics.get('P3_familiar_zone_time', 0))

    # 质量控制标记
    result['qc_low_activity'] = total_all_dist < 100  # 总活动距离 < 100 cm
    result['qc_low_social_explore'] = p2_social_zone < 5  # Phase2社交区 < 5 s
    result['qc_low_novel_explore'] = p3_both_zone < 5  # Phase3两交互区合计 < 5 s

    # ---- 保存输出 ----
    os.makedirs(output_dir, exist_ok=True)

    # 单只汇总 CSV
    pd.DataFrame([result]).to_csv(
        os.path.join(output_dir, f'{mouse_id}_all.csv'), index=False)

    # 分阶段明细 CSV（从 CSV 重读并导出 chamber 分类）
    for phase_name in ['phase1', 'phase2', 'phase3']:
        csv_path = phase_csvs.get(phase_name)
        if not csv_path or not os.path.exists(csv_path):
            continue
        df = pd.read_csv(csv_path)
        if 'Frame' in df.columns:
            df = df.set_index('Frame')
        n_frames = len(df)
        total_sec = phase_min * 60
        freq = n_frames / total_sec if total_sec > 0 else 1.0
        pdist = np.sqrt(np.diff(df['X'].values, prepend=df['X'].values[0])**2 +
                        np.diff(df['Y'].values, prepend=df['Y'].values[0])**2)
        adist = pdist * p2cm
        vel = adist * freq

        chambers = []
        zones = []
        for px, py in zip(df['X'].values, df['Y'].values):
            chambers.append(_classify_chamber(px, py, left_chamber, right_chamber))
            zones.append(_classify_interaction_zone(px, py, left_zone, right_zone))
        chambers = np.array(chambers)
        zones = np.array(zones)

        df['location'] = chambers
        df['zone'] = zones
        df['velocity'] = vel
        df['actual_dist'] = adist
        dv = df.iloc[1:]

        sep_data = {}
        for ch in ['left', 'center', 'right']:
            mask = dv['location'] == ch
            sep_data[ch] = {
                'location': ch,
                'velocity': dv.loc[mask, 'velocity'].mean() if mask.any() else 0.0,
                'actual_dist': dv.loc[mask, 'actual_dist'].sum() if mask.any() else 0.0,
                'time': mask.sum() / freq,
                'immobility_time': (dv.loc[mask, 'velocity'] == 0).sum() / freq,
            }
        sep_df = pd.DataFrame(sep_data).T
        sep_df.to_csv(os.path.join(output_dir, f'{mouse_id}_{phase_name}_sep.csv'))

    # ---- 绘图 ----
    if bg_path and os.path.exists(bg_path):
        try:
            for phase_name in ['phase1', 'phase2', 'phase3']:
                csv_path = phase_csvs.get(phase_name)
                if not csv_path or not os.path.exists(csv_path):
                    continue
                df = pd.read_csv(csv_path)
                if 'Frame' in df.columns:
                    df = df.set_index('Frame')
                _draw_3ct_route(df, mouse_id, phase_name, bg_path, output_dir,
                                left_chamber, right_chamber, left_zone, right_zone, social_side)
                _draw_3ct_heatmap(df, mouse_id, phase_name, bg_path, output_dir,
                                  left_chamber, right_chamber, left_zone, right_zone)
        except Exception as e:
            print(f"  [!] 3CT绘图失败 {mouse_id}: {e}")

    return result


# ==================== 可视化 ====================

def _draw_3ct_route(df, mouse_id, phase_name, bg_path, output_dir,
                     left_chamber, right_chamber, left_zone, right_zone, social_side):
    """三箱轨迹图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]
    overlay = bg_img.copy()

    # 左右腔室边界（黄色虚线）
    for rect, label in [(left_chamber, 'Left Chamber'), (right_chamber, 'Right Chamber')]:
        if rect:
            pts = np.array([[rect['x1'], rect['y1']], [rect['x2'], rect['y1']],
                            [rect['x2'], rect['y2']], [rect['x1'], rect['y2']]],
                           np.int32).reshape((-1, 1, 2))
            cv2.polylines(overlay, [pts], True, (0, 255, 255), 1, cv2.LINE_AA)

    # 交互区边界（红色=左区，蓝色=右区）
    if left_zone:
        pts = np.array([[left_zone['x1'], left_zone['y1']], [left_zone['x2'], left_zone['y1']],
                        [left_zone['x2'], left_zone['y2']], [left_zone['x1'], left_zone['y2']]],
                       np.int32).reshape((-1, 1, 2))
        cv2.polylines(overlay, [pts], True, (0, 0, 255), 2, cv2.LINE_AA)
    if right_zone:
        pts = np.array([[right_zone['x1'], right_zone['y1']], [right_zone['x2'], right_zone['y1']],
                        [right_zone['x2'], right_zone['y2']], [right_zone['x1'], right_zone['y2']]],
                       np.int32).reshape((-1, 1, 2))
        cv2.polylines(overlay, [pts], True, (255, 0, 0), 2, cv2.LINE_AA)

    # 轨迹线按腔室着色
    step = max(1, len(df) // 8000)
    xs = df['X'].values[::step].astype(np.int32)
    ys = df['Y'].values[::step].astype(np.int32)

    for i in range(1, len(xs)):
        px, py = xs[i], ys[i]
        ch = _classify_chamber(px, py, left_chamber, right_chamber)
        if ch == 'left':
            color = (0, 0, 255)      # 红色
        elif ch == 'right':
            color = (255, 0, 0)      # 蓝色
        elif ch == 'center':
            color = (0, 255, 0)      # 绿色
        else:
            color = (128, 128, 128)  # 灰色(outside)
        cv2.line(overlay, (xs[i-1], ys[i-1]), (xs[i], ys[i]), color, 1)

    # 文字标注
    title = f'{mouse_id} - {phase_name}'
    cv2.putText(overlay, title, (20, 40), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 2)

    # 社交侧/新奇侧文字
    if phase_name in ('phase2', 'phase3') and social_side:
        if phase_name == 'phase2':
            side_text = f'Social side: {social_side}'
        else:
            side_text = f'Familiar side: {social_side}'
        cv2.putText(overlay, side_text, (20, h - 30), cv2.FONT_HERSHEY_DUPLEX,
                    0.8, (255, 255, 0), 2)

    overlay_2x = cv2.resize(overlay, (w*2, h*2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(output_dir, f'{mouse_id}_{phase_name}_route.png'), overlay_2x)


def _draw_3ct_heatmap(df, mouse_id, phase_name, bg_path, output_dir,
                       left_chamber, right_chamber, left_zone, right_zone):
    """三箱热力图"""
    bg_img = imread_cn(bg_path)
    h, w = bg_img.shape[:2]

    heat, _, _ = np.histogram2d(df['X'].values, df['Y'].values, bins=200,
                                 range=[[0, w], [0, h]])
    heat = gaussian_filter(heat, sigma=5)
    heat_norm = (heat / (heat.max() + 1e-8) * 255).astype(np.uint8)
    heat_color = cv2.applyColorMap(heat_norm, cv2.COLORMAP_JET)
    heat_color = cv2.resize(heat_color, (w, h))
    heat_blend = cv2.addWeighted(bg_img, 0.5, heat_color, 0.5, 0)

    # 腔室和交互区边界（白色）
    for rect in [left_chamber, right_chamber, left_zone, right_zone]:
        if not rect:
            continue
        pts = np.array([[rect['x1'], rect['y1']], [rect['x2'], rect['y1']],
                        [rect['x2'], rect['y2']], [rect['x1'], rect['y2']]],
                       np.int32).reshape((-1, 1, 2))
        cv2.polylines(heat_blend, [pts], True, (255, 255, 255), 1, cv2.LINE_AA)

    cv2.putText(heat_blend, f'{mouse_id} {phase_name} heatmap', (20, 40),
                cv2.FONT_HERSHEY_DUPLEX, 0.8, (255, 255, 255), 2)
    heat_2x = cv2.resize(heat_blend, (w*2, h*2), interpolation=cv2.INTER_CUBIC)
    imwrite_cn(os.path.join(output_dir, f'{mouse_id}_{phase_name}_heatmap.png'), heat_2x)


# ==================== 结果合并 ====================

def combine_3ct_results(analyzed_dir, meta_csv=None):
    """合并所有 _all.csv 为 indicator.csv 和 3CT_summary.csv，可选合并元数据"""
    all_files = sorted(glob.glob(os.path.join(analyzed_dir, '*_all.csv')))
    rows = []
    for f in all_files:
        df = pd.read_csv(f)
        if len(df) > 0:
            rows.append(df.iloc[0].to_dict())
    if not rows:
        return None

    combined = pd.DataFrame(rows)
    # mouse_id 放到第一列
    if 'mouse_id' in combined.columns:
        cols = ['mouse_id'] + [c for c in combined.columns if c != 'mouse_id']
        combined = combined[cols]
    # 元数据合并
    from behavior_app.core.file_utils import merge_metadata
    combined = merge_metadata(combined, meta_csv)
    out_path = os.path.join(analyzed_dir, 'indicator.csv')
    combined.to_csv(out_path, index=False)

    # 社交指标汇总 3CT_summary.csv
    summary_cols = ['mouse_id', 'P2_SI', 'P2_social_zone_time', 'P2_empty_zone_time',
                    'P3_NPI', 'P3_novel_zone_time', 'P3_familiar_zone_time',
                    'qc_low_activity', 'qc_low_social_explore', 'qc_low_novel_explore']
    available_cols = [c for c in summary_cols if c in combined.columns]
    if available_cols:
        summary_df = combined[available_cols]
        summary_df.to_csv(os.path.join(analyzed_dir, '3CT_summary.csv'), index=False)

    return combined


# ==================== Worker 线程 ====================

class ThreeChamberAnalysisWorker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(list, object)

    def __init__(self, csv_dir_p1=None, csv_dir_p2=None, csv_dir_p3=None,
                 bg_dir=None, output_dir=None, calib_map=None, phase_min=10):
        """
        三目录模式: 传入 csv_dir_p1, csv_dir_p2, csv_dir_p3 三个不同路径
        单目录模式: 只传 csv_dir_p1，csv_dir_p2 和 csv_dir_p3 留空（None）

        bg_dir:       背景图目录
        output_dir:   analyzed/ 输出目录
        calib_map:    {mouse_id: roi_config, ...}
        phase_min:    每阶段时长(分钟)
        """
        super().__init__()
        self.csv_dir_p1 = csv_dir_p1
        self.csv_dir_p2 = csv_dir_p2
        self.csv_dir_p3 = csv_dir_p3
        self.bg_dir = bg_dir if bg_dir else ""  # 确保非 None，空字符串不拼接路径
        self.output_dir = output_dir
        self.calib_map = calib_map or {}
        self.phase_min = phase_min
        # 自动判定模式：p2/p3 都为 None 即单目录模式
        self._single_dir_mode = (csv_dir_p2 is None and csv_dir_p3 is None)

    def run(self):
        try:
            self._do_run()
        except Exception as e:
            import traceback
            self.progress.emit(0, 1, f"错误: {e}\n{traceback.format_exc()}")
            self.finished.emit([], None)

    def _do_run(self):
        os.makedirs(self.output_dir, exist_ok=True)

        # 1. 扫描匹配小鼠
        mice = self._get_3ct_mice()
        total = len(mice)
        results = []

        if total == 0:
            self.progress.emit(0, 1, "错误: 未找到三阶段完整数据")
            self.finished.emit([], None)
            return

        # 2. 逐只分析
        for i, mouse_id in enumerate(mice):
            calib = self.calib_map.get(mouse_id, {})
            if not calib:
                self.progress.emit(i + 1, total, f"跳过(无标定): {mouse_id}")
                continue

            # 根据模式构建三阶段 CSV 路径
            if self._single_dir_mode:
                # 模式 B：文件名 = {mouse_id}_phase1.csv 等
                phase_csvs = {}
                for pn in ['phase1', 'phase2', 'phase3']:
                    cp = os.path.join(self.csv_dir_p1, f'{mouse_id}_{pn}.csv')
                    if os.path.exists(cp):
                        phase_csvs[pn] = cp
            else:
                # 模式 A：文件名 = {mouse_id}.csv（同名），分别取自三个目录
                phase_csvs = {}
                for pn, d in [('phase1', self.csv_dir_p1),
                              ('phase2', self.csv_dir_p2),
                              ('phase3', self.csv_dir_p3)]:
                    cp = os.path.join(d, f'{mouse_id}.csv')
                    if os.path.exists(cp):
                        phase_csvs[pn] = cp

            if len(phase_csvs) < 3:
                self.progress.emit(i + 1, total, f"跳过(数据不全): {mouse_id}")
                continue

            # 背景图查找（递归搜索子目录）
            bg_path = None
            if self.bg_dir:
                if self._single_dir_mode:
                    bg_path = find_file_recursive(self.bg_dir, f'{mouse_id}_phase1.png')
                else:
                    bg_path = find_file_recursive(self.bg_dir, f'{mouse_id}.png')
                if not bg_path:
                    bg_path = find_file_recursive(self.bg_dir, f'{mouse_id}.png')

            try:
                r = analyze_one_mouse_3ct(
                    phase_csvs, bg_path, calib, self.output_dir, self.phase_min
                )
                results.append(r)
            except Exception as e:
                import traceback
                results.append({'mouse_id': mouse_id, 'error': str(e)})
                self.progress.emit(i + 1, total, f"分析失败: {mouse_id} - {e}")

            self.progress.emit(i + 1, total, f"分析: {mouse_id} ({i+1}/{total})")

        # 3. 合并结果
        meta_csv = os.path.join(os.path.dirname(self.output_dir), "mice_metadata.csv")
        if not os.path.exists(meta_csv):
            meta_csv = None
        combined = combine_3ct_results(self.output_dir, meta_csv=meta_csv)
        self.progress.emit(total, total, f"分析完成! {len(results)} 只小鼠")
        self.finished.emit(results, combined)

    def _get_3ct_mice(self):
        """提取所有三阶段完整的小鼠 ID 列表"""
        if self._single_dir_mode:
            return self._scan_by_suffix(self.csv_dir_p1)
        else:
            return self._scan_by_directory_match(
                self.csv_dir_p1, self.csv_dir_p2, self.csv_dir_p3
            )

    def _scan_by_suffix(self, csv_dir):
        """单目录模式：扫描 *_phase1.csv，检查 _phase2/_phase3 是否存在"""
        mice = []
        for f in sorted(glob.glob(os.path.join(csv_dir, '**', '*_phase1.csv'), recursive=True)):
            base = os.path.basename(f).replace('_phase1.csv', '')
            p2 = os.path.join(csv_dir, f'{base}_phase2.csv')
            p3 = os.path.join(csv_dir, f'{base}_phase3.csv')
            if os.path.exists(p2) and os.path.exists(p3):
                mice.append(base)
        return mice

    def _scan_by_directory_match(self, dir1, dir2, dir3):
        """三目录模式：取三个目录下同名 CSV 的交集"""
        def csv_names(d):
            return {os.path.basename(f).replace('.csv', '')
                    for f in glob.glob(os.path.join(d, '**', '*.csv'), recursive=True)
                    if not os.path.basename(f).startswith('~$')}

        set1 = csv_names(dir1)
        set2 = csv_names(dir2)
        set3 = csv_names(dir3)
        return sorted(set1 & set2 & set3)
