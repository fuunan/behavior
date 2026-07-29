"""
方差分析模块 —— 单因素 ANOVA + Tukey HSD 事后检验
"""

import numpy as np
from scipy import stats as scipy_stats
from .base import StatsResult, StatsChecker


def one_way_anova(data: list[np.ndarray], group_names: list[str]) -> StatsResult:
    """
    单因素 Welch ANOVA（不假设方差齐）

    Parameters:
    -----------
    data : 每组数据数组的列表
    group_names : 分组名称列表

    Returns:
    --------
    StatsResult（含 post_hoc）
    """
    n_groups = len(data)
    valid = [(d, name) for d, name in zip(data, group_names) if len(d) > 0]

    if len(valid) < 2:
        return StatsResult(
            method="One-way ANOVA",
            test_statistic=np.nan,
            p_value=np.nan,
            significance="ns",
            summary="有效数据组不足，无法进行 ANOVA",
        )

    valid_data, valid_names = zip(*valid)

    # 描述性统计
    stat_lines = []
    stat_lines.append("=== One-way ANOVA ===")
    stat_lines.append(f"Groups: {', '.join(valid_names)}")
    stat_lines.append("")
    stat_lines.append(f"  {'Group':<15} {'N':>5} {'Mean':>8} {'SD':>8} {'SEM':>8}")
    for i, (d, name) in enumerate(zip(valid_data, valid_names)):
        n = len(d)
        m = np.mean(d)
        s = np.std(d, ddof=1)
        sem = s / np.sqrt(n)
        stat_lines.append(f"  {name:<15} {n:>5} {m:>8.3f} {s:>8.3f} {sem:>8.3f}")

    # Welch ANOVA（不假设方差齐）
    n_all = np.array([len(d) for d in valid_data])
    k = len(valid_data)

    # 手动 Welch ANOVA 计算
    means = np.array([np.mean(d) for d in valid_data])
    vars_ = np.array([np.var(d, ddof=1) for d in valid_data])
    weights = n_all / vars_

    grand_mean = np.sum(weights * means) / np.sum(weights)

    # SS_between (weighted)
    ss_between = np.sum(weights * (means - grand_mean)**2)
    ms_between = ss_between / (k - 1)

    # Lambda（Welch 校正因子）
    lambda_factor = np.sum((1 - weights / np.sum(weights))**2 / (n_all - 1))

    # Welch F
    F_stat = ms_between / (1 + 2 * (k - 2) * lambda_factor / (k**2 - 1))
    df1 = k - 1
    # 保护：lambda_factor 为 0（完美均衡设计）时使用标准 ANOVA 自由度
    if lambda_factor > 0:
        df2 = (k**2 - 1) / (3 * lambda_factor)
    else:
        df2 = float(np.sum(n_all) - k)  # 退化为标准 ANOVA 残差自由度

    p_value = 1 - scipy_stats.f.cdf(F_stat, df1, df2) if F_stat >= 0 else 1.0

    # η² 效应量
    ss_total = np.sum([np.sum((d - grand_mean)**2) for d in valid_data])
    eta_sq = ss_between / ss_total if ss_total > 0 else 0

    sig = StatsResult.p_to_significance(p_value)

    stat_lines.append("")
    stat_lines.append(f"  F({df1:.1f}, {df2:.1f}) = {F_stat:.4f}")
    stat_lines.append(f"  p = {p_value:.6f}  {sig}")
    stat_lines.append(f"  η² = {eta_sq:.4f}")

    # 前提条件
    checker = StatsChecker()
    normality = checker.check_normality(list(valid_data), list(valid_names))

    stat_lines.append("")
    stat_lines.append("=== Normality Check (Shapiro-Wilk) ===")
    for name, result in zip(valid_names, normality.values()):
        stat_lines.append(f"  {name}: {result.interpretation}")

    # ---- 事后检验（Tukey HSD） ----
    post_hoc = None
    if p_value < 0.05 and k >= 2:
        try:
            import scikit_posthocs as sp
            import pandas as pd

            # 拼接数据为 DataFrame 格式（新版 API）
            all_values = np.concatenate([d for d in valid_data])
            group_labels = np.concatenate([
                np.full(len(d), name) for d, name in zip(valid_data, valid_names)
            ])
            df_posthoc = pd.DataFrame({"value": all_values, "group": group_labels})
            tukey = sp.posthoc_tukey(df_posthoc, val_col="value", group_col="group")
            # 只提取上三角（不重复的比较对）
            post_hoc = []
            for i in range(k):
                for j in range(i + 1, k):
                    p = tukey.iloc[i, j]
                    if isinstance(p, (int, float)):
                        post_hoc.append({
                            "group1": valid_names[i],
                            "group2": valid_names[j],
                            "p_value": round(float(p), 6),
                            "significance": StatsResult.p_to_significance(float(p)),
                        })

            stat_lines.append("")
            stat_lines.append("=== Tukey HSD Post-hoc ===")
            for ph in post_hoc:
                stat_lines.append(
                    f"  {ph['group1']} vs {ph['group2']}: "
                    f"p = {ph['p_value']:.6f}  {ph['significance']}"
                )
        except ImportError:
            # 备用手动实现 Tukey HSD（不依赖 scikit-posthocs）
            post_hoc = _manual_tukey_hsd(list(valid_data), list(valid_names))
            stat_lines.append("")
            stat_lines.append("=== Tukey HSD Post-hoc (manual) ===")
            for ph in post_hoc:
                stat_lines.append(
                    f"  {ph['group1']} vs {ph['group2']}: "
                    f"p = {ph['p_value']:.6f}  {ph['significance']}"
                )

    return StatsResult(
        method=f"One-way ANOVA: {' vs '.join(valid_names)}",
        test_statistic=round(F_stat, 4),
        p_value=round(p_value, 6),
        significance=sig,
        effect_size=round(eta_sq, 4),
        post_hoc=post_hoc,
        assumptions={
            "normality": {name: r.__dict__ for name, r in zip(valid_names, normality.values())},
        },
        summary="\n".join(stat_lines),
    )


def _manual_tukey_hsd(data_list: list[np.ndarray], names: list[str]) -> list[dict]:
    """
    手动实现 Tukey HSD 事后检验（不依赖 scikit-posthocs）
    使用 Studentized Range 分布的近似方法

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

    means = np.array([np.mean(d) for d in data_list])
    ns = np.array([len(d) for d in data_list])

    # 计算 MSE（组内均方）
    sse = 0.0
    df_error = 0
    for d, m in zip(data_list, means):
        sse += np.sum((d - m) ** 2)
        df_error += len(d) - 1

    if df_error <= 0:
        return []

    mse = sse / df_error

    # 计算每对的 q 统计量和 p 值
    results = []
    for i in range(k):
        for j in range(i + 1, k):
            ni, nj = ns[i], ns[j]
            se = np.sqrt(mse * (1.0 / ni + 1.0 / nj))
            if se == 0:
                continue
            q = abs(means[i] - means[j]) / se

            # 使用 studentized range 的近似分布（scipy 的 t 分布上尾近似）
            # q ~ sqrt(2) * t 的近似关系（保守估计）
            t_stat = q / np.sqrt(2)
            # 使用 t 分布做 Bonferroni-corrected 近似
            n_comparisons = k * (k - 1) / 2
            from scipy.stats import t as t_dist
            raw_p = 2 * t_dist.sf(t_stat, df_error)
            p_adj = min(raw_p * n_comparisons, 1.0)

            results.append({
                "group1": names[i],
                "group2": names[j],
                "p_value": round(p_adj, 6),
                "significance": StatsResult.p_to_significance(p_adj),
            })

    return results
