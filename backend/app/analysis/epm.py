"""EPM (Elevated Plus Maze) 十字高架分析器"""
import numpy as np
import pandas as pd
from shapely.geometry import Point, Polygon
from backend.app.analysis.base import AnalysisResult


def derive_epm_center_region(open_arms, close_arms):
    """Derive the physical junction from four axis-aligned arm rectangles."""
    rectangles = [
        item for item in [*(open_arms or []), *(close_arms or [])]
        if isinstance(item, dict)
        and all(key in item for key in ("x1", "y1", "x2", "y2"))
    ]
    horizontal = []
    vertical = []
    for item in rectangles:
        x1, x2 = sorted((float(item["x1"]), float(item["x2"])))
        y1, y2 = sorted((float(item["y1"]), float(item["y2"])))
        normalized = {"x1": x1, "y1": y1, "x2": x2, "y2": y2}
        if (x2 - x1) >= (y2 - y1):
            horizontal.append(normalized)
        else:
            vertical.append(normalized)
    if not horizontal or not vertical:
        return None
    return {
        "x1": min(item["x1"] for item in vertical),
        "y1": min(item["y1"] for item in horizontal),
        "x2": max(item["x2"] for item in vertical),
        "y2": max(item["y2"] for item in horizontal),
    }


def classify_epm_zone(px, py, open_polys, close_polys, center_poly=None):
    """判断一个点在 EPM 中的位置

    open_polys / close_polys: list of shapely Polygon 或 None

    规则：
    - open:  质心在任一开臂多边形内 且 不在任一闭臂多边形内
    - close: 质心在任一闭臂多边形内 且 不在任一开臂多边形内
    - center: 其他（含开闭臂重叠区 + 中间方形区域）
    """
    pt = Point(px, py)
    # The junction is a real behavioural zone, not the small residual gap
    # between four arm rectangles.  Check it first so calibration overlap
    # cannot erase centre occupancy.
    if center_poly is not None and center_poly.covers(pt):
        return 'center'
    in_open = any(p.covers(pt) for p in open_polys) if open_polys else False
    in_close = any(p.covers(pt) for p in close_polys) if close_polys else False

    if in_open and not in_close:
        return 'open'
    elif in_close and not in_open:
        return 'close'
    else:
        return 'center'


class EPMAnalyzer:
    paradigm = "EPM"

    def analyze(self, tracking_df: pd.DataFrame, params: dict) -> AnalysisResult:
        """分析单只小鼠 EPM 数据

        tracking_df: 含 'X', 'Y' 列的追踪 DataFrame
        params: {
            "name": "mouse_01",
            "total_min": 5,
            "roi_config": {
                "open_arms": [{"x1":..., "y1":..., "x2":..., "y2":...}, ...],
                "close_arms": [{"x1":..., "y1":..., "x2":..., "y2":...}, ...],
                "pixel2cm": ...
            }
        }
        """
        name = params.get("name", "unknown")
        total_min = params.get("total_min", 5)
        roi_config = params.get("roi_config")

        df = tracking_df.copy()
        if 'X' not in df.columns or 'Y' not in df.columns:
            return AnalysisResult(mouse_id=name, errors=["CSV 缺少 X/Y 列"])

        xs = df['X'].values.astype(float)
        ys = df['Y'].values.astype(float)
        # 跳点由统一追踪质控报告并进入人工复核。分析器不得在未留痕的情况下
        # 插值、删除或平滑原始轨迹，否则复核图和最终指标会使用不同的数据。
        df['X'] = xs
        df['Y'] = ys

        # ---- 构建区域多边形 ----
        open_polys = []
        close_polys = []
        center_poly = None
        p2cm = 1.0

        if roi_config:
            for oa in roi_config.get('open_arms', []):
                p = Polygon([(oa['x1'], oa['y1']), (oa['x2'], oa['y1']),
                             (oa['x2'], oa['y2']), (oa['x1'], oa['y2'])])
                if not p.is_empty:
                    open_polys.append(p)
            for ca in roi_config.get('close_arms', []):
                p = Polygon([(ca['x1'], ca['y1']), (ca['x2'], ca['y1']),
                             (ca['x2'], ca['y2']), (ca['x1'], ca['y2'])])
                if not p.is_empty:
                    close_polys.append(p)
            center = roi_config.get("center_region")
            if isinstance(center, dict):
                center_poly = Polygon([
                    (center["x1"], center["y1"]),
                    (center["x2"], center["y1"]),
                    (center["x2"], center["y2"]),
                    (center["x1"], center["y2"]),
                ])
            elif isinstance(center, list) and len(center) >= 3:
                center_poly = Polygon([(p["x"], p["y"]) for p in center])
            if center_poly is None:
                derived = derive_epm_center_region(
                    roi_config.get("open_arms"),
                    roi_config.get("close_arms"),
                )
                if derived is not None:
                    center_poly = Polygon([
                        (derived["x1"], derived["y1"]),
                        (derived["x2"], derived["y1"]),
                        (derived["x2"], derived["y2"]),
                        (derived["x1"], derived["y2"]),
                    ])
            p2cm = roi_config.get('pixel2cm', 1.0)

        # ---- 逐帧分类 ----
        labels = [classify_epm_zone(r['X'], r['Y'], open_polys, close_polys, center_poly) for _, r in df.iterrows()]
        df['location'] = labels

        # ---- 距离/速度 ----
        xs = df['X'].values
        ys = df['Y'].values
        pdist = np.sqrt(np.diff(xs, prepend=xs[0]) ** 2 + np.diff(ys, prepend=ys[0]) ** 2)
        freq = len(df) / (total_min * 60) if total_min > 0 else 1.0
        adist = pdist * p2cm
        vel = adist * freq
        df['actual_dist'] = adist
        df['velocity'] = vel

        dv = df.iloc[1:]

        # ---- 按区域统计 ----
        s3g = dv.groupby('location').size() / freq

        ot = float(s3g.get('open', 0))
        ct = float(s3g.get('close', 0))
        cet = float(s3g.get('center', 0))
        total_zone_time = ot + ct + cet

        if len(dv) > 1:
            open_entries = int(np.sum(
                (dv['location'].values[:-1] != 'open') &
                (dv['location'].values[1:] == 'open')))
            close_entries = int(np.sum(
                (dv['location'].values[:-1] != 'close') &
                (dv['location'].values[1:] == 'close')))
        else:
            open_entries = close_entries = 0

        entries = []
        for index in range(1, len(dv)):
            previous = dv['location'].iloc[index - 1]
            current = dv['location'].iloc[index]
            if current in {'open', 'close'} and previous != current:
                entries.append({
                    "type": "arm_entry",
                    "phase": "test",
                    "arm": current,
                    "frame": int(dv.index[index]),
                    "time_sec": round(float(dv.index[index]) / max(freq, 0.001), 3),
                    "x": round(float(dv['X'].iloc[index]), 2),
                    "y": round(float(dv['Y'].iloc[index]), 2),
                    "review_required": True,
                })

        return AnalysisResult(
            mouse_id=name,
            indicators={
                'total_dist': float(dv['actual_dist'].sum()),
                'velocity': float(dv['velocity'].mean()),
                'velocity_mov': float(dv.loc[dv.velocity != 0, 'velocity'].mean()) if (dv.velocity != 0).any() else 0.0,
                'immobility_time': float((dv['velocity'] == 0).sum() / freq),
                'open_time': ot,
                'close_time': ct,
                'center_time': cet,
                'open_entries': open_entries,
                'close_entries': close_entries,
                'open_pct': ot / (total_zone_time or 1) * 100,
                'events': entries,
            },
        )
