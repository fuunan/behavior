"""
主题管理器 —— 统一管理视觉风格预设（颜色 + 字体 + 坐标轴 + Figure）
所有预设都通过 Theme 对象表达，不再有独立的色板系统
"""

import json
from pathlib import Path
from dataclasses import dataclass, field


# ============================================================
# 内置色板预设（纯颜色方案，附带默认视觉样式）
# 参考：Wong (2011) Nature Methods; Okabe-Ito 色盲友好配色
# ============================================================
_BUILTIN_PALETTE_THEMES = [
    {
        "name": "BioPlot 默认",
        "description": "默认科研配色，色彩鲜明、区分度高",
        "palette": ["#E64B35", "#4DBBD5", "#00A087", "#3C5488",
                     "#F39B7F", "#8491B4", "#91D1C2", "#DC0000"],
    },
    {
        "name": "Nature Wong (色盲友好)",
        "description": "Nature Methods 推荐的色盲友好配色",
        "palette": ["#E69F00", "#56B4E9", "#009E73", "#F0E442",
                     "#0072B2", "#D55E00", "#CC79A7", "#000000"],
    },
    {
        "name": "Science 期刊配色",
        "description": "Science 期刊经典红蓝绿配色，广泛用于科研图表",
        "palette": ["#D62728", "#1F77B4", "#2CA02C", "#9467BD",
                     "#8C564B", "#E377C2", "#7F7F7F", "#BCBD22"],
    },
    {
        "name": "Cell 期刊风格",
        "description": "Cell 系列期刊偏好的蓝黄红配色",
        "palette": ["#3B9AB2", "#EBCC2A", "#F21A00", "#78B7C5",
                     "#E1AF00", "#ABDDDE", "#046C9A", "#E6A1A1"],
    },
    {
        "name": "柔和粉彩",
        "description": "低饱和度粉彩色调，适合海报展示",
        "palette": ["#FFB3BA", "#FFDFBA", "#FFFFBA", "#BAFFC9",
                     "#BAE1FF", "#D4BAFF", "#FFBAED", "#BAE1D0"],
    },
    {
        "name": "冷色调",
        "description": "蓝绿冷色渐变，适合海洋/地球科学主题",
        "palette": ["#0D3B66", "#1B4965", "#2E86AB", "#5FA8D3",
                     "#62B6CB", "#BEE9E8", "#CAE9FF", "#A3C4F3"],
    },
    {
        "name": "暖色调",
        "description": "红橙暖色为主，适合强调/对比场景",
        "palette": ["#E07A5F", "#F2CC8F", "#81B29A", "#3D405B",
                     "#E63946", "#F1FAEE", "#A8DADC", "#457B9D"],
    },
    {
        "name": "灰度学术",
        "description": "纯灰度配色，适合无需彩印的论文正文",
        "palette": ["#252525", "#525252", "#737373", "#969696",
                     "#BDBDBD", "#D9D9D9", "#F0F0F0", "#FFFFFF"],
    },
    {
        "name": "Nature Reviews 风格",
        "description": "Nature Reviews 系列杂志常用暖色调，色彩饱满",
        "palette": ["#E64B35", "#4DBBD5", "#00A087", "#3C5488",
                     "#F39B7F", "#8491B4", "#91D1C2", "#DC0000"],
    },
    {
        "name": "PLOS ONE 风格",
        "description": "PLOS ONE 期刊推荐蓝橙紫灰配色，对比鲜明",
        "palette": ["#3366CC", "#DC3912", "#FF9900", "#109618",
                     "#990099", "#0099C6", "#DD4477", "#66AA00"],
    },
    {
        "name": "The Lancet 配色",
        "description": "The Lancet 期刊经典红黑灰蓝配色，适合医学图表",
        "palette": ["#E2231A", "#231F20", "#7F7F7F", "#0072B5",
                     "#F39200", "#00A651", "#7D3C98", "#F1C40F"],
    },
    {
        "name": "Cold Spring Harbor 风",
        "description": "冷泉港实验室经典配色，常用于分子生物学图表",
        "palette": ["#377EB8", "#E41A1C", "#4DAF4A", "#984EA3",
                     "#FF7F00", "#A65628", "#F781BF", "#999999"],
    },
]


@dataclass
class Theme:
    """统一的风格预设数据结构 —— 涵盖颜色/字体/坐标轴/线条/标记/图例/误差棒"""

    name: str = "Default"
    version: str = "1.0"
    description: str = ""
    file_path: str = ""
    is_palette_only: bool = False  # True = 仅色板预设（JSON文件主题为False）

    # ======== 颜色 ========
    data_palette: list = field(default_factory=lambda: [
        "#E64B35", "#4DBBD5", "#00A087", "#3C5488",
        "#F39B7F", "#8491B4", "#91D1C2", "#DC0000",
    ])

    # ======== 字体 ========
    font_family: str = "sans-serif"
    font_size: int = 11
    title_size: int = 14
    label_size: int = 12

    # ======== 坐标轴 ========
    axes_facecolor: str = "#FFFFFF"
    axes_edgecolor: str = "#333333"
    spine_width: float = 1.0
    spine_top_visible: bool = False
    spine_right_visible: bool = False
    tick_direction: str = "in"        # in / out / inout
    tick_length: float = 4.0

    # ======== 网格 ========
    grid_visible: bool = True          # Y轴网格
    grid_color: str = "#DDDDDD"
    grid_linestyle: str = "--"         # - / -- / -. / :
    grid_alpha: float = 0.3
    x_grid_visible: bool = False       # X轴网格

    # ======== 画布 ========
    figure_facecolor: str = "#FFFFFF"
    figure_width: float = 6.0
    figure_height: float = 4.5
    dpi: int = 100

    # ======== 主线 ========
    line_width: float = 2.0

    # ======== 个体数据 ========
    individual_alpha: float = 0.3
    individual_line_width: float = 0.8

    # ======== 标记 ========
    marker_style: str = "o"           # o / s / D / ^ / v / < / >
    marker_size: int = 6
    marker_edge_width: float = 0.5
    marker_edge_color: str = "#FFFFFF"

    # ======== 图例 ========
    legend_visible: bool = True
    legend_frame: bool = False
    legend_position: str = "upper right"
    legend_font_size: int = 9

    # ======== 误差棒 ========
    error_cap_size: float = 3.0
    error_line_width: float = 1.0

    def clone(self) -> "Theme":
        return Theme(
            name=self.name, version=self.version, description=self.description,
            file_path=self.file_path, is_palette_only=self.is_palette_only,
            data_palette=list(self.data_palette),
            font_family=self.font_family, font_size=self.font_size,
            title_size=self.title_size, label_size=self.label_size,
            axes_facecolor=self.axes_facecolor, axes_edgecolor=self.axes_edgecolor,
            spine_width=self.spine_width, spine_top_visible=self.spine_top_visible,
            spine_right_visible=self.spine_right_visible,
            tick_direction=self.tick_direction, tick_length=self.tick_length,
            grid_visible=self.grid_visible, grid_color=self.grid_color,
            grid_linestyle=self.grid_linestyle, grid_alpha=self.grid_alpha,
            x_grid_visible=self.x_grid_visible,
            figure_facecolor=self.figure_facecolor, figure_width=self.figure_width,
            figure_height=self.figure_height, dpi=self.dpi,
            line_width=self.line_width,
            individual_alpha=self.individual_alpha,
            individual_line_width=self.individual_line_width,
            marker_style=self.marker_style, marker_size=self.marker_size,
            marker_edge_width=self.marker_edge_width, marker_edge_color=self.marker_edge_color,
            legend_visible=self.legend_visible, legend_frame=self.legend_frame,
            legend_position=self.legend_position, legend_font_size=self.legend_font_size,
            error_cap_size=self.error_cap_size, error_line_width=self.error_line_width,
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name, "version": self.version,
            "description": self.description, "data_palette": self.data_palette,
            "text": {
                "family": self.font_family, "size": self.font_size,
                "title_size": self.title_size, "label_size": self.label_size,
            },
            "axes": {
                "facecolor": self.axes_facecolor, "edgecolor": self.axes_edgecolor,
                "spine_width": self.spine_width,
                "spine_top": self.spine_top_visible,
                "spine_right": self.spine_right_visible,
                "tick_direction": self.tick_direction,
                "tick_length": self.tick_length,
            },
            "grid": {
                "y_visible": self.grid_visible, "color": self.grid_color,
                "linestyle": self.grid_linestyle, "alpha": self.grid_alpha,
                "x_visible": self.x_grid_visible,
            },
            "figure": {
                "facecolor": self.figure_facecolor, "width": self.figure_width,
                "height": self.figure_height, "dpi": self.dpi,
            },
            "lines": {"width": self.line_width},
            "individual": {
                "alpha": self.individual_alpha,
                "line_width": self.individual_line_width,
            },
            "markers": {
                "style": self.marker_style, "size": self.marker_size,
                "edge_width": self.marker_edge_width,
                "edge_color": self.marker_edge_color,
            },
            "legend": {
                "visible": self.legend_visible, "frame": self.legend_frame,
                "position": self.legend_position,
                "font_size": self.legend_font_size,
            },
            "error_bar": {
                "cap_size": self.error_cap_size,
                "line_width": self.error_line_width,
            },
        }

    @classmethod
    def from_dict(cls, data: dict, file_path: str = "") -> "Theme":
        text = data.get("text", {})
        axes = data.get("axes", {})
        grid_cfg = data.get("grid", {})
        figure = data.get("figure", {})
        lines = data.get("lines", {})
        indiv = data.get("individual", {})
        markers = data.get("markers", {})
        legend = data.get("legend", {})
        error_bar = data.get("error_bar", {})

        return cls(
            name=data.get("name", "Unnamed"),
            version=data.get("version", "1.0"),
            description=data.get("description", ""),
            file_path=file_path, is_palette_only=False,
            data_palette=data.get("data_palette", []),
            font_family=text.get("family", "sans-serif"),
            font_size=text.get("size", 11),
            title_size=text.get("title_size", 14),
            label_size=text.get("label_size", 12),
            axes_facecolor=axes.get("facecolor", "#FFFFFF"),
            axes_edgecolor=axes.get("edgecolor", "#333333"),
            spine_width=axes.get("spine_width", 1.0),
            spine_top_visible=axes.get("spine_top", False),
            spine_right_visible=axes.get("spine_right", False),
            tick_direction=axes.get("tick_direction", "in"),
            tick_length=axes.get("tick_length", 4.0),
            grid_visible=grid_cfg.get("y_visible", True),
            grid_color=grid_cfg.get("color", "#DDDDDD"),
            grid_linestyle=grid_cfg.get("linestyle", "--"),
            grid_alpha=grid_cfg.get("alpha", 0.3),
            x_grid_visible=grid_cfg.get("x_visible", False),
            figure_facecolor=figure.get("facecolor", "#FFFFFF"),
            figure_width=figure.get("width", 6.0),
            figure_height=figure.get("height", 4.5),
            dpi=figure.get("dpi", 100),
            line_width=lines.get("width", 2.0),
            individual_alpha=indiv.get("alpha", 0.3),
            individual_line_width=indiv.get("line_width", 0.8),
            marker_style=markers.get("style", "o"),
            marker_size=markers.get("size", 6),
            marker_edge_width=markers.get("edge_width", 0.5),
            marker_edge_color=markers.get("edge_color", "#FFFFFF"),
            legend_visible=legend.get("visible", True),
            legend_frame=legend.get("frame", False),
            legend_position=legend.get("position", "upper right"),
            legend_font_size=legend.get("font_size", 9),
            error_cap_size=error_bar.get("cap_size", 3.0),
            error_line_width=error_bar.get("line_width", 1.0),
        )

    @classmethod
    def from_palette(cls, name: str, palette: list[str],
                     description: str = "") -> "Theme":
        """从色板创建主题（使用默认视觉样式）"""
        return cls(
            name=name,
            description=description,
            is_palette_only=True,
            data_palette=list(palette),
        )


class ThemeManager:
    """统一风格预设管理器 —— 管理所有主题（含色板预设和完整主题）"""

    def __init__(self):
        self._themes: dict[str, Theme] = {}
        self._current: Theme | None = None
        self._presets_dir = Path(__file__).parent.parent / "resources" / "presets"
        self._load_all()

    @property
    def current(self) -> Theme | None:
        return self._current

    @property
    def theme_names(self) -> list[str]:
        """返回所有主题名称（按内置顺序）"""
        return list(self._themes.keys())

    # ---- 加载 ----

    def _load_all(self):
        """加载所有预设：内置色板 + JSON 文件主题"""
        # 1. 先加载内置色板预设
        for entry in _BUILTIN_PALETTE_THEMES:
            theme = Theme.from_palette(
                name=entry["name"],
                palette=entry["palette"],
                description=entry["description"],
            )
            self._themes[theme.name] = theme

        # 2. 再加载 JSON 文件主题（会覆盖同名的色板预设）
        # 自动扫描 resources/presets/ 目录下的所有 .json 文件
        if self._presets_dir.exists():
            for fpath in sorted(self._presets_dir.glob("*.json")):
                self.load_from_file(str(fpath))

    def load_from_file(self, path: str) -> Theme | None:
        """从 JSON 文件加载主题"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            theme = Theme.from_dict(data, file_path=path)
            self._themes[theme.name] = theme  # 覆盖同名色板预设
            return theme
        except Exception as e:
            print(f"[ThemeManager] 加载失败: {path} - {e}")
            return None

    def add_theme(self, theme: Theme):
        """注册/覆盖一个主题"""
        self._themes[theme.name] = theme

    def apply(self, theme_name: str) -> Theme | None:
        """切换到指定主题"""
        theme = self._themes.get(theme_name)
        if theme:
            self._current = theme
        return theme

    def get(self, name: str) -> Theme | None:
        return self._themes.get(name)

    @staticmethod
    def get_default() -> Theme:
        return Theme(name="BioPlot 默认")


# ---- 向后兼容：PALETTES 字典和 get_palette/get_palette_names ----
# 注意：_PALETTES 仅在模块加载时从内置色板构建，JSON 文件主题的色板不会同步。
# 建议统一使用 ThemeManager.get().data_palette 代替 PALETTES 字典。

# 动态构建 PALETTES（从内置色板中提取）
_PALETTES: dict[str, list[str]] = {}
for _entry in _BUILTIN_PALETTE_THEMES:
    _PALETTES[_entry["name"]] = list(_entry["palette"])


def get_palette(name: str) -> list[str]:
    """获取色板（兼容旧接口）"""
    return _PALETTES.get(name, _PALETTES.get("BioPlot 默认", []))


def get_palette_names() -> list[str]:
    """获取色板名称（兼容旧接口）"""
    return list(_PALETTES.keys())


# 可变引用，供外部追加"自定义"
PALETTES = _PALETTES
