"""3CT (Three-Chamber Social Test) 三箱社交分析器"""
import numpy as np
import pandas as pd
from backend.app.analysis.base import AnalysisResult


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


def _derived_cage_core(zone):
    if not zone or not all(key in zone for key in ('x1', 'y1', 'x2', 'y2')):
        return None
    width = abs(float(zone['x2']) - float(zone['x1']))
    height = abs(float(zone['y2']) - float(zone['y1']))
    return {
        'cx': (float(zone['x1']) + float(zone['x2'])) / 2,
        'cy': (float(zone['y1']) + float(zone['y2'])) / 2,
        'radius': min(width, height) * 0.30,
    }


def _resolve_cage_cores(roi_config, left_zone, right_zone):
    circles = sorted(
        (
            item for item in roi_config.get('tracking_exclusions', [])
            if item.get('shape') == 'circle'
        ),
        key=lambda item: float(item.get('cx') or 0),
    )
    if len(circles) >= 2:
        return circles[0], circles[-1]
    return _derived_cage_core(left_zone), _derived_cage_core(right_zone)


def _classify_cage_core(px, py, left_cage, right_cage):
    if not np.isfinite(px) or not np.isfinite(py):
        return 'none'
    for label, cage in (('left_cage', left_cage), ('right_cage', right_cage)):
        if not cage:
            continue
        distance = np.hypot(px - float(cage['cx']), py - float(cage['cy']))
        if distance <= float(cage['radius']):
            return label
    return 'none'


def _compute_phase_metrics(df, phase_name, social_side, left_rect, right_rect,
                            left_zone, right_zone, left_cage, right_cage,
                            freq, p2cm):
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
    interaction_xs = (
        df['Nose_X'].values if 'Nose_X' in df.columns else xs
    )
    interaction_ys = (
        df['Nose_Y'].values if 'Nose_Y' in df.columns else ys
    )

    # 逐帧分类腔室
    chambers = np.array([_classify_chamber(px, py, left_rect, right_rect) for px, py in zip(xs, ys)])
    cage_states = np.array([
        _classify_cage_core(px, py, left_cage, right_cage)
        for px, py in zip(xs, ys)
    ])
    zones = np.array([
        cage_state if cage_state != 'none' else _classify_interaction_zone(
            px, py, left_zone, right_zone
        )
        for px, py, cage_state in zip(
            interaction_xs, interaction_ys, cage_states
        )
    ])

    # 距离与速度
    pdist = np.sqrt(np.diff(xs, prepend=xs[0])**2 + np.diff(ys, prepend=ys[0])**2)
    adist = pdist * p2cm
    vel = adist * freq

    df = df.copy()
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
    ch_entries = {}
    for ch in ['left', 'center', 'right']:
        if ch in ch_groups.groups:
            g = ch_groups.get_group(ch)
            ch_time[ch] = len(g) / freq
            ch_dist[ch] = g['actual_dist'].sum()
            # 进入次数：前一帧不在该腔室，当前帧在该腔室
            ch_arr = dv['chamber'].values
            entries = np.sum((ch_arr[:-1] != ch) & (ch_arr[1:] == ch))
            ch_entries[ch] = int(entries)
        else:
            ch_time[ch] = 0.0
            ch_dist[ch] = 0.0
            ch_entries[ch] = 0

    # 各交互区统计
    zn_groups = dv.groupby('zone')
    zn_time = {}
    for zn in ['left_zone', 'right_zone', 'left_cage', 'right_cage', 'none']:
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
        f'{prefix}_left_cage_time': zn_time['left_cage'],
        f'{prefix}_right_cage_time': zn_time['right_cage'],
        f'{prefix}_cage_climb_candidate_time': (
            zn_time['left_cage'] + zn_time['right_cage']
        ),
        f'{prefix}_total_dist': total_dist,
        f'{prefix}_velocity': avg_vel,
        f'{prefix}_immobility': immobility,
    }

    # Phase 2: 社交能力指标
    if phase_name == 'phase2':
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
        result['P2_social_cage_time'] = zn_time[
            'left_cage' if social_side == 'left' else 'right_cage'
        ]
        result['P2_empty_cage_time'] = zn_time[
            'right_cage' if social_side == 'left' else 'left_cage'
        ]
        result['P2_social_chamber_entries'] = ch_entries[social_ch]
        result['P2_empty_chamber_entries'] = ch_entries[empty_ch]

        # SI = (T_social_zone - T_empty_zone) / (T_social_zone + T_empty_zone)
        denom_si = zn_time[social_zn] + zn_time[empty_zn]
        result['P2_SI'] = ((zn_time[social_zn] - zn_time[empty_zn]) / denom_si
                           if denom_si > 0 else 0.0)

    # Phase 3: 社交新奇偏好指标
    elif phase_name == 'phase3':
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
        result['P3_novel_cage_time'] = zn_time[
            'right_cage' if social_side == 'left' else 'left_cage'
        ]
        result['P3_familiar_cage_time'] = zn_time[
            'left_cage' if social_side == 'left' else 'right_cage'
        ]
        result['P3_novel_chamber_entries'] = ch_entries[novel_ch]
        result['P3_familiar_chamber_entries'] = ch_entries[familiar_ch]

        # NPI = (T_novel_zone - T_familiar_zone) / (T_novel_zone + T_familiar_zone)
        denom_npi = zn_time[novel_zn] + zn_time[familiar_zn]
        result['P3_NPI'] = ((zn_time[novel_zn] - zn_time[familiar_zn]) / denom_npi
                            if denom_npi > 0 else 0.0)

    return result


class ThreeChamberAnalyzer:
    paradigm = "3CT"

    def analyze(self, tracking_data, params: dict) -> AnalysisResult:
        """分析三箱社交数据

        tracking_data: dict {"phase1": DataFrame, "phase2": DataFrame, "phase3": DataFrame}
                       每个 DataFrame 含 X/Y 列；缺失的 phase 可省略（对应指标填0）
        params: {
            "name": "mouse_01",
            "total_min": 10,
            "phase_min": 10,   # 每阶段时长(分钟)
            "roi_config": {
                "left_rect": {"x1":..., "y1":..., "x2":..., "y2":...},
                "right_rect": {"x1":..., "y1":..., "x2":..., "y2":...},
                "left_zone": {"x1":..., "y1":..., "x2":..., "y2":...},   # 可选
                "right_zone": {"x1":..., "y1":..., "x2":..., "y2":...},  # 可选
                "social_side": "left" | "right",
                "pixel2cm": ...
            }
        }
        """
        name = params.get("name", "unknown")
        total_min = params.get("total_min", 10)
        phase_min = params.get("phase_min", total_min / 3.0)  # 默认均分
        roi_config = params.get("roi_config", {})

        if not roi_config or 'left_rect' not in roi_config or 'right_rect' not in roi_config:
            return AnalysisResult(mouse_id=name, errors=["缺少 roi_config (left_rect/right_rect)"])

        left_rect = roi_config['left_rect']
        right_rect = roi_config['right_rect']
        left_zone = roi_config.get('left_zone', {})
        right_zone = roi_config.get('right_zone', {})
        left_cage, right_cage = _resolve_cage_cores(
            roi_config, left_zone, right_zone
        )
        social_side = roi_config.get('social_side', 'left')
        p2cm = roi_config.get('pixel2cm', 1.0)

        # 逐阶段分析
        result_indicators = {}

        # 质量控制累加变量
        total_all_dist = 0.0
        p2_social_zone = 0.0
        p3_both_zone = 0.0

        for phase_name in ['phase1', 'phase2', 'phase3']:
            phase_key = phase_name if isinstance(tracking_data, dict) else None
            df = tracking_data.get(phase_name) if isinstance(tracking_data, dict) else None

            if df is None or (isinstance(df, pd.DataFrame) and len(df) == 0):
                # 缺失 phase → 填0
                prefix = {'phase1': 'P1', 'phase2': 'P2', 'phase3': 'P3'}[phase_name]
                for key in ['left_time', 'center_time', 'right_time',
                            'left_dist', 'center_dist', 'right_dist',
                            'left_entries', 'center_entries', 'right_entries',
                            'left_zone_time', 'right_zone_time',
                            'left_cage_time', 'right_cage_time',
                            'cage_climb_candidate_time',
                            'total_dist', 'velocity', 'immobility']:
                    result_indicators[f'{prefix}_{key}'] = 0.0
                if phase_name == 'phase2':
                    for key in ['social_chamber_time', 'empty_chamber_time',
                                'social_zone_time', 'empty_zone_time',
                                'social_cage_time', 'empty_cage_time',
                                'social_chamber_entries', 'empty_chamber_entries', 'SI']:
                        result_indicators[f'P2_{key}'] = 0.0
                elif phase_name == 'phase3':
                    for key in ['novel_chamber_time', 'familiar_chamber_time',
                                'novel_zone_time', 'familiar_zone_time',
                                'novel_cage_time', 'familiar_cage_time',
                                'novel_chamber_entries', 'familiar_chamber_entries', 'NPI']:
                        result_indicators[f'P3_{key}'] = 0.0
                continue

            if 'X' not in df.columns or 'Y' not in df.columns:
                return AnalysisResult(mouse_id=name, errors=[f"{phase_name} CSV 缺少 X/Y 列"])

            n_frames = len(df)
            total_sec = phase_min * 60
            freq = n_frames / total_sec if total_sec > 0 else 1.0

            phase_metrics = _compute_phase_metrics(
                df, phase_name, social_side, left_rect, right_rect,
                left_zone, right_zone, left_cage, right_cage, freq, p2cm
            )
            result_indicators.update(phase_metrics)

            # 累加质控数据
            prefix = {'phase1': 'P1', 'phase2': 'P2', 'phase3': 'P3'}[phase_name]
            total_all_dist += phase_metrics.get(f'{prefix}_total_dist', 0)
            if phase_name == 'phase2':
                p2_social_zone = phase_metrics.get('P2_social_zone_time', 0)
            elif phase_name == 'phase3':
                p3_both_zone = (phase_metrics.get('P3_novel_zone_time', 0) +
                                phase_metrics.get('P3_familiar_zone_time', 0))

        # 质量控制标记
        result_indicators['qc_low_activity'] = total_all_dist < 100       # 总活动距离 < 100 cm
        result_indicators['qc_low_social_explore'] = p2_social_zone < 5   # Phase2社交区 < 5 s
        result_indicators['qc_low_novel_explore'] = p3_both_zone < 5      # Phase3两交互区合计 < 5 s

        # Side labels are experimental metadata, not an animal-behaviour ground
        # truth. The preference indices can still flag a likely reversal when
        # both phases strongly support the opposite mapping.
        p2_index = float(result_indicators.get('P2_SI', 0.0))
        p3_index = float(result_indicators.get('P3_NPI', 0.0))
        evidence_threshold = 0.15
        if p2_index >= evidence_threshold and p3_index >= evidence_threshold:
            trajectory_check = 'supports_configured'
        elif p2_index <= -evidence_threshold and p3_index <= -evidence_threshold:
            trajectory_check = 'supports_opposite'
        else:
            trajectory_check = 'inconclusive'
        result_indicators['social_side_used'] = social_side
        result_indicators['social_side_trajectory_check'] = trajectory_check
        result_indicators['social_side_trajectory_confidence'] = min(
            abs(p2_index), abs(p3_index)
        )
        result_indicators['qc_social_side_mismatch'] = (
            trajectory_check == 'supports_opposite'
        )

        return AnalysisResult(mouse_id=name, indicators=result_indicators)
