"""
GroupedData —— 标准化的多列分组数据结构

所有图表类型共享此数据结构。数据模块负责构建 GroupedData，
各图表独立消费，实现各自的多系列渲染逻辑。

比较：
  - Prism: Grouped table (分类型+分系列)
  - ggplot2: aes(x=cat, y=value, fill=series)
  - Seaborn: hue 参数自动分组
"""

from dataclasses import dataclass, field
import numpy as np


@dataclass
class GroupedData:
    """
    标准分组数据结构

    结构：
      categories  = ["Control", "DrugA", "DrugB"]   — X轴标签
      series_labels = ["Weight", "Height"]           — 数据系列名
      values[c][s] = np.ndarray                     — 第c类第s系列的值

    使用方式：
      # 柱状图/箱线图：按类别分组
      for ci, cat in enumerate(data.categories):
          for si in range(data.n_series):
              bars = data.values[ci][si]  # 第 ci 类第 si 系列的柱

      # 折线图：按系列分线
      for si in range(data.n_series):
          line_points = [data.values[ci][si] for ci in range(data.n_categories)]
    """

    categories: list[str] = field(default_factory=list)
    series_labels: list[str] = field(default_factory=list)
    values: list = field(default_factory=list)   # values[cat_i][series_j] = np.ndarray
    is_wide_format: bool = False  # True = 宽格式（每列独立组），False = groupby

    # ---- 便捷属性 ----

    @property
    def n_categories(self) -> int:
        return len(self.categories)

    @property
    def n_series(self) -> int:
        return len(self.series_labels)

    @property
    def is_single_series(self) -> bool:
        return self.n_series <= 1

    @property
    def is_multi_series(self) -> bool:
        return self.n_series > 1

    @property
    def is_empty(self) -> bool:
        return self.n_categories == 0

    # ---- 工厂方法 ----

    @classmethod
    def from_wide_format(cls, data: list[np.ndarray], group_names: list[str]) -> "GroupedData":
        """
        从宽格式（每列=一组）构建

        Parameters:
          data[i] = np.ndarray — 第 i 组的值
          group_names — 组名列表

        Returns: 单系列 GroupedData（n_series = 1，series_labels=['Value']）
        """
        values = [[d.astype(float)] for d in data]  # 确保数值类型
        return cls(
            categories=list(group_names),
            series_labels=["Value"],
            values=values,
            is_wide_format=True,
        )

    @classmethod
    def from_groupby(cls, categories: list[str], series_labels: list[str],
                     values: list) -> "GroupedData":
        """
        从 groupby 聚合结果构建

        Parameters:
          categories — 分组名
          series_labels — 数值列名
          values[ci][si] = np.ndarray
        """
        # 确保所有值为 float64，防止 np.isnan 报错
        safe_values = []
        for cat_vals in values:
            safe_cat = [np.asarray(v, dtype=float) for v in cat_vals]
            safe_values.append(safe_cat)
        return cls(
            categories=list(categories),
            series_labels=list(series_labels),
            values=safe_values,
            is_wide_format=False,
        )

    # ---- 数据访问 ----

    def as_category_groups(self) -> list[list[np.ndarray]]:
        """按类别分组：values[cat][series] → 适合柱状图/箱线图"""
        return self.values

    def as_series_lines(self) -> list[list[np.ndarray]]:
        """
        按系列分组：每条线 = 跨类别的值

        返回: result[series_i][cat_j] = np.ndarray
        适合折线图（每个系列一条线）
        """
        result = []
        for si in range(self.n_series):
            line = []
            for ci in range(self.n_categories):
                if si < len(self.values[ci]):
                    line.append(self.values[ci][si])
                else:
                    line.append(np.array([]))
            result.append(line)
        return result

    def get_series_labels(self) -> list[str]:
        """获取所有系列标签（单系列时返回空列表）"""
        if self.is_single_series:
            return []
        return self.series_labels

    def get_flat_data(self) -> list[np.ndarray]:
        """扁平化为单系列数据 [np.ndarray per category]（兼容旧代码）"""
        return [self.values[ci][0] for ci in range(self.n_categories)]
