# 项目版本报告 v0.2.0

> **项目名称**: 动物行为学分析平台 (Animal Behavior Analysis Platform)
> **版本号**: 0.2.0
> **上一版本**: 0.1.0
> **报告日期**: 2026-07-20
> **运行环境**: Python 3.10+ / Windows / PySide6

---

## 一、版本概述

v0.2.0 新增**三箱社交实验 (Three-Chamber Social Test, 3CT)** 模块的完整支持。三箱实验是神经科学领域评估小鼠社交能力 (Sociability) 和社交新奇偏好 (Social Novelty Preference) 的金标准范式。

本版本同步修复了代码组织：将版本报告统一归档至 `doc/versions/` 目录。

---

## 二、新增功能

### 2.1 三箱社交实验 (3CT) 模块

| 功能 | 状态 | 说明 |
|------|------|------|
| 文件名解析扩展 | ✅ 完成 | `parse_filename()` 支持 `phase1/phase2/phase3` 后缀 |
| 三阶段腔室分类 | ✅ 完成 | 左/中/右腔室逐帧判定（含 outside 兜底） |
| 交互区分类 | ✅ 完成 | 左/右网杯周围交互区判定（与腔室判定独立） |
| 逐只标定面板 | ✅ 完成 | 4 个矩形标定 + 社交侧下拉框 + 比例尺 + 状态指示灯 |
| Phase 1 适应期指标 | ✅ 完成 | 各腔室时间/距离/速度/进入次数、交互区时间、不动时间 |
| Phase 2 社交能力指标 | ✅ 完成 | 社交/空杯腔室指标 + SI 社交偏好指数 + 进入次数 |
| Phase 3 新奇偏好指标 | ✅ 完成 | 新奇/熟悉腔室指标 + NPI 新奇偏好指数 + 进入次数 |
| 质量控制标记 | ✅ 完成 | 低活动量 / 社交探索不足 / 新奇探索不足 |
| 轨迹图 | ✅ 完成 | 三腔室分色轨迹（红=左/蓝=右/绿=中），含交互区边界 |
| 热力图 | ✅ 完成 | JET colormap 热力叠加，白色区域边界 |
| 结果汇总 | ✅ 完成 | `indicator.csv`(全指标) + `3CT_summary.csv`(SI/NPI + 质控) |

### 2.2 实验流程（三阶段）

```
Phase 1 — 适应期 (Habituation)    : 10 min → 基线活动水平
Phase 2 — 社交期 (Sociability)    : 10 min → 社交趋近行为（SI > 0.2 为正常）
Phase 3 — 新奇偏好期 (Social Novelty) : 10 min → 社交新奇偏好（NPI > 0.2 为正常）
```

### 2.3 核心公式

- **社交偏好指数**: `SI = (T_social_zone − T_empty_zone) / (T_social_zone + T_empty_zone)`，正常 > 0.2
- **新奇偏好指数**: `NPI = (T_novel_zone − T_familiar_zone) / (T_novel_zone + T_familiar_zone)`，正常 > 0.2

---

## 三、文件变更

### 3.1 新增文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `three_chamber_plugin.py` | 554 | 三箱分析核心：腔室/交互区分类、指标计算、可视化、Worker线程 |

### 3.2 修改文件

| 文件 | 变更 | 说明 |
|------|------|------|
| `common_utils.py` | +1 行 | `parse_filename()` 增加 `phase1/phase2/phase3` 识别 |
| `main.py` | +168 行 | 3CT 标定操作面板、标定构建/加载/保存、分析入口与结果汇总 |

### 3.3 未修改文件

| 文件 | 说明 |
|------|------|
| `common_workers.py` | 分割/追踪流程不变，无需修改 |
| `of_plugin.py` | 无变更 |
| `nor_plugin.py` | 无变更 |
| `epm_plugin.py` | 无变更 |

---

## 四、架构变更

### 4.1 新增模块

```
three_chamber_plugin.py                   # [新增]
├── _classify_chamber()                   # 腔室分类 (left/center/right/outside)
├── _classify_interaction_zone()          # 交互区分类 (left_zone/right_zone/none)
├── _compute_phase_metrics()              # 单阶段全量指标计算
├── analyze_one_mouse_3ct()               # 单只小鼠三阶段全量分析
├── _draw_3ct_route()                     # 轨迹图绘制
├── _draw_3ct_heatmap()                   # 热力图绘制
├── combine_3ct_results()                 # 结果合并 → indicator.csv + 3CT_summary.csv
└── ThreeChamberAnalysisWorker(QThread)   # 后台分析线程
```

### 4.2 数据流

```
原始视频(含phase后缀) → Tab1 Split → {mouse}_phase1/2/3.mp4
  → Tab2 Track → {mouse}_phase1/2/3.csv + {mouse}_phase1/2/3.png
  → Tab3 标定 (画腔室/交互区/社交侧) → 3ct_calibrations/{mouse}.json
  → Tab3 分析 → analyzed/{mouse}_all.csv + _phaseN_sep.csv + route/heatmap PNG
  → analyzed/indicator.csv + analyzed/3CT_summary.csv
```

### 4.3 标定数据结构

```json
{
  "left_chamber":  {"x1": 100, "y1": 200, "x2": 300, "y2": 500},
  "right_chamber": {"x1": 500, "y1": 200, "x2": 700, "y2": 500},
  "left_zone":     {"x1": 280, "y1": 220, "x2": 320, "y2": 300},
  "right_zone":    {"x1": 480, "y1": 220, "x2": 520, "y2": 300},
  "social_side":   "left",
  "pixel2cm":      0.0234,
  "arena":         {"x1": 100, "y1": 200, "x2": 700, "y2": 500}
}
```

---

## 五、代码统计

| 文件 | 行数 | 职责 |
|------|------|------|
| `main.py` | 1825 | 主窗口 + 三标签页 + 掩膜对话框 + 3CT UI |
| `common_utils.py` | 362 | 图像IO、文件名解析、视频裁剪/追踪核心 |
| `common_workers.py` | 182 | 后台工作线程 |
| `of_plugin.py` | 878 | 旷场分析 + 遗留UI |
| `nor_plugin.py` | 1567 | NOR分析 + 自动检测 + 模型训练 + 遗留UI |
| `epm_plugin.py` | 1044 | EPM分析 + 掩膜生成 + 遗留UI |
| `three_chamber_plugin.py` | **554** | **三箱社交分析（新增）** |
| **总计** | **~6412** | 较 v0.1.0 (~5700行) 新增约 700 行 |

---

## 六、已知问题 (延续自 v0.1.0)

1. **代码重复**: `MovableRect` 类在 `main.py`, `of_plugin.py`, `nor_plugin.py`, `epm_plugin.py` 中各有独立副本，功能高度相似但细节有差异。
2. **遗留代码**: `OFPlugin`, `NORPlugin`, `EPMPlugin` 类保留了完整的旧版 UI 逻辑，但 v2 已不再调用。
3. **路径管理分散**: 多个路径变量分散在各处，缺乏统一的路径管理器。
4. **中文路径**: `cv2.VideoCapture` / `cv2.VideoWriter` 等 API 的中文路径兼容性尚未完全覆盖。

---

## 七、未来规划

| 优先级 | 规划内容 | 目标版本 |
|--------|----------|----------|
| 高 | 清理遗留 Plugin 类重复代码，统一 MovableRect | 0.3.0 |
| 高 | 抽象 PathManager 统一管理所有 I/O 路径 | 0.3.0 |
| 高 | 解决视频 API 中文路径兼容性 | 0.3.0 |
| 中 | 添加 Y 迷宫、水迷宫等新范式支持 | 0.4.0 |
| 中 | 统计检验模块（t-test, ANOVA 自动报告） | 0.4.0 |
| 低 | matplotlib 交互式图表替代 OpenCV 绑图 | 0.5.0 |

---

## 八、文件目录结构

```
BehaviorApp/
├── main.py
├── common_utils.py
├── common_workers.py
├── of_plugin.py
├── nor_plugin.py
├── epm_plugin.py
├── three_chamber_plugin.py         # [v0.2.0 新增]
├── requirements.txt
├── run.bat
├── build_exe.bat
└── doc/
    ├── VERSION_0.2.0_UPDATE_GUIDE.md
    └── versions/                    # [v0.2.0 新增] 版本报告归档目录
        ├── VERSION_0.1.0.md
        └── VERSION_0.2.0.md         # [本文件]
```

---

*本文档随项目迭代持续更新。版本号规则：主版本号.次版本号.修订号 (Semantic Versioning 2.0)*
