"""
数据变换工具 —— 对数值列执行常用生物统计变换
对标 GraphPad Prism 的 Transform 功能
"""

import numpy as np


def log2_transform(values: np.ndarray, offset: float = 1.0) -> np.ndarray:
    """
    Log2 变换：y = log2(x + offset)

    常用于 qPCR / RNA-seq 等倍数变化数据，
    offset 避免 log2(0) 问题，默认 +1 即可处理含零列。
    """
    return np.log2(np.asarray(values, dtype=float) + offset)


def zscore_transform(values: np.ndarray) -> np.ndarray:
    """
    Z-Score 标准化：z = (x - mean) / std

    使数据均值为 0、标准差为 1，便于跨组比较。
    """
    arr = np.asarray(values, dtype=float)
    mean = np.mean(arr)
    std = np.std(arr, ddof=1)
    if std == 0:
        return np.zeros_like(arr)
    return (arr - mean) / std


def percent_of_control(values: np.ndarray, control_value: float | None = None) -> np.ndarray:
    """
    相对于对照的百分比：y = x / control * 100

    control_value 为对照值；若为 None，则以第一个值作为对照。
    """
    arr = np.asarray(values, dtype=float)
    ref = control_value if control_value is not None else arr[0]
    if ref == 0:
        raise ValueError("对照值不能为 0，无法计算百分比")
    return arr / ref * 100.0


def min_max_normalize(values: np.ndarray) -> np.ndarray:
    """
    Min-Max 归一化：y = (x - min) / (max - min)

    将数据压缩到 [0, 1] 区间，保留相对关系。
    """
    arr = np.asarray(values, dtype=float)
    vmin = np.min(arr)
    vmax = np.max(arr)
    if vmax == vmin:
        return np.zeros_like(arr)
    return (arr - vmin) / (vmax - vmin)
