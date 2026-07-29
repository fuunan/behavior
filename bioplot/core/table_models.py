"""
表格数据模型 —— 对标 GraphPad Prism 的 Data Table 概念
当前阶段实现：ColumnTable（多列分组，最常用的生物医学数据类型）
数据底层用 pandas DataFrame 存储
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass, field


@dataclass
class ColumnTable:
    """
    多列分组数据表

    典型数据布局（在 DataFrame 中）：
        Control   Treatment_A   Treatment_B
    0      1.2           2.3           3.1
    1      1.5           2.8           2.9
    2      0.9           2.1           3.4

    每列 = 一个实验分组，每行 = 一个生物学重复
    """
    name: str = "Data 1"
    df: pd.DataFrame = field(default_factory=lambda: pd.DataFrame())
    group_names: list = field(default_factory=list)  # 列名列表 = 分组名

    # ---- 工厂方法 ----

    @classmethod
    def from_default(cls, name="Data 1", groups=("Control", "Treatment"),
                     replicates=3):
        """创建带示例数据的表格"""
        data = {}
        for g in groups:
            data[g] = [np.nan] * replicates
        df = pd.DataFrame(data)
        return cls(name=name, df=df, group_names=list(groups))

    @classmethod
    def from_dataframe(cls, df: pd.DataFrame, name="Imported Data"):
        """从已有 DataFrame 导入"""
        return cls(name=name, df=df, group_names=list(df.columns))

    # ---- 属性 ----

    @property
    def n_groups(self) -> int:
        return len(self.group_names)

    @property
    def n_replicates(self) -> int:
        return len(self.df)

    @property
    def is_empty(self) -> bool:
        return self.df.empty or self.df.isna().all().all()

    # ---- 数据操作 ----

    def get_column_data(self, col_name: str) -> np.ndarray:
        """获取某列的有效数据（去除 NaN）"""
        series = self.df[col_name].dropna()
        return series.values

    def get_all_data(self) -> list[np.ndarray]:
        """获取所有列的有效数据列表"""
        return [self.get_column_data(col) for col in self.group_names]

    def get_statistics(self) -> pd.DataFrame:
        """
        计算每列的描述性统计
        返回：mean, SD, SEM, N
        """
        rows = []
        for col in self.group_names:
            vals = self.get_column_data(col)
            n = len(vals)
            if n == 0:
                rows.append({"Group": col, "N": 0, "Mean": np.nan,
                             "SD": np.nan, "SEM": np.nan})
            else:
                rows.append({
                    "Group": col,
                    "N": n,
                    "Mean": np.mean(vals),
                    "SD": np.std(vals, ddof=1),
                    "SEM": np.std(vals, ddof=1) / np.sqrt(n),
                })
        return pd.DataFrame(rows)

    def add_group(self, name: str, n_replicates: int = 3):
        """添加新分组列，自动对齐 DataFrame 行数"""
        needed_rows = max(n_replicates, self.n_replicates)
        # 先调整行数（如果需要更多行，先扩展 DataFrame）
        if needed_rows > self.n_replicates:
            self.set_replicates(needed_rows)
        self.df[name] = [np.nan] * self.n_replicates
        if name not in self.group_names:
            self.group_names.append(name)

    def remove_group(self, name: str):
        """移除分组列"""
        if name in self.group_names:
            self.group_names.remove(name)
            self.df = self.df.drop(columns=[name])

    def set_replicates(self, n: int):
        """调整重复数（行数）"""
        current = self.n_replicates
        if n > current:
            # 增加行
            new_rows = pd.DataFrame(
                [[np.nan] * self.n_groups] * (n - current),
                columns=self.group_names
            )
            self.df = pd.concat([self.df, new_rows], ignore_index=True)
        elif n < current:
            # 减少行
            self.df = self.df.iloc[:n]

    # ---- 序列化 ----

    def to_dict(self) -> dict:
        """序列化为字典，NaN → None（兼容 JSON）"""
        # 先替换 NaN 为 None，再转字典
        clean = self.df.where(self.df.notna(), None)
        # 确保 None 不被 pandas 自动转回 NaN（对 float 列显式转为 object）
        data_dict = {}
        for col in clean.columns:
            vals = clean[col].tolist()
            data_dict[col] = [None if (isinstance(v, float) and pd.isna(v)) or v is None else v for v in vals]
        return {
            "name": self.name,
            "groups": self.group_names,
            "data": data_dict,
        }
