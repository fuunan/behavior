"""
非参数检验模块 —— Mann-Whitney U / Wilcoxon 符号秩 / Kruskal-Wallis
对标 GraphPad Prism 的非参数检验工作流
"""

import numpy as np
from scipy import stats as scipy_stats
from .base import StatsResult, StatsChecker


def mann_whitney_u(data1: np.ndarray, data2: np.ndarray,
                   name1="Group 1", name2="Group 2") -> StatsResult:
    """
    Mann-Whitney U 检验（独立样本非参数检验）
    等价于独立样本 t 检验的非参数版本，不要求正态分布假设

    Parameters:
    -----------
    data1, data2 : 两组数据
    name1, name2 : 分组名称

    Returns:
    --------
    StatsResult
    """
    n1, n2 = len(data1), len(data2)
    if n1 < 2 or n2 < 2:
        return StatsResult(
            method=f"Mann-Whitney U: {name1} vs {name2}",
            test_statistic=np.nan,
            p_value=np.nan,
            significance="ns",
            summary="样本量不足，无法进行 Mann-Whitney U 检验",
        )

    # Mann-Whitney U 检验
    u_stat, p_value = scipy_stats.mannwhitneyu(data1, data2, alternative='two-sided')

    # 描述性统计
    med1 = np.median(data1)
    med2 = np.median(data2)
    q1_1, q3_1 = np.percentile(data1, [25, 75])
    q1_2, q3_2 = np.percentile(data2, [25, 75])
    iqr1 = q3_1 - q1_1
    iqr2 = q3_2 - q1_2

    # 前提条件检验
    checker = StatsChecker()
    normality = checker.check_normality([data1, data2])

    # 构建摘要
    lines = [
        "=== Mann-Whitney U Test ===",
        f"Comparison: {name1} vs {name2}",
        "",
        f"  Group            N     Median   IQR",
        f"  {name1:<15} {n1:>5}  {med1:>7.3f}  {iqr1:>7.3f}",
        f"  {name2:<15} {n2:>5}  {med2:>7.3f}  {iqr2:>7.3f}",
        "",
        f"  U = {u_stat:.4f}",
        f"  p = {p_value:.6f}  {StatsResult.p_to_significance(p_value)}",
        "",
        "=== Assumption Checks ===",
        f"  Normality ({name1}): {normality['Group_0'].interpretation}",
        f"  Normality ({name2}): {normality['Group_1'].interpretation}",
        f"  (Mann-Whitney U 不要求正态分布)",
    ]

    return StatsResult(
        method=f"Mann-Whitney U: {name1} vs {name2}",
        test_statistic=round(float(u_stat), 4),
        p_value=round(float(p_value), 6),
        significance=StatsResult.p_to_significance(p_value),
        assumptions={
            "normality": {
                name1: normality["Group_0"].__dict__,
                name2: normality["Group_1"].__dict__,
            },
        },
        summary="\n".join(lines),
    )


def wilcoxon_signed_rank(data1: np.ndarray, data2: np.ndarray,
                         name1="Before", name2="After") -> StatsResult:
    """
    Wilcoxon 符号秩检验（配对非参数检验）
    等价于配对 t 检验的非参数版本，不要求差值正态分布

    Parameters:
    -----------
    data1, data2 : 两组配对数据（长度必须相等）
    name1, name2 : 分组名称

    Returns:
    --------
    StatsResult
    """
    n = len(data1)
    if n < 3:
        return StatsResult(
            method=f"Wilcoxon Signed-Rank: {name1} vs {name2}",
            test_statistic=np.nan,
            p_value=np.nan,
            significance="ns",
            summary="样本量不足，无法进行 Wilcoxon 符号秩检验",
        )

    if len(data1) != len(data2):
        return StatsResult(
            method=f"Wilcoxon Signed-Rank: {name1} vs {name2}",
            test_statistic=np.nan,
            p_value=np.nan,
            significance="ns",
            summary="配对数据长度不一致",
        )

    # Wilcoxon 符号秩检验
    w_stat, p_value = scipy_stats.wilcoxon(data1, data2)

    # 描述性统计
    diff = data1 - data2
    med1 = np.median(data1)
    med2 = np.median(data2)
    q1_1, q3_1 = np.percentile(data1, [25, 75])
    q1_2, q3_2 = np.percentile(data2, [25, 75])
    iqr1 = q3_1 - q1_1
    iqr2 = q3_2 - q1_2
    med_diff = np.median(diff)
    q1_d, q3_d = np.percentile(diff, [25, 75])
    iqr_diff = q3_d - q1_d

    # 构建摘要
    lines = [
        "=== Wilcoxon Signed-Rank Test ===",
        f"Comparison: {name1} vs {name2}",
        "",
        f"  Group            N     Median   IQR",
        f"  {name1:<15} {n:>5}  {med1:>7.3f}  {iqr1:>7.3f}",
        f"  {name2:<15} {n:>5}  {med2:>7.3f}  {iqr2:>7.3f}",
        "",
        f"  Median of differences = {med_diff:.4f} (IQR = {iqr_diff:.4f})",
        f"  W = {w_stat:.4f}",
        f"  p = {p_value:.6f}  {StatsResult.p_to_significance(p_value)}",
        "",
        f"  (Wilcoxon Signed-Rank 不要求差值正态分布)",
    ]

    return StatsResult(
        method=f"Wilcoxon Signed-Rank: {name1} vs {name2}",
        test_statistic=round(float(w_stat), 4),
        p_value=round(float(p_value), 6),
        significance=StatsResult.p_to_significance(p_value),
        summary="\n".join(lines),
    )


def kruskal_wallis(data: list[np.ndarray], group_names: list[str]) -> StatsResult:
    """
    Kruskal-Wallis H 检验（多组非参数检验）
    等价于单因素 ANOVA 的非参数版本，不要求正态分布和方差齐性
    当显著时自动进行 Dunn 事后检验

    Parameters:
    -----------
    data : 每组数据数组的列表
    group_names : 分组名称列表

    Returns:
    --------
    StatsResult（含 post_hoc Dunn 检验结果）
    """
    valid = [(d, name) for d, name in zip(data, group_names) if len(d) > 0]
    if len(valid) < 2:
        return StatsResult(
            method="Kruskal-Wallis H",
            test_statistic=np.nan,
            p_value=np.nan,
            significance="ns",
            summary="有效数据组不足，无法进行 Kruskal-Wallis 检验",
        )

    valid_data, valid_names = zip(*valid)
    k = len(valid_data)

    # Kruskal-Wallis H 检验
    h_stat, p_value = scipy_stats.kruskal(*valid_data)

    # 描述性统计
    stat_lines = []
    stat_lines.append("=== Kruskal-Wallis Test ===")
    stat_lines.append(f"Groups: {', '.join(valid_names)}")
    stat_lines.append("")
    stat_lines.append(f"  {'Group':<15} {'N':>5} {'Median':>8} {'IQR':>8}")
    for i, (d, name) in enumerate(zip(valid_data, valid_names)):
        n = len(d)
        med = np.median(d)
        q1, q3 = np.percentile(d, [25, 75])
        iqr = q3 - q1
        stat_lines.append(f"  {name:<15} {n:>5} {med:>8.3f} {iqr:>8.3f}")

    sig = StatsResult.p_to_significance(p_value)

    stat_lines.append("")
    stat_lines.append(f"  H({k - 1}) = {h_stat:.4f}")
    stat_lines.append(f"  p = {p_value:.6f}  {sig}")

    # 前提条件检验
    checker = StatsChecker()
    normality = checker.check_normality(list(valid_data), list(valid_names))

    stat_lines.append("")
    stat_lines.append("=== Normality Check (Shapiro-Wilk) ===")
    for name, result in zip(valid_names, normality.values()):
        stat_lines.append(f"  {name}: {result.interpretation}")
    stat_lines.append("  (Kruskal-Wallis 不要求正态分布或方差齐性)")

    # ---- 事后检验（Dunn 检验） ----
    post_hoc = None
    if p_value < 0.05 and k >= 3:
        post_hoc = _dunn_test(list(valid_data), list(valid_names))
        stat_lines.append("")
        stat_lines.append("=== Dunn Post-hoc ===")
        if post_hoc:
            for ph in post_hoc:
                stat_lines.append(
                    f"  {ph['group1']} vs {ph['group2']}: "
                    f"p = {ph['p_value']:.6f}  {ph['significance']}"
                )
        else:
            stat_lines.append("  无法完成 Dunn 事后检验")

    return StatsResult(
        method=f"Kruskal-Wallis H: {' vs '.join(valid_names)}",
        test_statistic=round(float(h_stat), 4),
        p_value=round(float(p_value), 6),
        significance=sig,
        post_hoc=post_hoc,
        assumptions={
            "normality": {
                name: r.__dict__ for name, r in zip(valid_names, normality.values())
            },
        },
        summary="\n".join(stat_lines),
    )


def _dunn_test(data_list: list[np.ndarray], names: list[str]) -> list[dict]:
    """
    手动实现 Dunn 事后检验（Bonferroni 校正）
    基于秩和的非参数多重比较

    Parameters:
    -----------
    data_list : 各组数据数组
    names : 分组名称

    Returns:
    --------
    [{group1, group2, p_value, significance}, ...]
    """
    k = len(data_list)
    if k < 2:
        return []

    # 将所有数据合并并计算秩
    all_data = np.concatenate([d for d in data_list])
    ranks = scipy_stats.rankdata(all_data)

    # 各组秩和
    offsets = np.cumsum([0] + [len(d) for d in data_list[:-1]])
    rank_sums = np.array([
        np.sum(ranks[offsets[i]:offsets[i] + len(data_list[i])])
        for i in range(k)
    ])
    n_i = np.array([len(d) for d in data_list])

    N = np.sum(n_i)

    # 平均秩
    mean_ranks = rank_sums / n_i

    # 各对比较的 z 值
    results = []
    n_pairs = k * (k - 1) / 2
    for i in range(k):
        for j in range(i + 1, k):
            ri, rj = mean_ranks[i], mean_ranks[j]
            ni, nj = n_i[i], n_i[j]

            # Dunn's z 的分子和分母
            se = np.sqrt((N * (N + 1) / 12.0) * (1.0 / ni + 1.0 / nj))
            if se == 0:
                continue

            z = abs(ri - rj) / se

            # 双侧 p 值（正态近似）
            p_raw = 2 * scipy_stats.norm.sf(z)

            # Bonferroni 校正
            p_adj = min(p_raw * n_pairs, 1.0)

            results.append({
                "group1": names[i],
                "group2": names[j],
                "p_value": round(p_adj, 6),
                "significance": StatsResult.p_to_significance(p_adj),
            })

    return results
