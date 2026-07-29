"""OF (Open Field) 旷场分析器"""
import numpy as np
import pandas as pd
from backend.app.analysis.base import AnalysisResult


class OFAnalyzer:
    paradigm = "OF"

    def analyze(self, tracking_df: pd.DataFrame, params: dict) -> AnalysisResult:
        """分析单只小鼠旷场数据
        
        tracking_df: 含 'X', 'Y' 列的追踪 DataFrame
        params: {
            "name": "mouse_01",
            "total_min": 10,
            "arena_width_cm": 40.0,
            "roi_config": {"arena": {"x1":..., "y1":..., "x2":..., "y2":...}, "pixel2cm": ...}  # 可选
        }
        """
        name = params.get("name", "unknown")
        total_min = params.get("total_min", 10)
        arena_width_cm = params.get("arena_width_cm", 40.0)
        roi_config = params.get("roi_config")

        df = tracking_df.copy()
        if 'X' not in df.columns or 'Y' not in df.columns:
            return AnalysisResult(mouse_id=name, errors=["CSV 缺少 X/Y 列"])
        if df.empty:
            return AnalysisResult(mouse_id=name, errors=["轨迹为空"])
        if total_min <= 0:
            return AnalysisResult(mouse_id=name, errors=["total_min 必须大于 0"])

        xs = df['X'].values
        ys = df['Y'].values

        # 1. arena 边界：优先标定，回退轨迹分位
        if roi_config and roi_config.get('arena'):
            a = roi_config['arena']
            x1, y1, x2, y2 = a['x1'], a['y1'], a['x2'], a['y2']
            p2cm = roi_config.get('pixel2cm', arena_width_cm / (x2 - x1) if (x2 - x1) > 0 else 1.0)
        else:
            x1, x2 = np.percentile(xs, [1, 99])
            y1, y2 = np.percentile(ys, [1, 99])
            p2cm = arena_width_cm / (x2 - x1) if (x2 - x1) > 0 else 1.0

        # 2. center = 内50%矩形 (inner 50% rectangle)
        margin_x = (x2 - x1) * 0.25
        margin_y = (y2 - y1) * 0.25
        cx1, cx2 = x1 + margin_x, x2 - margin_x
        cy1, cy2 = y1 + margin_y, y2 - margin_y

        # 3. 标记 center / periphery (point-in-rectangle)
        df['location'] = np.where(
            (df['X'] >= cx1) & (df['X'] <= cx2) & (df['Y'] >= cy1) & (df['Y'] <= cy2),
            'center', 'periphery'
        )

        # 4. 距离与速度
        pdist = np.sqrt(np.diff(xs, prepend=xs[0])**2 + np.diff(ys, prepend=ys[0])**2)
        freq = len(df) / (total_min * 60)
        adist = pdist * p2cm
        vel = adist * freq
        df['actual_dist'] = adist
        df['velocity'] = vel

        dv = df.iloc[1:]  # 去掉第一帧
        if dv.empty:
            return AnalysisResult(
                mouse_id=name,
                indicators={
                    'total_dist': 0.0,
                    'velocity': 0.0,
                    'velocity_mov': 0.0,
                    'immobility_time': 0.0,
                    'center_time': 0.0,
                    'periphery_time': 0.0,
                    'center_dist': 0.0,
                    'center_entries': 0,
                },
            )

        # 5. 按区域统计
        s2g = dv.groupby('location')['actual_dist'].sum()
        s3g = dv.groupby('location').size() / freq
        time_series = s3g

        center_time = float(time_series.get('center', 0.0))
        periphery_time = float(time_series.get('periphery', 0.0))
        center_dist = float(s2g.get('center', 0.0))
        center_entries = int(np.sum(
            (dv['location'].values[:-1] == 'periphery') &
            (dv['location'].values[1:] == 'center')
        ))

        return AnalysisResult(
            mouse_id=name,
            indicators={
                'total_dist': float(dv['actual_dist'].sum()),
                'velocity': float(dv['velocity'].mean()),
                'velocity_mov': float(dv.loc[dv.velocity != 0, 'velocity'].mean()) if (dv.velocity != 0).any() else 0.0,
                'immobility_time': float((dv['velocity'] == 0).sum() / freq),
                'center_time': center_time,
                'periphery_time': periphery_time,
                'center_dist': center_dist,
                'center_entries': center_entries,
            },
        )
