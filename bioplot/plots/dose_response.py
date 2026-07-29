"""
剂量反应曲线 —— 四参数 Logistic 非线性拟合
支持：EC50 标注、95% 置信带、Hill Slope 约束
"""

import numpy as np
from scipy.optimize import curve_fit
import traceback
from .base_chart import BaseChart, ChartConfig


class DoseResponse(BaseChart):
    """四参数 Logistic (4PL) 剂量反应曲线"""

    chart_type = "dose_response"
    chart_label = "剂量反应 (Dose-Response)"

    def __init__(self, config: ChartConfig | None = None):
        super().__init__(config)

    @staticmethod
    def _four_param_logistic(x, bottom, top, log_ec50, hill_slope):
        """四参数 Logistic 模型"""
        x = np.asarray(x, dtype=float)  # 确保 float 类型，防止整数负幂报错
        if len(x) == 0:
            return np.array([])
        return bottom + (top - bottom) / (1 + 10**((log_ec50 - x) * hill_slope))

    def do_draw(self, x_data: np.ndarray, y_data: np.ndarray,
                x_label: str = "log[Concentration]",
                y_label: str = "Response",
                fix_top: float | None = None,
                fix_bottom: float | None = None,
                show_ci: bool = True):
        """
        核心绑图逻辑

        Parameters:
        -----------
        x_data : log10(浓度) 值
        y_data : 响应值
        x_label, y_label : 轴标签
        fix_top : 固定 Top 值（None = 自动拟合）
        fix_bottom : 固定 Bottom 值（None = 自动拟合）
        show_ci : 是否显示 95% 置信带
        """
        ax = self.ax
        cfg = self.config

        # ---- 散点 ----
        ax.scatter(x_data, y_data, s=cfg.marker_size * 2,
                   color=cfg.color_palette[0],
                   edgecolors=cfg.marker_edge_color,
                   linewidth=cfg.marker_edge_width, zorder=5,
                   alpha=cfg.scatter_alpha)

        # ---- 拟合 ----
        if len(x_data) >= 4:
            # 初始猜测
            p0 = [
                np.min(y_data),          # bottom
                np.max(y_data),          # top
                np.median(x_data),       # log_ec50
                1.0,                     # hill_slope
            ]

            # 构建约束函数
            def fit_func(x, *params):
                all_params = list(params)
                idx = 0
                p = []

                if fix_bottom is not None:
                    p.append(fix_bottom)
                else:
                    p.append(all_params[idx]); idx += 1

                if fix_top is not None:
                    p.append(fix_top)
                else:
                    p.append(all_params[idx]); idx += 1

                p.append(all_params[idx]); idx += 1  # log_ec50
                p.append(all_params[idx]); idx += 1  # hill_slope

                return self._four_param_logistic(x, *p)

            # 构建初始参数
            init_params = []
            if fix_bottom is None:
                init_params.append(p0[0])
            if fix_top is None:
                init_params.append(p0[1])
            init_params.append(p0[2])  # log_ec50
            init_params.append(p0[3])  # hill_slope

            try:
                popt, pcov = curve_fit(
                    fit_func, x_data, y_data,
                    p0=init_params,
                    maxfev=5000,
                )

                # 提取参数
                idx = 0
                bottom = fix_bottom if fix_bottom is not None else popt[idx]; idx += 1
                top = fix_top if fix_top is not None else popt[idx]; idx += 1
                log_ec50 = popt[idx]; idx += 1
                hill_slope = popt[idx]; idx += 1

                ec50 = 10 ** log_ec50

                # 绑拟合曲线
                x_fit = np.linspace(x_data.min(), x_data.max(), 200)
                y_fit = self._four_param_logistic(
                    x_fit, bottom, top, log_ec50, hill_slope
                )
                ax.plot(x_fit, y_fit, color=cfg.color_palette[1],
                        linewidth=cfg.line_width, zorder=4, label="4PL Fit")

                # 置信带（标准 Delta 方法：Joint Confidence Band）
                if show_ci and pcov is not None:
                    try:
                        # 计算拟合曲线的 Jacobian 矩阵（每行 = 一个 x 点，每列 = 一个参数）
                        # 参数顺序对应 fit_func 中的 free params
                        def jacobian(x, params):
                            """4PL 模型的 Jacobian（对每个自由参数的偏导数）"""
                            idx = 0
                            b = fix_bottom if fix_bottom is not None else params[idx]; idx += 1
                            t = fix_top if fix_top is not None else params[idx]; idx += 1
                            lec = params[idx]; idx += 1
                            hs = params[idx]; idx += 1

                            # 公共中间变量
                            denom = 1 + 10 ** ((lec - x) * hs)
                            numer = t - b
                            dF_dBottom = 1 - 1 / denom  if fix_bottom is None else None
                            dF_dTop = 1 / denom if fix_top is None else None
                            # dF/d(logEC50)
                            ln10 = np.log(10)
                            dF_dLogEC50 = -numer * ln10 * hs * 10 ** ((lec - x) * hs) / denom ** 2
                            # dF/d(HillSlope)
                            dF_dHS = numer * (lec - x) * ln10 * 10 ** ((lec - x) * hs) / denom ** 2

                            # 按 fit_func 参数顺序排列
                            grads = []
                            if fix_bottom is None:
                                grads.append(dF_dBottom)
                            if fix_top is None:
                                grads.append(dF_dTop)
                            grads.append(dF_dLogEC50)
                            grads.append(dF_dHS)
                            return np.column_stack(grads)

                        # 自由参数向量
                        free_params = popt  # 已包含所有自由参数

                        # Jacobian for each x point
                        J = jacobian(x_fit, free_params)  # shape (n_x, n_params)

                        # 预测方差 = J @ pcov @ J^T（逐点取对角线）
                        pred_var = np.sum(J @ pcov * J, axis=1)

                        # t 分布的 95% 临界值（双侧）
                        from scipy.stats import t as t_dist
                        n_params_free = len(popt)
                        df_resid = len(y_data) - n_params_free
                        if df_resid > 0:
                            t_crit = t_dist.ppf(0.975, df_resid)
                        else:
                            t_crit = 1.96  # fallback to normal approx

                        pred_se = np.sqrt(np.maximum(pred_var, 0))
                        ci_half = t_crit * pred_se

                        y_upper = y_fit + ci_half
                        y_lower = y_fit - ci_half

                        ax.fill_between(x_fit, y_lower, y_fit,
                                        color=cfg.color_palette[1],
                                        alpha=cfg.grid_alpha * 0.8, zorder=3,
                                        label='95% CI')
                        ax.fill_between(x_fit, y_fit, y_upper,
                                        color=cfg.color_palette[1],
                                        alpha=cfg.grid_alpha * 0.8, zorder=3)
                    except Exception:
                        import sys
                        print("[DoseResponse] 置信带计算失败:", file=sys.stderr)
                        traceback.print_exc(file=sys.stderr)

                # EC50 标注线
                y_mid = (top + bottom) / 2
                ax.axhline(y=y_mid, color='#888888', linestyle=':', linewidth=1.0, zorder=2)
                ax.axvline(x=log_ec50, color='#888888', linestyle=':', linewidth=1.0, zorder=2)
                ax.plot(log_ec50, y_mid, 'o', color=cfg.color_palette[2],
                        markersize=10, zorder=15)

                # 标注文本
                fit_text = (
                    f"EC50 = {ec50:.2e}\n"
                    f"Top = {top:.2f}\n"
                    f"Bottom = {bottom:.2f}\n"
                    f"Hill = {hill_slope:.2f}"
                )
                ax.text(0.03, 0.97, fit_text,
                        transform=ax.transAxes,
                        ha='left', va='top',
                        fontsize=cfg.font_size - 1,
                        color='#555555',
                        bbox=dict(boxstyle='round,pad=0.4',
                                  facecolor='white', alpha=0.8))

            except Exception:
                import sys
                print("[DoseResponse] 4PL 拟合失败，仅显示散点:", file=sys.stderr)
                traceback.print_exc(file=sys.stderr)

        # ---- 坐标轴 ----
        ax.set_xlabel(x_label, fontsize=cfg.label_size)
        ax.set_ylabel(y_label, fontsize=cfg.label_size)

        if cfg.x_min is None and cfg.x_max is None and len(x_data) > 0:
            x_pad = (x_data.max() - x_data.min()) * 0.08
            ax.set_xlim(x_data.min() - x_pad, x_data.max() + x_pad)
