# 版本 0.2.0 更新指南 — 三箱社交实验模块

> **目标版本**: 0.1.0 → 0.2.0
> **文档类型**: 产品需求 + 架构设计（交付给开发 Agent 的实现规格书）
> **撰写日期**: 2026-07-20

---

## 一、产品概述

### 1.1 什么是三箱社交实验 (Three-Chamber Social Test)

三箱实验是神经科学领域评估小鼠**社交能力 (Sociability)** 和**社交新奇偏好 (Social Novelty Preference)** 的金标准范式。实验装置为长方形箱体，由两个透明隔板分为左/中/右三个腔室，左右腔室内各有一个金属丝网杯（可用于放入刺激鼠）。

### 1.2 实验流程（三阶段）

```
Phase 1 — 适应期 (Habituation)    : 10 min
  ├── 三箱空旷，被试鼠自由探索
  └── 目的：建立基线活动水平

Phase 2 — 社交期 (Sociability)    : 10 min
  ├── 一侧放入社交鼠（Stranger 1，同品系陌生鼠）于网杯中
  ├── 另一侧网杯为空
  └── 目的：评估社交趋近行为（正常鼠偏好社交侧）

Phase 3 — 新奇偏好期 (Social Novelty) : 10 min
  ├── 另一侧（Phase 2 空杯侧）放入陌生鼠（Stranger 2）
  ├── 原社交鼠（Stranger 1）仍在原位 → 变为"熟悉鼠"
  └── 目的：评估社交新奇偏好（正常鼠偏好新鼠侧）
```

### 1.3 社交侧不固定的含义

每次实验时，Phase 2 的社交鼠可能放在左侧或右侧腔室（取决于实验设计或随机化）。因此软件需要**逐只小鼠配置**社交侧。

---

## 二、核心指标设计

### 2.1 每阶段均计算的基础指标

| 指标 | 说明 | 单位 |
|------|------|------|
| 各腔室停留时间 | 左/中/右腔室各停留秒数 | s |
| 各腔室进入次数 | 质心跨入各腔室的次数 | 次 |
| 各腔室运动距离 | 各腔室内累积移动距离 | cm |
| 各腔室平均速度 | 各腔室内平均运动速度 | cm/s |
| 各交互区停留时间 | 左/右网杯周围交互区内的停留时间 | s |
| 总运动距离 | 全场地累积移动距离 | cm |
| 平均速度 | 全场平均运动速度 | cm/s |
| 不动时间 | 速度=0的累积时间 | s |

### 2.2 Phase 专属指标

**Phase 2 — 社交能力指标：**

| 指标 | 公式 | 判断标准 |
|------|------|----------|
| 社交偏好指数 SI | `(T_social_zone - T_empty_zone) / (T_social_zone + T_empty_zone)` | SI > 0.2 → 社交偏好正常 |
| 社交腔停留时间比 | `T_social_chamber / (T_social_chamber + T_empty_chamber)` | > 55% → 正常社交行为 |
| 社交区探索时间 | 仅交互区（网杯周围）内的累积时间 | s |

**Phase 3 — 社交新奇偏好指标：**

| 指标 | 公式 | 判断标准 |
|------|------|----------|
| 新奇偏好指数 NPI | `(T_novel_zone - T_familiar_zone) / (T_novel_zone + T_familiar_zone)` | NPI > 0.2 → 新奇偏好正常 |
| 新奇腔停留时间比 | `T_novel_chamber / (T_novel_chamber + T_familiar_chamber)` | > 55% → 正常认知 |
| 新/旧交互区时间差 | `T_novel_zone - T_familiar_zone` | s |

### 2.3 质量控制标记

| 条件 | 标记 |
|------|------|
| 任一阶段总移动距离 < 100 cm | "低活动量" |
| Phase 2 社交交互区时间 < 5 s | "社交探索不足" |
| Phase 3 两交互区合计时间 < 5 s | "新奇探索不足" |

---

## 三、文件架构设计

### 3.1 新增/修改文件清单

```
BehaviorApp/
├── main.py                      # [修改] 添加 3CT 标定UI + 分析入口
├── common_utils.py              # [修改] 扩展文件名解析, 新增 phase 支持
├── common_workers.py            # [无需修改] (分割/追踪流程不变)
├── three_chamber_plugin.py      # [新增] 三箱分析核心 + Worker
├── requirements.txt             # [无需修改] (无新增依赖)
├── doc/
│   ├── VERSION_0.1.0.md
│   └── VERSION_0.2.0_UPDATE_GUIDE.md  # [本文件]
└── ...
```

### 3.2 模块职责划分

```
three_chamber_plugin.py
├── class ThreeChamberAnalysisWorker(QThread)   # 后台分析线程
│   ├── 输入: csv_dir, bg_dir, output_dir, calib_map, phase_duration
│   ├── 对每只小鼠: 读取 3 个 phase CSV → 逐帧分类腔室/交互区 → 计算指标
│   ├── 输出: results_list, combined_df
│   └── 信号: progress(int, int, str), finished(list, DataFrame)
│
├── def analyze_one_mouse_3ct(phase_csvs_dict, bg_path, roi_config, phase_minutes)
│   """单只小鼠三阶段全量分析"""
│   ├── 返回: dict (包含 Phase1/2/3 全部指标)
│   └── 内部调用:
│       ├── _classify_chamber(px, py, left_rect, right_rect) → 'left'|'center'|'right'
│       ├── _classify_interaction(px, py, left_zone, right_zone) → 'left_zone'|'right_zone'|'none'
│       └── _compute_phase_metrics(df, phase_name, social_side) → phase_dict
│
├── def combine_3ct_results(analyzed_dir) → DataFrame
│   """合并所有 _all.csv 为 indicator.csv"""
│
└── def _draw_3ct_route/heatmap(df, ...)
    """三箱轨迹图 / 热力图 (标注腔室分界 + 交互区)"""
```

### 3.3 数据流

```
┌─────────────────────────────────────────────────────────────┐
│  Tab1: 视频分割 (现有流程)                                    │
│  Raw: G1_1-4_phase1.avi → Split → A1_phase1.mp4 ...        │
│  Raw: G1_1-4_phase2.avi → Split → A1_phase2.mp4 ...        │
│  Raw: G1_1-4_phase3.avi → Split → A1_phase3.mp4 ...        │
│  (用户分别对三个 phase 的 raw 目录执行分割)                    │
└──────────────────┬──────────────────────────────────────────┘
                   ▼
┌─────────────────────────────────────────────────────────────┐
│  Tab2: 追踪 (现有流程，无需修改)                              │
│  A1_phase1.mp4 → Track → A1_phase1.csv + A1_phase1.png     │
│  A1_phase2.mp4 → Track → A1_phase2.csv + A1_phase2.png     │
│  A1_phase3.mp4 → Track → A1_phase3.csv + A1_phase3.png     │
└──────────────────┬──────────────────────────────────────────┘
                   ▼
┌─────────────────────────────────────────────────────────────┐
│  Tab3: 标定 (新增 3CT 操作面板)                              │
│  ├── 选择 "三箱社交 (3CT)"                                    │
│  ├── 逐只标定:                                                │
│  │   ├── 画左腔室矩形 (黄色虚线)                               │
│  │   ├── 画右腔室矩形 (黄色虚线)                               │
│  │   ├── 画左交互区矩形 (红色虚线, 网杯周围)                    │
│  │   ├── 画右交互区矩形 (蓝色虚线, 网杯周围)                    │
│  │   ├── 选择社交侧 (QComboBox: 左侧/右侧)                     │
│  │   ├── 画比例尺线 + 确认                                     │
│  │   └── 中心腔室 = 左右腔室间隙 (自动计算)                    │
│  ├── 保存标定 → calibrations/ {mouse_id}.json               │
│  └── 运行分析 → ThreeChamberAnalysisWorker                  │
└──────────────────┬──────────────────────────────────────────┘
                   ▼
┌─────────────────────────────────────────────────────────────┐
│  输出目录: analyzed/                                         │
│  ├── {mouse_id}_all.csv         # 单只汇总 (含三阶段)         │
│  ├── {mouse_id}_phase1_sep.csv  # Phase1 分区域明细           │
│  ├── {mouse_id}_phase2_sep.csv                              │
│  ├── {mouse_id}_phase3_sep.csv                              │
│  ├── {mouse_id}_phase1_route.png # Phase1 轨迹图             │
│  ├── {mouse_id}_phase1_heatmap.png                           │
│  ├── ... (每个 phase 各一张 route + heatmap)                  │
│  ├── indicator.csv              # 全体汇总表                  │
│  └── 3CT_summary.csv            # 社交指标汇总 (SI, NPI)     │
└─────────────────────────────────────────────────────────────┘
```

---

## 四、详细实现规格

### 4.1 文件名解析扩展 (`common_utils.py`)

在 `parse_filename()` 函数中增加对 `phase1` / `phase2` / `phase3` 的识别：

```python
# 新增: 在 object_type 识别列表中加入三箱关键词
for i, p in enumerate(parts):
    if p in ('old', 'new', 'OF', 'phase1', 'phase2', 'phase3'):
        obj_type = p
        obj_idx = i
        break
```

**输出文件命名规则**：
- 分割输出: `{mouse_id}_phase1.mp4` / `{mouse_id}_phase2.mp4` / `{mouse_id}_phase3.mp4`
- 追踪输出: `{mouse_id}_phase1.csv` / `{mouse_id}_phase1.png` 等
- 标定时: 以 `mouse_id`（去掉 `_phase1` 等后缀）为索引聚合三阶段数据

**重要**: 需要在 `main.py` 或分析 Worker 中实现 `_get_3ct_mice()` 方法，从 `csv_dir` 中提取 `_phase1` 的 CSV 文件名，去后缀后得到唯一切片 ID 列表。

### 4.2 标定配置数据结构

每只小鼠的标定 JSON (`calibrations/{mouse_id}.json`):

```json
{
  "left_chamber":   {"x1": 100, "y1": 200, "x2": 300, "y2": 500},
  "right_chamber":  {"x1": 500, "y1": 200, "x2": 700, "y2": 500},
  "left_zone":      {"x1": 280, "y1": 220, "x2": 320, "y2": 300},
  "right_zone":     {"x1": 480, "y1": 220, "x2": 520, "y2": 300},
  "social_side":    "left",
  "pixel2cm":       0.0234,
  "arena":          {"x1": 100, "y1": 200, "x2": 700, "y2": 500}
}
```

**区域说明**：
- `left_chamber` / `right_chamber`: 左右腔室的外框矩形
- `left_zone` / `right_zone`: 网杯周围的交互区（小矩形，约 4-6 cm 物理尺寸）
- `social_side`: Phase 2 中放置社交鼠的一侧（`"left"` 或 `"right"`）
- `pixel2cm`: 比例尺换算结果
- `arena`: 整个三箱外框，可由 `left_chamber` + `right_chamber` 的包围盒自动计算
- **中心腔室** (center_chamber) 不存储，运行时由 `left_chamber.x2` 到 `right_chamber.x1` 自动计算

### 4.3 腔室分类算法

```python
def _classify_chamber(px, py, left_rect, right_rect):
    """
    判断点 (px, py) 位于哪个腔室
    返回: 'left' | 'center' | 'right'
    
    规则:
    - 点在左腔室矩形内 → 'left'
    - 点在右腔室矩形内 → 'right'
    - 点在左右腔室之间（center zone）→ 'center'
    - 点在两腔室之外 → 'outside' (不参与统计)
    """
```

**关键设计**：中心腔室的范围 = `[left_chamber.x2, right_chamber.x1] × [min(left.y1,right.y1), max(left.y2,right.y2)]`，即左右腔室在 x 方向的间隙区域，y 方向与左右腔室取并集。

### 4.4 交互区分类算法

```python
def _classify_interaction_zone(px, py, left_zone, right_zone):
    """
    判断点是否在交互区（网杯附近矩形）内
    返回: 'left_zone' | 'right_zone' | 'none'
    
    交互区判定与腔室判定独立：一个点可能同时属于 "right chamber" 和 "right_zone"
    """
```

### 4.5 三阶段分析主函数签名

```python
def analyze_one_mouse_3ct(
    phase_csvs: dict,   # {"phase1": "/path/to/A1_phase1.csv", 
                        #  "phase2": "/path/to/A1_phase2.csv", 
                        #  "phase3": "/path/to/A1_phase3.csv"}
    bg_path: str,       # Phase1 的背景图路径（用于绘图）
    roi_config: dict,   # 标定配置（上述 JSON 结构）
    output_dir: str,    # 输出目录
    phase_min: int = 10 # 每阶段时长(分钟)
) -> dict:
    """
    返回:
    {
        "mouse_id": "A1",
        # --- Phase 1 指标 (8个) ---
        "P1_left_time": 234.5, "P1_center_time": 156.2, "P1_right_time": 209.3,
        "P1_left_dist": 450.2, "P1_center_dist": 320.1, "P1_right_dist": 380.5,
        "P1_left_entries": 12, "P1_center_entries": 24, "P1_right_entries": 15,
        "P1_left_zone_time": 12.3, "P1_right_zone_time": 8.7,
        "P1_total_dist": 1150.8, "P1_velocity": 3.2, "P1_immobility": 45.0,
        
        # --- Phase 2 指标 (社交能力) ---
        "P2_social_chamber_time": 345.2,   # 社交鼠所在腔室
        "P2_empty_chamber_time": 120.5,    # 空杯所在腔室
        "P2_center_time": 134.3,
        "P2_social_zone_time": 45.2,       # 社交交互区
        "P2_empty_zone_time": 8.3,         # 空杯交互区
        "P2_SI": 0.69,                     # 社交偏好指数
        "P2_social_chamber_entries": 18,
        "P2_empty_chamber_entries": 8,
        "P2_total_dist": 1020.0, "P2_velocity": 2.8, "P2_immobility": 60.0,
        
        # --- Phase 3 指标 (新奇偏好) ---
        "P3_novel_chamber_time": 310.5,    # 新奇鼠所在腔室
        "P3_familiar_chamber_time": 180.2, # 熟悉鼠所在腔室
        "P3_center_time": 109.3,
        "P3_novel_zone_time": 55.1,        # 新奇交互区
        "P3_familiar_zone_time": 25.4,     # 熟悉交互区
        "P3_NPI": 0.37,                    # 新奇偏好指数
        "P3_novel_chamber_entries": 16,
        "P3_familiar_chamber_entries": 10,
        "P3_total_dist": 980.0, "P3_velocity": 2.7, "P3_immobility": 55.0,
        
        # --- 质控 ---
        "qc_low_activity": False,
        "qc_low_social_explore": False,
        "qc_low_novel_explore": False,
    }
    """
```

**社交侧/新奇侧动态命名**：
- 在代码内部，始终使用 `social` / `empty`（Phase 2）和 `novel` / `familiar`（Phase 3）作为语义标签
- 根据标定中的 `social_side` 字段，将物理的 `left`/`right` 映射到语义标签
- Phase 2: `social_side` → social, 另一侧 → empty
- Phase 3: `social_side` → familiar（因为 Stranger 1 在 Phase 2 已见过）, 另一侧 → novel

### 4.6 Worker 线程设计

```python
class ThreeChamberAnalysisWorker(QThread):
    progress = Signal(int, int, str)    # current, total, status_text
    finished = Signal(list, object)      # results_list, combined_df

    def __init__(self, csv_dir, bg_dir, output_dir, calib_map, phase_min=10):
        """
        csv_dir:   追踪 CSV 目录 (含 _phase1/_phase2/_phase3 文件)
        bg_dir:    背景图目录
        output_dir:  analyzed/ 输出目录
        calib_map:  {mouse_id: roi_config, ...}
        """
    
    def run(self):
        # 1. 从 csv_dir 扫描所有 _phase1.csv, 提取唯一切片 ID
        # 2. 对每个 mouse_id:
        #    a. 查找 3 个 phase CSV (缺任何一个则跳过)
        #    b. 查找标定配置 (无标定则跳过)
        #    c. 调用 analyze_one_mouse_3ct()
        #    d. emit progress
        # 3. 合并结果 → combine_3ct_results()
        # 4. emit finished
```

### 4.7 UI 交互设计 (`main.py` 修改)

#### 4.7.1 行为学类型下拉框

在 `_build_tab3()` 中，`combo_type` 添加新选项：

```python
self.combo_type.addItems([
    "旷场 (OF)", 
    "新物体识别 (NOR)", 
    "十字高架 (EPM)", 
    "三箱社交 (3CT)"    # ← 新增
])
```

#### 4.7.2 三箱标定操作面板 (`_build_3ct_ops()`)

当 `combo_type` 选中 "三箱社交 (3CT)" 时，`_on_type_changed` 调用 `_build_3ct_ops()` 构建以下按钮：

```
┌─────────────────────────────────────────────────────────────┐
│ [画左腔室] [画右腔室] [画左交互区] [画右交互区] [画比例尺线]     │
│ 社交侧: [左侧 ▼]  比例尺(cm): [40]  [确认比例尺]              │
│ 状态: 左腔✅ 右腔✅ 左区✅ 右区✅                              │
└─────────────────────────────────────────────────────────────┘
```

**按钮行为**：

| 按钮 | 绘制模式 tag | 颜色 | 说明 |
|------|-------------|------|------|
| 画左腔室 | `left_chamber` | 黄色虚线 | 矩形框选左腔室 |
| 画右腔室 | `right_chamber` | 黄色虚线 | 矩形框选右腔室 |
| 画左交互区 | `left_zone` | 红色虚线 | 左网杯周围小矩形 |
| 画右交互区 | `right_zone` | 蓝色虚线 | 右网杯周围小矩形 |
| 画比例尺线 | `scale` | - | 两点确定比例尺 |

**社交侧选择**:
- QComboBox: `["左侧", "右侧"]`
- 对应标定 JSON 中的 `social_side: "left"` 或 `"right"`
- 含义: Phase 2 时社交鼠放在哪一侧

**状态指示**:
- `self._lbl_3ct_status` 显示各区域是否已标定: `左腔✅ 右腔✅ 左区✅ 右区❌`
- 全部标定完成才允许运行分析

#### 4.7.3 标定配置构建 (`_build_3ct_calib_from_rects()`)

```python
def _build_3ct_calib_from_rects(self):
    """从当前场景矩形构建 3CT 标定配置"""
    cfg = {}
    for r in self._calib_rects:
        tag = r.data(0)
        if tag in ("left_chamber", "right_chamber", "left_zone", "right_zone"):
            cfg[tag] = {"x1": r.x1, "y1": r.y1, "x2": r.x2, "y2": r.y2}
    
    # 提取社交侧
    cfg["social_side"] = "left" if self._combo_social_side.currentIndex() == 0 else "right"
    
    # 自动计算 arena = 左右腔室包围盒
    if "left_chamber" in cfg and "right_chamber" in cfg:
        lc = cfg["left_chamber"]; rc = cfg["right_chamber"]
        cfg["arena"] = {
            "x1": min(lc["x1"], rc["x1"]), "y1": min(lc["y1"], rc["y1"]),
            "x2": max(lc["x2"], rc["x2"]), "y2": max(lc["y2"], rc["y2"]),
        }
    cfg["pixel2cm"] = self._calib_p2cm or 1.0
    return cfg
```

#### 4.7.4 分析入口 (`_run_3ct_analysis()`)

```python
def _run_3ct_analysis(self):
    from three_chamber_plugin import ThreeChamberAnalysisWorker
    
    # 自动保存当前标定
    self._auto_save_calib_current()
    
    # 检查必要输入
    if not self.csv_dir: ...
    phase_min = int(self._t3_time.text().strip() or "10")
    
    # 加载所有标定
    # ...
    
    # 启动 Worker
    self._worker = ThreeChamberAnalysisWorker(
        self.csv_dir, self.bg_dir, self.analyzed_dir, 
        self._calibs, phase_min
    )
    self._worker.progress.connect(...)
    self._worker.finished.connect(self._on_3ct_done)
    self._worker.start()

def _on_3ct_done(self, results, combined):
    # 显示摘要: 
    #  平均 SI: 0.65 (n=12, 社交正常: 10/12)
    #  平均 NPI: 0.42 (n=12, 新奇偏好正常: 9/12)
```

#### 4.7.5 分析设置区差异化

当选中 3CT 时，分析设置区显示：
- 实验时长(分钟): 默认 10
- 不需要 Arena 宽度（因为用比例尺直接换算）
- 显示标定状态摘要

### 4.8 可视化输出设计

#### 轨迹图 (`_draw_3ct_route`)

```
在每个 phase 的背景图上叠加:
├── 左腔室/右腔室边界线 (黄色虚线)
├── 左交互区/右交互区边界线 (红/蓝实线)
├── 轨迹线:
│   ├── 左腔室内的轨迹 → 红色段
│   ├── 右腔室内的轨迹 → 蓝色段
│   └── 中心腔室内的轨迹 → 绿色段
├── 腔室标签 (左上角文字)
└── 社交侧/新奇侧标记 (文字标注)
```

#### 热力图 (`_draw_3ct_heatmap`)

```
在背景图上叠加:
├── 热力叠加层 (JET colormap, alpha=0.5)
├── 腔室 + 交互区边界线 (白色)
└── 标题文字
```

---

## 五、逐只标定导航逻辑

三箱实验的标定导航与其他范式有所不同：

```python
def _get_3ct_mice(self):
    """
    从 csv_dir 提取所有有三阶段完整数据的小鼠 ID
    
    方法: 扫描所有 *_phase1.csv, 提取文件名前缀,
          同时检查 _phase2.csv 和 _phase3.csv 是否存在
    """
    mice = []
    for f in sorted(glob.glob(os.path.join(self.csv_dir, "*_phase1.csv"))):
        base = f.replace("_phase1.csv", "")
        mouse_id = os.path.basename(base)
        p2 = os.path.join(self.csv_dir, f"{mouse_id}_phase2.csv")
        p3 = os.path.join(self.csv_dir, f"{mouse_id}_phase3.csv")
        if os.path.exists(p2) and os.path.exists(p3):
            mice.append(mouse_id)
    return mice
```

**标定背景图**: 使用 Phase 1 的背景图 `{mouse_id}_phase1.png` 作为标定参考图（因为 Phase 1 三箱为空，最适合标定区域）。

---

## 六、输出文件格式

### 6.1 单只小鼠汇总 (`{mouse_id}_all.csv`)

包含上述 `analyze_one_mouse_3ct()` 返回的所有字段（约 40 列）。

### 6.2 单只小鼠分阶段明细 (`{mouse_id}_phase{N}_sep.csv`)

```
location,velocity,actual_dist,time,immobility_time
left,2.34,450.2,234.5,15.0
center,1.89,320.1,156.2,10.0
right,2.01,380.5,209.3,20.0
```

### 6.3 全体汇总 (`indicator.csv`)

第一列 `mouse_id`，后续为所有指标列。

### 6.4 社交指标汇总 (`3CT_summary.csv`)

```
mouse_id,SI,P2_social_zone_time,P2_empty_zone_time,
         NPI,P3_novel_zone_time,P3_familiar_zone_time,
         qc_low_activity,qc_low_social_explore,qc_low_novel_explore
```

---

## 七、实施步骤（开发 Agent 执行顺序）

### Step 1: 扩展文件名解析 (`common_utils.py`)
- 在 `parse_filename()` 中添加 `phase1/phase2/phase3` 识别
- 确保分割输出文件名包含 phase 后缀

### Step 2: 创建 `three_chamber_plugin.py`
- 实现 `MovableRect`（复用已有模式，或考虑从 main.py 导入）
- 实现 `_classify_chamber()` / `_classify_interaction_zone()`
- 实现 `analyze_one_mouse_3ct()` 核心分析函数
- 实现 `_draw_3ct_route()` / `_draw_3ct_heatmap()` 可视化
- 实现 `combine_3ct_results()` 结果合并
- 实现 `ThreeChamberAnalysisWorker(QThread)`

### Step 3: 修改 `main.py` Tab3
- `combo_type.addItem("三箱社交 (3CT)")`
- 添加 `_build_3ct_ops()` 方法（操作按钮 + 社交侧下拉框）
- 添加 `_on_type_changed` 中 3CT 分支
- 添加 `_build_3ct_calib_from_rects()` 标定构建
- 添加 `_get_3ct_mice()` 小鼠列表获取
- 添加 `_run_3ct_analysis()` 分析入口
- 添加 `_on_3ct_done()` 结果处理
- 修改保存/加载标定逻辑以支持 `calibrations/` 目录的 3CT 文件

### Step 4: 更新导航逻辑
- 确保 `_calib_nav_to()` 中加载标定时能恢复 3CT 区域的矩形
- 确保自动保存时 3CT 标定不被覆盖

### Step 5: 测试验证
- 用模拟 CSV 数据验证腔室分类逻辑
- 验证三阶段指标计算正确性
- 验证 SI/NPI 公式
- 验证缺少 phase 数据的容错

---

## 八、注意事项与边界情况

1. **Phase 数据缺失**: 如果某只鼠标缺少某个 phase 的 CSV，整个鼠标跳过并在进度中提示
2. **交互区与腔室重叠**: 交互区矩形必须在对应腔室矩形内部（或至少大部分重叠），否则分析结果无意义。分析时不做强制校验，但 UI 上建议用颜色提示
3. **腔室方向**: 仅支持左右布局的三箱（水平方向）。不支持上下布局（但可通过翻转图像预处理适配）
4. **社交侧配置**: 每只小鼠的社交侧独立存储，Phase 3 的新奇侧=Phase 2 社交侧的对面
5. **文件命名兼容**: 不支持自定义 phase 后缀。必须使用 `_phase1` / `_phase2` / `_phase3` 标准命名
6. **与现有流程的互不干扰**: 3CT 的标定文件和 CSV 文件与 OF/NOR/EPM 完全隔离（通过 phase 后缀区分），不会互相污染

---

## 九、更新后的版本报告

本指南作为 v0.2.0 版本的核心开发文档。开发完成后需要同步更新 `doc/VERSION_0.2.0.md`，记录：

- 新增 `three_chamber_plugin.py`（约 600-800 行）
- `main.py` 新增约 200 行（3CT UI 面板 + 分析入口）
- `common_utils.py` 修改约 10 行（phase 识别）
- 总代码量预计从 ~5700 行增加到 ~6500 行

---

*本指南交付给开发 Agent 后，请严格按照上述规格实现。如有模糊之处，请以现有 OF/NOR/EPM 模块的实现模式为参考。*
