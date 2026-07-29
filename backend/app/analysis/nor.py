"""NOR (Novel Object Recognition) 新物体识别分析器"""
import numpy as np
import pandas as pd
from backend.app.analysis.base import AnalysisResult


def _point_in_circle(px, py, cx, cy, r):
    """判断点是否在圆内"""
    return (px - cx) ** 2 + (py - cy) ** 2 <= r ** 2


def _oriented_toward_object(
    body_x: float,
    body_y: float,
    nose_x: float,
    nose_y: float,
    object_x: float,
    object_y: float,
    max_angle_deg: float,
) -> bool:
    heading = np.array([nose_x - body_x, nose_y - body_y], dtype=float)
    target = np.array([object_x - nose_x, object_y - nose_y], dtype=float)
    heading_norm = float(np.linalg.norm(heading))
    target_norm = float(np.linalg.norm(target))
    if heading_norm < 1e-6 or target_norm < 1e-6:
        return True
    cosine = float(np.dot(heading, target) / (heading_norm * target_norm))
    return cosine >= np.cos(np.deg2rad(max_angle_deg))


class NORAnalyzer:
    paradigm = "NOR"

    def analyze(
        self,
        tracking_df: pd.DataFrame | dict[str, pd.DataFrame],
        params: dict,
    ) -> AnalysisResult:
        """分析单只小鼠 NOR 数据

        tracking_df: 含 'X', 'Y' 列的测试期追踪 DataFrame，或按阶段组织的
            ``{"familiarization": DataFrame, "test": DataFrame}``。识别指数仅使用
            test 阶段；熟悉期仍由统一工作流保存并参与追踪质控。
        params: {
            "name": "mouse_01",
            "total_min": 5,
            "roi_config": {
                "old_object": {"cx": ..., "cy": ..., "r": ...},
                "new_object": {"cx": ..., "cy": ..., "r": ...},
                "pixel2cm": ...,
                "arena": {"x1":..., "y1":..., "x2":..., "y2":...}  # 可选
            }
        }
        """
        name = params.get("name", "unknown")
        total_min = params.get("total_min", 5)
        roi_config = params.get("roi_config")

        if not roi_config or 'old_object' not in roi_config or 'new_object' not in roi_config:
            return AnalysisResult(mouse_id=name, errors=["缺少 roi_config (old_object/new_object)"])

        if isinstance(tracking_df, dict):
            if "test" not in tracking_df:
                return AnalysisResult(mouse_id=name, errors=["缺少 test 阶段轨迹"])
            df = tracking_df["test"].copy()
        else:
            df = tracking_df.copy()
        if 'X' not in df.columns or 'Y' not in df.columns:
            return AnalysisResult(mouse_id=name, errors=["CSV 缺少 X/Y 列"])
        if df.empty:
            return AnalysisResult(mouse_id=name, errors=["轨迹为空"])
        if total_min <= 0:
            return AnalysisResult(mouse_id=name, errors=["total_min 必须大于 0"])

        roi_old = roi_config['old_object']
        roi_new = roi_config['new_object']
        p2cm = roi_config.get('pixel2cm', 1.0)
        max_exploration_angle_deg = float(
            roi_config.get("max_exploration_angle_deg", 60.0)
        )

        # Arena 范围
        arena = roi_config.get('arena', {})
        if arena:
            ax1, ay1 = arena['x1'], arena['y1']
            ax2, ay2 = arena['x2'], arena['y2']
        else:
            ax1, ax2 = np.percentile(df['X'].values, [1, 99])
            ay1, ay2 = np.percentile(df['Y'].values, [1, 99])
        aw, ah = ax2 - ax1, ay2 - ay1
        margin_x = aw * 0.25
        margin_y = ah * 0.25
        cx1, cx2 = ax1 + margin_x, ax2 - margin_x
        cy1, cy2 = ay1 + margin_y, ay2 - margin_y

        # 物体探索使用鼻尖位置；旧追踪文件没有关键点时兼容回退到质心。
        explore_x = df['Nose_X'] if 'Nose_X' in df.columns else df['X']
        explore_y = df['Nose_Y'] if 'Nose_Y' in df.columns else df['Y']

        # 标记物体区域 (familiar / novel / periphery)
        labels = []
        has_nose = 'Nose_X' in df.columns and 'Nose_Y' in df.columns
        for index, (px, py) in enumerate(zip(explore_x, explore_y)):
            in_old = _point_in_circle(px, py, roi_old['cx'], roi_old['cy'], roi_old['r'])
            in_new = _point_in_circle(px, py, roi_new['cx'], roi_new['cy'], roi_new['r'])
            if has_nose and in_old:
                in_old = _oriented_toward_object(
                    df['X'].iloc[index],
                    df['Y'].iloc[index],
                    px,
                    py,
                    roi_old['cx'],
                    roi_old['cy'],
                    max_exploration_angle_deg,
                )
            if has_nose and in_new:
                in_new = _oriented_toward_object(
                    df['X'].iloc[index],
                    df['Y'].iloc[index],
                    px,
                    py,
                    roi_new['cx'],
                    roi_new['cy'],
                    max_exploration_angle_deg,
                )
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

        # 标记中心/外周 zone
        df['zone'] = np.where(
            (df['X'] >= cx1) & (df['X'] <= cx2) & (df['Y'] >= cy1) & (df['Y'] <= cy2),
            'center', 'periphery'
        )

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
        s3 = dv.groupby('location').size() / freq
        s2g = dv.groupby('location')['actual_dist'].sum()

        # 核心指标
        T_familiar = float(s3.get('familiar', 0))
        T_novel = float(s3.get('novel', 0))
        T_total_explore = T_novel + T_familiar
        DI = (T_novel - T_familiar) / T_total_explore if T_total_explore > 0 else 0.0
        PI = (T_novel / T_total_explore * 100) if T_total_explore > 0 else 50.0

        old_dist = float(s2g.get('familiar', 0))
        new_dist = float(s2g.get('novel', 0))

        # 按中心/外周 zone 统计
        z_s3 = dv.groupby('zone').size() / freq
        z_s2 = dv.groupby('zone')['actual_dist'].sum()
        center_time = float(z_s3.get('center', 0))
        periphery_time = float(z_s3.get('periphery', 0))
        center_dist = float(z_s2.get('center', 0))
        center_entries = int(np.sum(
            (dv['zone'].values[:-1] == 'periphery') &
            (dv['zone'].values[1:] == 'center')
        ))

        return AnalysisResult(
            mouse_id=name,
            indicators={
                'T_familiar': T_familiar,
                'T_novel': T_novel,
                'DI': DI,
                'PI': PI,
                'total_exploration_time': T_total_explore,
                'old_time': T_familiar,
                'new_time': T_novel,
                'discrimination_index': DI,
                'total_dist': float(dv['actual_dist'].sum()),
                'velocity': float(dv['velocity'].mean()),
                'velocity_mov': float(dv.loc[dv.velocity != 0, 'velocity'].mean()) if (dv.velocity != 0).any() else 0.0,
                'immobility_time': float((dv['velocity'] == 0).sum() / freq),
                'old_dist': old_dist,
                'new_dist': new_dist,
                'center_time': center_time,
                'periphery_time': periphery_time,
                'center_dist': center_dist,
                'center_entries': center_entries,
                'valid': T_total_explore >= 10,
            },
        )
