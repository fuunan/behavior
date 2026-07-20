# 项目版本报告 v0.2.2

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.2.2
> **上一版本**: 0.2.1
> **报告日期**: 2026-07-20
> **更新类型**: 功能更新 (Feature Release)

---

## 一、版本概述

v0.2.2 包含三个主要功能更新：

1. **三箱数据源三目录输入**：解除 `_phase1/2/3` 硬命名约束，支持任意文件名匹配
2. **元数据自动合并**：所有范式的 `indicator.csv` 自动附带 Cage/Sex/Genotype 等分组信息
3. **四分分割空腔室识别**：自动跳过无鼠活动的格子，不再生成空视频

---

## 二、需求一：三目录输入

### 2.1 新增功能

| 功能 | 说明 |
|------|------|
| 模式 A：三目录模式 | 三个独立目录，按**同名 CSV** 跨目录匹配同鼠 |
| 模式 B：单目录模式 | 一个目录，按 `_phase1/2/3` 后缀匹配（兼容旧行为） |
| 目录模式切换 | `复选框` 一键切换 A/B 模式 |
| 独立背景图目录 | 三目录模式下可指定独立背景图目录 |

### 2.2 UI 新增

```
┌─ 三阶段数据源 ──────────────────────────┐
│ Phase 1 CSV: [___________] [浏览]        │
│ Phase 2 CSV: [___________] [浏览]        │
│ Phase 3 CSV: [___________] [浏览]        │
│ 背景图目录:  [___________] [浏览]        │
│ ☑ 三阶段在同一目录下（使用 _phase1/2/3） │
└──────────────────────────────────────────┘
```

### 2.3 Worker 双模式架构

```
ThreeChamberAnalysisWorker
├── __init__(csv_dir_p1, csv_dir_p2=None, csv_dir_p3=None, ...)
│   └── _single_dir_mode = (p2 is None and p3 is None)  # 自动判定
├── _get_3ct_mice()
│   ├── 单目录模式 → _scan_by_suffix()     # 按 *_phase1.csv 扫描
│   └── 三目录模式 → _scan_by_directory_match()  # 三目录交集
└── _do_run()
    ├── 构建 phase_csvs（两种路径策略）
    └── 分析 + 合并（自动传递 meta_csv）
```

---

## 三、需求二：元数据合并

### 3.1 新增通用函数

`common_utils.merge_metadata(df, metadata_csv_path)`:
- 从 `mice_metadata.csv` 读取元数据
- 按 `mouse_id` LEFT JOIN 到分析结果
- 列序输出：`mouse_id → metadata列 → 指标列`
- 无 metadata 文件时返回原 df（完全兼容）

### 3.2 自动传递

所有 `Worker._do_run()` 末尾自动检查 `output_dir/../mice_metadata.csv`：
```python
meta_csv = os.path.join(os.path.dirname(self.output_dir), "mice_metadata.csv")
```

对 `main.py` 调用方零侵入。

### 3.3 输出对比

**v0.2.1 的 `indicator.csv`**：
```
mouse_id,total_dist,velocity,center_time,...
A1,1150.8,3.2,156.2,...
```

**v0.2.2 的 `indicator.csv`**（有 metadata 时）：
```
mouse_id,Cage,Number,Sex,Genotype,Treatment,total_dist,velocity,center_time,...
A1,C1,1,M,WT,Saline,1150.8,3.2,156.2,...
```

---

## 四、需求三：四分分割空腔室识别

### 4.1 功能说明

四分分割模式自动检测每个格子是否有老鼠活动，空腔室不生成视频文件。

### 4.2 实现原理

```
_quadrant_has_motion(video_path, x, y, sw, sh)
├── 采样 20 帧（每 15 帧取一帧）
├── 逐帧灰度图 absdiff → 中位数
├── 中位数 > 3.0 → 有运动（保留）
└── 中位数 ≤ 3.0 → 无运动（跳过）
```

### 4.3 用户体验

- **完全无感知**：分割完成后自动不含空腔室视频
- **进度提示**：显示如 `"4格剩3格，跳过G1_4"`
- **mouse_id 列表**：SplitWorker 只发射有鼠的 ID

---

## 五、文件变更

| 文件 | 变更类型 | 内容 |
|------|----------|------|
| `common_utils.py` | +105行 | 新增 `merge_metadata()` + `_quadrant_has_motion()` + split 空腔检测 |
| `common_workers.py` | ±6行 | SplitWorker 适配新返回值 + 跳过提示 |
| `of_plugin.py` | ±6行 | `combine_of_results()` 新增 `meta_csv` 参数 + Worker 传递 |
| `nor_plugin.py` | ±6行 | `combine_nor_results()` 同理 |
| `epm_plugin.py` | ±9行 | `combine_epm_results()` 同理 |
| `three_chamber_plugin.py` | ~60行重写 | Worker 双模式构造 + 双 `_get_3ct_mice` 实现 |
| `main.py` | +70行 | 新增 `_build_3ct_data_source()` + `_on_3ct_dir_mode_changed()` + 重写 `_run_3ct_analysis()` |

---

## 六、兼容性

| 场景 | 行为 |
|------|------|
| 勾选"同目录" + 填 P1 | = v0.2.1 单目录行为 |
| 不勾选 + 填三个目录 | = 新三目录行为 |
| `mice_metadata.csv` 不存在 | = v0.2.1 输出（无元数据列） |
| OF/NOR/EPM 分析 | `indicator.csv` 自动增加元数据列 |
| 正常4格视频 | 运动检测通过，行为不变 |
| 空腔室格子 | 自动跳过，不生成视频 |

---

## 七、更新日志

```
v0.2.2 (2026-07-20)
  - [feat] 三箱 Worker 支持三目录输入模式（同名文件跨目录匹配）
  - [feat] 新增三阶段数据源 UI 面板（独立目录选择 + 模式切换）
  - [feat] 新增 merge_metadata() 通用元数据合并函数
  - [feat] indicator.csv 自动合并 mice_metadata.csv 的分组列
  - [feat] 四分分割自动检测空腔室，跳过无鼠格子
  - [feat] SplitWorker 进度提示空腔室跳过信息
  - [fix] 旧单目录模式完全保留（勾选复选框即兼容）
```

---

*本文档随项目迭代持续更新。版本号规则：主版本号.次版本号.修订号 (Semantic Versioning 2.0)*
