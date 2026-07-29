"""
测试 4PL 剂量反应曲线拟合
"""
import numpy as np
from bioplot.plots.dose_response import DoseResponse
from bioplot.plots.base_chart import ChartConfig


class Test4PLFitting:
    """四参数 Logistic 拟合测试"""

    @staticmethod
    def _make_synthetic_data(
        bottom=0.1, top=1.0, log_ec50=0.0, hill=1.0,
        noise=0.02, n=10,
    ):
        """生成合成剂量反应数据"""
        rng = np.random.default_rng(42)
        x = np.linspace(-2, 2, n)
        y_true = bottom + (top - bottom) / (1 + 10 ** ((log_ec50 - x) * hill))
        y = y_true + rng.normal(0, noise, n)
        return x, y, bottom, top, log_ec50, hill

    def test_4pl_function(self):
        """4PL 函数在极端值处正确"""
        # hill=1, bottom=0, top=100, logEC50=0:
        # x → -∞: 分母→∞, y → bottom(0)
        # x → +∞: 分母→1, y → top(100)
        # x = EC50(=0): y = (top+bottom)/2 = 50
        y_low = DoseResponse._four_param_logistic(np.array([-100]), 0, 100, 0, 1)
        assert y_low[0] < 1  # 逼近 bottom=0
        y_high = DoseResponse._four_param_logistic(np.array([100]), 0, 100, 0, 1)
        assert y_high[0] > 99  # 逼近 top=100
        # x = EC50: y = (top+bottom)/2
        y_mid = DoseResponse._four_param_logistic(np.array([0]), 0, 100, 0, 1)
        assert abs(y_mid[0] - 50) < 1

    def test_fitting_recovers_parameters(self):
        """拟合应恢复真实参数（低噪声）"""
        x, y, b, t, lec, hs = self._make_synthetic_data(noise=0.005)
        chart = DoseResponse(ChartConfig())
        chart.fig, chart.ax = None, None  # 纯数学测试，不需要 Figure

        # 直接测试拟合逻辑
        from scipy.optimize import curve_fit

        p0 = [np.min(y), np.max(y), np.median(x), 1.0]
        popt, _ = curve_fit(
            DoseResponse._four_param_logistic, x, y,
            p0=p0, maxfev=5000,
        )
        bottom_fit, top_fit, lec_fit, hs_fit = popt

        assert abs(bottom_fit - b) < 0.15
        assert abs(top_fit - t) < 0.15
        assert abs(lec_fit - lec) < 0.5
        assert abs(hs_fit - hs) < 1.0

    def test_fix_top_bottom(self):
        """固定 top/bottom 参数测试"""
        x, y, b, t, lec, hs = self._make_synthetic_data(noise=0.01)

        def fit_func(x, *params):
            all_p = list(params)
            idx = 0
            p = [0.0, 1.0]  # fix_bottom=0, fix_top=1
            p.append(all_p[idx]); idx += 1
            p.append(all_p[idx]); idx += 1
            return DoseResponse._four_param_logistic(x, *p)

        from scipy.optimize import curve_fit
        popt, _ = curve_fit(fit_func, x, y, p0=[0.0, 1.0], maxfev=5000)
        assert abs(popt[0] - lec) < 0.5  # log_ec50 接近真实值
        assert abs(popt[1] - hs) < 1.0
