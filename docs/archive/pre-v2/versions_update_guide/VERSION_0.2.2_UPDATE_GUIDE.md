# 版本 0.2.2 更新指南 — 三目录输入 + 元数据合并 + 空腔室识别

> **目标版本**: 0.2.1 → 0.2.2
> **前置条件**: 0.2.0 三箱模块已实现，0.2.1 Bug 修复已应用
> **文档类型**: 增量更新规格书（仅描述需变更的部分）
> **撰写日期**: 2026-07-20

---

## 一、更新概要

本次更新包含三个独立需求：

| 需求 | 影响范围 | 说明 |
|------|---------|------|
| **三箱数据源改为三目录输入** | `main.py` + `three_chamber_plugin.py` | 解除 `_phase1/2/3` 硬命名约束，支持任意文件名 |
| **所有分析输出合并元数据** | `common_utils.py` + 4个 plugin 文件 | `indicator.csv` 自动包含 Cage/Sex/Genotype 等列，可直接作图 |
| **四分分割空腔室自动识别** | `common_utils.py` | 检测无老鼠活动的格子并自动跳过，不再生成空视频 |

---

## 二、需求一：三目录输入

### 2.1 当前问题

`ThreeChamberAnalysisWorker._get_3ct_mice()` 强制要求 CSV 文件名符合 `{mouse_id}_phase1.csv` / `_phase2.csv` / `_phase3.csv` 格式，用户必须按此命名，灵活性为零。

### 2.2 解决方案

Worker 接受 **两种模式**：

- **模式 A（三目录）**：传入 3 个独立的 CSV 目录路径，按**同名文件**跨目录匹配同鼠
- **模式 B（单目录）**：传入 1 个 CSV 目录路径，按 `_phase1/_phase2/_phase3` 后缀聚合（保留兼容）

### 2.3 `three_chamber_plugin.py` 修改

#### 2.3.1 Worker 构造函数

```python
class ThreeChamberAnalysisWorker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(list, object)

    def __init__(self, csv_dir_p1=None, csv_dir_p2=None, csv_dir_p3=None,
                 bg_dir=None, output_dir=None, calib_map=None, phase_min=10):
        """
        三目录模式: 传入 csv_dir_p1, csv_dir_p2, csv_dir_p3 三个不同路径
        单目录模式: 只传 csv_dir_p1，csv_dir_p2 和 csv_dir_p3 留空（None）
        """
        super().__init__()
        self.csv_dir_p1 = csv_dir_p1
        self.csv_dir_p2 = csv_dir_p2
        self.csv_dir_p3 = csv_dir_p3
        self.bg_dir = bg_dir or ""
        self.output_dir = output_dir
        self.calib_map = calib_map or {}
        self.phase_min = phase_min
        # 自动判定模式
        self._single_dir_mode = (csv_dir_p2 is None and csv_dir_p3 is None)
```

#### 2.3.2 小鼠匹配逻辑

```python
def _get_3ct_mice(self):
    """提取所有三阶段完整的小鼠 ID 列表"""
    if self._single_dir_mode:
        return self._scan_by_suffix(self.csv_dir_p1)
    else:
        return self._scan_by_directory_match(
            self.csv_dir_p1, self.csv_dir_p2, self.csv_dir_p3
        )

def _scan_by_suffix(self, csv_dir):
    """单目录模式：扫描 *_phase1.csv，检查 _phase2/_phase3 是否存在"""
    mice = []
    for f in sorted(glob.glob(os.path.join(csv_dir, '*_phase1.csv'))):
        base = os.path.basename(f).replace('_phase1.csv', '')
        p2 = os.path.join(csv_dir, f'{base}_phase2.csv')
        p3 = os.path.join(csv_dir, f'{base}_phase3.csv')
        if os.path.exists(p2) and os.path.exists(p3):
            mice.append(base)
    return mice

def _scan_by_directory_match(self, dir1, dir2, dir3):
    """三目录模式：取三个目录下同名 CSV 的交集"""
    def csv_names(d):
        return {os.path.basename(f).replace('.csv', '')
                for f in glob.glob(os.path.join(d, '*.csv'))
                if not os.path.basename(f).startswith('~$')}

    set1 = csv_names(dir1)
    set2 = csv_names(dir2)
    set3 = csv_names(dir3)
    return sorted(set1 & set2 & set3)
```

#### 2.3.3 分析主循环修改

`_do_run()` 中构建 `phase_csvs` 字典的部分改为：

```python
def _do_run(self):
    os.makedirs(self.output_dir, exist_ok=True)
    mice = self._get_3ct_mice()
    total = len(mice)
    results = []

    for i, mouse_id in enumerate(mice):
        calib = self.calib_map.get(mouse_id, {})
        if not calib:
            self.progress.emit(i + 1, total, f"跳过(无标定): {mouse_id}")
            continue

        if self._single_dir_mode:
            phase_csvs = {}
            for pn in ['phase1', 'phase2', 'phase3']:
                cp = os.path.join(self.csv_dir_p1, f'{mouse_id}_{pn}.csv')
                if os.path.exists(cp):
                    phase_csvs[pn] = cp
        else:
            phase_csvs = {}
            for pn, d in [('phase1', self.csv_dir_p1),
                          ('phase2', self.csv_dir_p2),
                          ('phase3', self.csv_dir_p3)]:
                cp = os.path.join(d, f'{mouse_id}.csv')
                if os.path.exists(cp):
                    phase_csvs[pn] = cp

        if len(phase_csvs) < 3:
            self.progress.emit(i + 1, total, f"跳过(数据不全): {mouse_id}")
            continue

        if self._single_dir_mode:
            bg_path = os.path.join(self.bg_dir, f'{mouse_id}_phase1.png')
        else:
            bg_path = os.path.join(self.bg_dir, f'{mouse_id}.png')
        if not os.path.exists(bg_path):
            bg_path = os.path.join(self.bg_dir, f'{mouse_id}.png')

        try:
            r = analyze_one_mouse_3ct(
                phase_csvs, bg_path, calib, self.output_dir, self.phase_min
            )
            results.append(r)
        except Exception as e:
            results.append({'mouse_id': mouse_id, 'error': str(e)})

        self.progress.emit(i + 1, total, f"分析: {mouse_id}")

    # 元数据合并
    meta_csv = os.path.join(os.path.dirname(self.output_dir), "mice_metadata.csv")
    if not os.path.exists(meta_csv):
        meta_csv = None
    combined = combine_3ct_results(self.output_dir, meta_csv=meta_csv)
    self.finished.emit(results, combined)
```

### 2.4 `main.py` 修改

#### 2.4.1 Tab3 新增三目录输入 UI

```python
def _build_3ct_data_source(self):
    """构建三箱三阶段数据源输入区域"""
    if hasattr(self, '_grp_3ct_source') and self._grp_3ct_source:
        self._grp_3ct_source.deleteLater()

    grp = QGroupBox("三阶段数据源")
    gl = QGridLayout(grp)

    gl.addWidget(QLabel("Phase 1 CSV:"), 0, 0)
    self._t3_p1_csv = QTextEdit(); self._t3_p1_csv.setMaximumHeight(26)
    gl.addWidget(self._t3_p1_csv, 0, 1)
    gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_p1_csv)), 0, 2)

    gl.addWidget(QLabel("Phase 2 CSV:"), 1, 0)
    self._t3_p2_csv = QTextEdit(); self._t3_p2_csv.setMaximumHeight(26)
    gl.addWidget(self._t3_p2_csv, 1, 1)
    gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_p2_csv)), 1, 2)

    gl.addWidget(QLabel("Phase 3 CSV:"), 2, 0)
    self._t3_p3_csv = QTextEdit(); self._t3_p3_csv.setMaximumHeight(26)
    gl.addWidget(self._t3_p3_csv, 2, 1)
    gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_p3_csv)), 2, 2)

    gl.addWidget(QLabel("背景图目录:"), 3, 0)
    self._t3_3ct_bg = QTextEdit(); self._t3_3ct_bg.setMaximumHeight(26)
    gl.addWidget(self._t3_3ct_bg, 3, 1)
    gl.addWidget(QPushButton("浏览", clicked=lambda: self._pick_dir(self._t3_3ct_bg)), 3, 2)

    self._chk_single_dir = QCheckBox("三阶段在同一目录下（使用 _phase1/2/3 后缀匹配）")
    self._chk_single_dir.toggled.connect(self._on_3ct_dir_mode_changed)
    gl.addWidget(self._chk_single_dir, 4, 0, 1, 3)

    self._calib_layout.addWidget(grp)
    self._grp_3ct_source = grp
```

#### 2.4.2 目录模式切换

```python
def _on_3ct_dir_mode_changed(self, checked):
    """勾选"同目录"时禁用 P2/P3 输入框"""
    self._t3_p2_csv.setEnabled(not checked)
    self._t3_p3_csv.setEnabled(not checked)
    if checked:
        p1 = self._t3_p1_csv.toPlainText().strip()
        if p1:
            self._t3_p2_csv.setText(p1)
            self._t3_p3_csv.setText(p1)
```

#### 2.4.3 分析入口修改

```python
def _run_3ct_analysis(self, phase_min):
    from three_chamber_plugin import ThreeChamberAnalysisWorker

    self._auto_save_calib_current()

    if self._chk_single_dir.isChecked():
        csv_dir = self._t3_p1_csv.toPlainText().strip()
        if not csv_dir or not os.path.isdir(csv_dir):
            QMessageBox.warning(self, "错误", "请填写 Phase 1 CSV 目录")
            return
        bg_dir = self._t3_3ct_bg.toPlainText().strip() or self.bg_dir
        worker = ThreeChamberAnalysisWorker(
            csv_dir_p1=csv_dir, csv_dir_p2=None, csv_dir_p3=None,
            bg_dir=bg_dir,
            output_dir=self.analyzed_dir,
            calib_map=calib_map,
            phase_min=phase_min,
        )
    else:
        p1 = self._t3_p1_csv.toPlainText().strip()
        p2 = self._t3_p2_csv.toPlainText().strip()
        p3 = self._t3_p3_csv.toPlainText().strip()
        if not all([p1, p2, p3]):
            QMessageBox.warning(self, "错误", "请填写全部三个 Phase CSV 目录")
            return
        bg_dir = self._t3_3ct_bg.toPlainText().strip() or self.bg_dir
        worker = ThreeChamberAnalysisWorker(
            csv_dir_p1=p1, csv_dir_p2=p2, csv_dir_p3=p3,
            bg_dir=bg_dir,
            output_dir=self.analyzed_dir,
            calib_map=calib_map,
            phase_min=phase_min,
        )

    self._btn_analyze.setEnabled(False)
    self._pbar3.setVisible(True)
    self._worker = worker
    self._worker.progress.connect(lambda c, t, s: self._pb(self._pbar3, self._lbl3_result, c, t, s))
    self._worker.finished.connect(self._on_3ct_done)
    self._worker.start()
```

#### 2.4.4 新增成员变量

在 `__init__` 中添加：

```python
self._t3_p1_csv = None       # QTextEdit: Phase1 CSV 目录
self._t3_p2_csv = None       # QTextEdit: Phase2 CSV 目录
self._t3_p3_csv = None       # QTextEdit: Phase3 CSV 目录
self._t3_3ct_bg = None       # QTextEdit: 3CT 背景图目录
self._chk_single_dir = None  # QCheckBox: 同目录模式
self._grp_3ct_source = None  # QGroupBox: 数据源组合
```

在 `_on_type_changed()` 的 3CT 分支末尾调用 `self._build_3ct_data_source()`。

---

## 三、需求二：元数据合并

### 3.1 当前问题

所有范式的 `indicator.csv` 只有 `mouse_id` + 指标列，缺少 Cage、Sex、Genotype、Treatment 等分组信息。用户需要手动在 Excel/Prism 中 VLOOKUP 合并才能按组作图。

### 3.2 解决方案

在 `common_utils.py` 新增通用合并函数，所有 `combine_*_results()` 统一调用。

### 3.3 `common_utils.py` 新增函数

```python
def merge_metadata(df, metadata_csv_path):
    """将小鼠元数据合并到分析结果 DataFrame

    参数:
        df:                 分析结果 DataFrame（须含 'mouse_id' 列）
        metadata_csv_path:  mice_metadata.csv 的完整路径

    返回:
        合并后的 DataFrame（metadata 列追加在 mouse_id 之后、指标列之前）
        如果 metadata 文件不存在或无法读取，返回原 df
    """
    if not metadata_csv_path or not os.path.exists(metadata_csv_path):
        return df

    try:
        meta = pd.read_csv(metadata_csv_path, dtype=str, keep_default_na=False)
    except Exception:
        return df

    if meta.empty:
        return df

    key_col = meta.columns[0]
    meta_cols = [c for c in meta.columns if c != key_col]

    if not meta_cols:
        return df

    merged = df.merge(meta, how='left', left_on='mouse_id', right_on=key_col)

    if key_col != 'mouse_id':
        merged = merged.drop(columns=[key_col])

    indicator_cols = [c for c in merged.columns
                      if c not in meta_cols and c != 'mouse_id']
    merged = merged[['mouse_id'] + meta_cols + indicator_cols]

    return merged
```

### 3.4 四个 `combine_*_results()` 函数修改

| 文件 | 函数 | 变更 |
|------|------|------|
| `of_plugin.py` | `combine_of_results(analyzed_dir, meta_csv=None)` | 末尾 `merge_metadata(combined, meta_csv)` |
| `nor_plugin.py` | `combine_nor_results(analyzed_dir, meta_csv=None)` | 同上 |
| `epm_plugin.py` | `combine_epm_results(analyzed_dir, meta_csv=None)` | 同上 |
| `three_chamber_plugin.py` | `combine_3ct_results(analyzed_dir, meta_csv=None)` | 同上 |

### 3.5 Worker 自动推断 metadata 路径

```python
# 在每个 Worker._do_run() 末尾：
meta_csv = os.path.join(os.path.dirname(self.output_dir), "mice_metadata.csv")
if not os.path.exists(meta_csv):
    meta_csv = None
combined = combine_xxx_results(self.output_dir, meta_csv=meta_csv)
```

### 3.6 输出示例

**v0.2.1 的 `indicator.csv`**：

```
mouse_id,total_dist,velocity,center_time,...
A1,1150.8,3.2,156.2,...
A2,980.5,2.7,120.1,...
```

**v0.2.2 的 `indicator.csv`**（有 metadata 时）：

```
mouse_id,Cage,Number,Sex,Genotype,Treatment,total_dist,velocity,center_time,...
A1,C1,1,M,WT,Saline,1150.8,3.2,156.2,...
A2,C1,2,F,KO,Drug,980.5,2.7,120.1,...
```

---

## 四、需求三：四分分割空腔室自动识别

### 4.1 当前问题

四分分割模式（2×2 四宫格）默认无差别输出 4 个视频。实际实验中常有 1 个格子未养鼠（如三箱实验只用了 3 个格子），导致生成无意义的空视频和空追踪数据，后续分析时报大量"跳过"。

### 4.2 解决方案

在 `split_one_video()` 中增加**运动检测**：写入每个格子的视频前，先采样若干帧判断该区域是否有老鼠活动。无运动 → 跳过该格子，不生成视频文件，不分配 mouse_id。

### 4.3 `common_utils.py` 新增检测函数

```python
def _quadrant_has_motion(video_path, x, y, sw, sh, sample_frames=20, sample_step=15):
    """检测视频指定象限是否有运动（老鼠活动）

    参数:
        video_path:  视频文件路径
        x, y:        象限左上角坐标
        sw, sh:      象限宽高
        sample_frames: 采样帧数（默认 20 帧）
        sample_step:  每 N 帧取一帧（默认 15）

    返回:
        True  = 有运动（有鼠），保留该格子
        False = 无运动（空腔），跳过该格子

    原理:
        每隔 sample_step 帧取一帧灰度图，计算与前一采样帧的
        平均绝对像素差。取所有差值的中位数，若 < 阈值则判为无运动。
        使用中位数而非均值，避免个别帧的跳变误触发。
    """
    cap = cv2.VideoCapture(video_path)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames <= sample_frames * sample_step:
        cap.release()
        return True  # 视频太短，保守保留

    diffs = []
    prev_gray = None
    for i in range(min(sample_frames, total_frames // sample_step)):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i * sample_step)
        ret, frame = cap.read()
        if not ret:
            break
        region = frame[y:y + sh, x:x + sw]
        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
        if prev_gray is not None:
            diffs.append(float(np.mean(cv2.absdiff(gray, prev_gray))))
        prev_gray = gray

    cap.release()

    if len(diffs) < 3:
        return True  # 采样不足，保守保留

    median_diff = np.median(diffs)
    return median_diff > 3.0   # 阈值 3.0，可后续在 build_exe 中暴露配置
```

### 4.4 `split_one_video()` 修改

在四分分割的循环中（原第 99-115 行区域），改为先检测再决定是否写入：

```python
# 原代码（第 99-115 行区域）改为：
else:
    quadrants = [
        (0, 0, ids[0]),        # 左上
        (sw, 0, ids[1]),       # 右上
        (0, sh, ids[2]),       # 左下
        (sw, sh, ids[3]),      # 右下
    ]
    active_ids = []             # ← 仅保留有鼠的 mouse_id
    active_outputs = []         # ← 仅保留有鼠的输出路径

    for x, y, mid in quadrants:
        if _quadrant_has_motion(video_path, x, y, sw, sh):
            out = os.path.join(output_dir, f"{mid}_{obj_type}.mp4")
            active_outputs.append(out)
            active_ids.append(mid)
            w = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*'mp4v'), fps, (sw, sh))
        else:
            continue  # 空腔室，跳过

    # 逐帧只写有鼠的格子
    cap2.set(cv2.CAP_PROP_POS_FRAMES, 0)
    while True:
        ret, frame = cap2.read()
        if not ret:
            break
        for (x, y), w in zip(
            [(qx, qy) for qx, qy, _ in quadrants
             if _quadrant_has_motion(video_path, qx, qy, sw, sh)],
            writers
        ):
            w.write(frame[y:y + sh, x:x + sw])

    for w in writers:
        w.release()

    # 替换 ids 和 outputs 为实际有鼠的列表
    ids = active_ids
    outputs = active_outputs
```

**简化实现建议**：由于检测需要遍历一次视频、写入又需要遍历一次，实际开发时推荐改为**两遍扫描**：
1. 第一遍：只读不写，对 4 个区间做运动检测，标记有鼠格子
2. 第二遍：只对有鼠格子创建 Writer 并写入

这样避免了在循环中反复调用 `_quadrant_has_motion()`。

### 4.5 用户体验

- **无感知**：分割完成后用户看到的结果中自动不含空腔室视频
- **日志提示**：SplitWorker 的 progress 信号中附带跳过信息，如 `"四分分割: xxx (3/4 格有鼠，跳过右下)"`
- **mouse_id 列表**：`SplitWorker.finished` 信号只发射有鼠的 mouse_id，后续 Tab2 追踪不会出现多余项

---

## 五、改动文件清单

| 文件 | 变更类型 | 预估行数 |
|------|---------|---------|
| `common_utils.py` | 新增 `merge_metadata()` + `_quadrant_has_motion()` + split 修改 | +70 |
| `of_plugin.py` | `combine_of_results()` 签名+合并 | ±3 |
| `nor_plugin.py` | `combine_nor_results()` 签名+合并 | ±3 |
| `epm_plugin.py` | `combine_epm_results()` 签名+合并 | ±3 |
| `three_chamber_plugin.py` | 重写 Worker 双模式 + 合并 | ~150 |
| `main.py` | 三目录 UI + 分析入口 | ~100 |

### 兼容性保证

- **单目录模式**完全保留：勾选复选框 = 旧行为
- **空腔室检测**不影响已有视频的输出结果（正常格子必然有运动 → 通过检测）
- **OF/NOR/EPM 输出**自动增加元数据列，无 metadata 时静默降级
- **v0.2.1 修复的所有 Bug** 不受影响

---

## 六、实施步骤

| 步骤 | 文件 | 操作 |
|------|------|------|
| 1 | `common_utils.py` | 新增 `merge_metadata()` + `_quadrant_has_motion()` |
| 2 | `common_utils.py` | 修改 `split_one_video()` 四分分支：先检测再写入 |
| 3 | `common_workers.py` | `SplitWorker` progress 信号添加跳过格子提示 |
| 4 | `of_plugin.py` | `combine_of_results()` 新增 `meta_csv` 参数 |
| 5 | `nor_plugin.py` | 同上 |
| 6 | `epm_plugin.py` | 同上 |
| 7 | `three_chamber_plugin.py` | Worker 双模式构造 + 双 `_get_3ct_mice` 实现 + 合并 |
| 8 | `main.py` | `_build_3ct_data_source()` + `_on_3ct_dir_mode_changed()` + `_run_3ct_analysis()` 改 |
| 9 | `main.py` | `__init__` 声明新 UI 成员变量 |
| 10 | 测试 | 空腔室检测 / 三目录 / 单目录 / 有metadata / 无metadata / OF/NOR/EPM |

---

*本指南继承自 VERSION_0.2.0_UPDATE_GUIDE.md 和 VERSION_0.2.1.md。已存在的 3CT 标定代码（`_build_3ct_ops()` 等）无需改动。*
