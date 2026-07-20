# 版本 0.3.0 更新指南 — Metadata 前移至 Tab1 重构

> **目标版本**: 0.2.2 → 0.3.0
> **前置条件**: 0.2.2 三目录输入 + 元数据合并 + 空腔室识别 已实现
> **版本类型**: 🏗️ 架构重构（主版本号变更）
> **预估变更**: ~400 行 / 6 个文件
> ⚠️ **建议启用测试 Agent**：本次变更跨 6 个文件，涉及核心工作流重构

---

## 一、重构目标

### 当前痛点

文件名必须遵循 `{Group}_{Range}_{obj_type}_YYYY-MM-DD_HH_MM_SS_0.avi` 格式，`parse_filename()` 从中解析 mouse_id。用户无法自定义小鼠命名，且命名受限于录制设备的时间戳格式。

### 重构方案

**将 metadata 表从 Tab2 前移至 Tab1**，使其成为 Split 阶段的"命名数据源"：

```
改造前: Tab1 Split(按文件名解析命名) → Tab2 Track → Tab2 填metadata → Tab3 标定分析
改造后: Tab1 填metadata → Tab1 Split(按metadata命名) → Tab2 Track → Tab3 标定分析
```

Split 时从 metadata 表读取每个象限对应的名称，不再依赖 `parse_filename()` 的硬编码解析。

### 用户收益

- 视频文件可以**任意命名**，不必包含 Group/Range/日期
- 小鼠名称**完全由用户自定义**（如 `WT-Saline-1`、`KO-Drug-3`）
- metadata 在分割时就确定了，后续 Tab2/Tab3 自动继承，无需重复录入
- 支持**一个 metadata 表管理多批次实验**

---

## 二、数据结构设计

### 2.1 Metadata 表结构（简化版）

Tab1 的 metadata 表使用精简列：

| 列名 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `名称` | text, 必填 | 用户自定义 mouse_id | `WT-C1-1` |
| `象限` | int, 必填 | 2×2 网格位置(1-4) | `1`(左上) / `2`(右上) / `3`(左下) / `4`(右下) |
| `跳过` | bool, 可选 | 标记空腔室（空鼠格） | `是` / 空 |
| `Cage` | text, 可选 | 笼号 | `Cage1` |
| `Sex` | text, 可选 | 性别 | `M` / `F` |
| `Genotype` | text, 可选 | 基因型 | `WT` / `KO` |
| `Treatment` | text, 可选 | 处理 | `Saline` / `Drug` |

- **象限映射**：1=左上、2=右上、3=左下、4=右下（与 split 代码中 `quadrants` 数组顺序一致）
- **跳过标记**：标记为"是"的象限在 split 时不生成视频（替代运动检测的空腔识别）
- **用户可自行增删列**（如添加 `Age`、`Group` 等自定义列，与旧 Tab2 的动态列功能保持一致）

### 2.2 Metadata CSV 文件

保存路径：`out_dir/mice_metadata.csv`（与旧位置相同，维持下游兼容）

```csv
名称,象限,Cage,Sex,Genotype,Treatment
WT-C1-1,1,C1,M,WT,Saline
WT-C1-2,2,C1,F,WT,Saline
KO-C1-1,3,C1,M,KO,Drug
,,4,,,
```

第 4 行象限=4 名称为空 → 自动跳过该格子。

---

## 三、文件变更清单

| 文件 | 变更类型 | 预估行数 | 内容 |
|------|---------|---------|------|
| `main.py` | 重构 | +150 / -50 | Tab1 新增 metadata table；Tab2 移除 metadata 区域 |
| `common_utils.py` | 修改 | +30 / -10 | `split_one_video()` 接收 metadata 映射代替 `parse_filename()` 命名 |
| `common_workers.py` | 修改 | +10 | `SplitWorker` 接收 metadata 参数 |
| `of_plugin.py` | 修改 | +3 | `combine_of_results()` metadata 路径改为从 out_dir 读取 |
| `nor_plugin.py` | 修改 | +3 | 同上 |
| `epm_plugin.py` | 修改 | +3 | 同上 |
| `three_chamber_plugin.py` | 修改 | +3 | 同上 |

---

## 四、详细实现

### 4.1 `main.py` — Tab1 新增 metadata 录入

在 Tab1 的路径设置下方、分割模式选择上方，插入 metadata 表格区域：

```python
# ===== Tab1 中新增 metadata 区域（在路径设置之后） =====
g_meta = QGroupBox("小鼠信息录入（为分割提供命名）")
meta_l = QVBoxLayout(g_meta)

self.t1_meta_table = QTableWidget()
self.t1_meta_table.setAlternatingRowColors(True)
self.t1_meta_table.setFont(QFont("Microsoft YaHei", 9))
meta_l.addWidget(self.t1_meta_table)

# 初始化默认列: 名称 | 象限 | Cage | Sex | Genotype | Treatment
self._init_t1_meta_table()

# 操作按钮
meta_btn = QHBoxLayout()
for txt, fn in [("添加行", self._t1_meta_add_row),
                 ("删除行", self._t1_meta_del_row),
                 ("+列", self._t1_meta_add_col),
                 ("-列", self._t1_meta_del_col),
                 ("保存CSV", self._t1_save_meta),
                 ("加载CSV", self._t1_load_meta)]:
    meta_btn.addWidget(QPushButton(txt, clicked=fn))
meta_l.addLayout(meta_btn)

# 快捷模板
tpl_btn = QHBoxLayout()
tpl_btn.addWidget(QLabel("快捷填充:"))
tpl_btn.addWidget(QPushButton("4只鼠(1-4)", 
    clicked=lambda: self._t1_quick_fill(4)))
tpl_btn.addWidget(QPushButton("3只鼠(1-3,跳过4)", 
    clicked=lambda: self._t1_quick_fill(3)))
tpl_btn.addStretch()
meta_l.addLayout(tpl_btn)

l.addWidget(g_meta)  # 插入到 Tab1 布局中
```

#### 快捷填充逻辑

```python
def _t1_quick_fill(self, n_mice):
    """快速生成 N 只鼠的模板行（象限1-N，其余留空跳过）"""
    self.t1_meta_table.setRowCount(4)  # 固定 4 行（对应 4 个象限）
    for i in range(4):
        # 象限列
        self.t1_meta_table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
        # 名称列：有鼠的象限填占位名，空象限留空
        if i < n_mice:
            self.t1_meta_table.setItem(i, 1, QTableWidgetItem(f"Mouse_{i+1}"))
        else:
            self.t1_meta_table.setItem(i, 1, QTableWidgetItem(""))
    # 标记空象限为跳过
    for i in range(n_mice, 4):
        if self.t1_meta_table.columnCount() > 2:
            self.t1_meta_table.setItem(i, 2, QTableWidgetItem("是"))
```

### 4.2 `main.py` — Tab2 移除 metadata 区域

- 删除 Tab2 中 `g4 = QGroupBox("小鼠信息表（双击编辑）")` 整段
- 删除 `_init_meta_table()` 方法（如果不再被 Tab2 引用）
- 删除 `_save_meta()` / `_load_meta()` 的 Tab2 版本
- Tab2 的 `_btn_track` 启用条件不再依赖 `split_done`，因为 metadata 已在 Tab1 定义

### 4.3 `common_utils.py` — 简化 `split_one_video()`

```python
def split_one_video(video_path, output_dir, meta_map=None):
    """分割视频为单只小鼠

    参数:
        video_path:  原始视频路径
        output_dir:  输出目录
        meta_map:    {象限号: 用户自定义名称} 的字典
                     e.g. {1: 'WT-C1-1', 2: 'WT-C1-2', 3: 'KO-C1-1'}
                     象限4不存在 → 自动跳过
                     如果 meta_map 为 None → 回退到 parse_filename 旧逻辑

    返回: (mouse_ids, output_paths, obj_type)
    """
    fn = os.path.basename(video_path)
    
    # 仅从文件名提取 obj_type（不再解析 mouse_id）
    name = fn.replace('.avi', '').replace('.mp4', '')
    parts = name.split('_')
    obj_type = None
    for p in parts:
        if p in ('old', 'new', 'OF', 'phase1', 'phase2', 'phase3'):
            obj_type = p
            break
    if obj_type is None:
        obj_type = 'unknown'

    cap = cv2.VideoCapture(video_path)
    fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()

    sw, sh = fw // 2, fh // 2
    cap2 = cv2.VideoCapture(video_path)

    if meta_map is not None:
        # ---- 新逻辑：metadata 驱动命名 ----
        quadrants = [
            (0, 0, 1),    # 左上 → 象限1
            (sw, 0, 2),   # 右上 → 象限2
            (0, sh, 3),   # 左下 → 象限3
            (sw, sh, 4),  # 右下 → 象限4
        ]
        active = []
        for qx, qy, qnum in quadrants:
            name = meta_map.get(qnum)
            if name:  # 有名称为空 → 跳过该象限
                active.append((qx, qy, name))

        if not active:
            cap2.release()
            return [], [], obj_type

        writers = []
        outputs = []
        ids = []
        for qx, qy, name in active:
            out = os.path.join(output_dir, f"{name}_{obj_type}.mp4")
            outputs.append(out)
            ids.append(name)
            w = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*'mp4v'), fps, (sw, sh))
            writers.append(w)

        while True:
            ret, frame = cap2.read()
            if not ret:
                break
            for (qx, qy, _), w in zip(active, writers):
                w.write(frame[qy:qy + sh, qx:qx + sw])

        for w in writers:
            w.release()
        cap2.release()
        return ids, outputs, obj_type

    else:
        # ---- 旧逻辑（回退）：parse_filename 驱动命名 ----
        ids, is2x2, obj_type = parse_filename(fn)
        # ... 保留原有代码 ...
```

### 4.4 `common_workers.py` — `SplitWorker` 接收 metadata

```python
class SplitWorker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, raw_dir, output_dir, meta_map=None, trim_start=0, trim_end=0):
        super().__init__()
        self.raw_dir = raw_dir
        self.output_dir = output_dir
        self.meta_map = meta_map   # ← 新增: {象限号: 名称}
        self.trim_start = trim_start
        self.trim_end = trim_end

    def _do_run(self):
        # ...
        for i, v in enumerate(videos):
            # ...
            ids, _, obj_type = split_one_video(v, self.output_dir, self.meta_map)
            all_ids.extend(ids)
            # ...
```

`MaskSplitWorker` 同理——它不需要 metadata 映射（掩膜截取是一对一的）。

### 4.5 `main.py` — Tab1 Split 按钮连接

```python
def _do_run_split(self):
    # ...
    
    # 从 metadata 表构建象限→名称映射
    meta_map = self._build_meta_map_from_table()
    
    if self.split_mode == "4way":
        self.split_worker = SplitWorker(raw, self.split_dir, 
                                         meta_map=meta_map,
                                         trim_start=trim_s, trim_end=trim_e)
    else:
        self.split_worker = MaskSplitWorker(raw, self.split_dir,
                                             self.mask_rect, self.mask_shape,
                                             self.mask_data, trim_s, trim_e)
    # ...

def _build_meta_map_from_table(self):
    """从 Tab1 metadata 表构建 {象限: 名称} 映射"""
    meta_map = {}
    table = self.t1_meta_table
    if table is None:
        return None
    
    # 定位列索引（用户可能调整过列顺序）
    name_col = -1; quad_col = -1
    for j in range(table.columnCount()):
        hdr = table.horizontalHeaderItem(j).text() if table.horizontalHeaderItem(j) else ""
        if hdr == "名称": name_col = j
        elif hdr == "象限": quad_col = j
    
    if name_col < 0:
        return None  # 没有名称列 → 回退旧逻辑
    
    for i in range(table.rowCount()):
        quad_item = table.item(i, quad_col) if quad_col >= 0 else None
        name_item = table.item(i, name_col)
        if name_item and name_item.text().strip():
            quad = int(quad_item.text().strip()) if quad_item else (i + 1)
            meta_map[quad] = name_item.text().strip()
    
    return meta_map if meta_map else None
```

### 4.6 回退机制

如果用户不填 metadata 表（或名称列为空），`_build_meta_map_from_table()` 返回 `None`，`SplitWorker` 传 `meta_map=None`，`split_one_video()` 自动走回 `parse_filename()` 旧逻辑。**完全向后兼容**。

### 4.7 下游 plugin 适配

四个 `combine_*_results()` 中，metadata CSV 路径推断逻辑不变——仍然从 `output_dir.parent/mice_metadata.csv` 读取。因为用户在 Tab1 保存的 metadata CSV 和旧的 Tab2 保存路径一致。

---

## 五、UI 布局变更

### Tab1 新布局

```
┌─────────────────────────────────────────┐
│ 路径设置（不变）                          │
│ Raw视频: [___]  输出: [___]              │
├─────────────────────────────────────────┤
│ 小鼠信息录入 ★新增                       │
│ ┌─────────────────────────────────────┐ │
│ │ 名称    │象限│Cage│Sex │Genotype│...│ │
│ │ WT-C1-1 │ 1  │ C1 │ M  │  WT    │   │ │
│ │ WT-C1-2 │ 2  │ C1 │ F  │  WT    │   │ │
│ │ KO-C1-1 │ 3  │ C1 │ M  │  KO    │   │ │
│ │         │ 4  │    │    │        │   │ │
│ └─────────────────────────────────────┘ │
│ [添加行][删除行][+列][-列][保存CSV][加载CSV] │
│ 快捷填充: [4只鼠(1-4)] [3只鼠(1-3,跳过4)]   │
├─────────────────────────────────────────┤
│ 分割模式（不变）                          │
│ [开始分割]                               │
└─────────────────────────────────────────┘
```

### Tab2 精简后

```
┌─────────────────────────────────────────┐
│ 分割状态（不变）                          │
├─────────────────────────────────────────┤
│ 追踪设置 + 进度（不变）                   │
├─────────────────────────────────────────┤
│ 加载已分割视频（不变）                     │
│                                         │
│ ~~小鼠信息表~~  → 移除                    │
└─────────────────────────────────────────┘
```

---

## 六、兼容性保证

| 场景 | 行为 |
|------|------|
| 用户填了 metadata 表 | metadata 驱动命名，不依赖文件名格式 |
| 用户不填 metadata（表为空） | 自动回退 `parse_filename()` 旧逻辑，行为与 0.2.2 完全相同 |
| 旧版已分割的视频 | Tab3 的"加载已有数据"入口不变，Tab2 元数据表移除不影响 |
| 空腔室检测 | metadata 中象限有名称=有鼠，名称空=跳过；`_quadrant_has_motion()` 检测仍作为双重保险保留 |

---

## 七、实施步骤

| 步骤 | 文件 | 操作 |
|------|------|------|
| 1 | `main.py` | Tab1 新增 `_build_t1_meta_section()`：QTableWidget + 按钮 + 快捷填充 |
| 2 | `main.py` | 新增 `_build_meta_map_from_table()` / `_t1_quick_fill()` / `_t1_save_meta()` 等 |
| 3 | `main.py` | `_do_run_split()` 中调用 `_build_meta_map_from_table()` 并传入 SplitWorker |
| 4 | `main.py` | Tab2 删除 metadata 区（g4 整段） |
| 5 | `common_utils.py` | `split_one_video()` 新增 `meta_map` 参数 + 新逻辑分支 |
| 6 | `common_workers.py` | `SplitWorker.__init__()` 接收 `meta_map` 并传给 `split_one_video()` |
| 7 | `of/nor/epm/three_chamber_plugin.py` | 确认 combine 函数中 metadata 路径推断不受影响 |
| 8 | 全量测试 | 有 metadata / 无 metadata(回退) / 3只鼠(空腔跳过) / OF/NOR/EPM/3CT |

---

## 八、测试提醒

> ⚠️ **本次变更预估 ~400 行、跨 6 个文件，触及核心分割/命名工作流。强烈建议在实现完成后启用专门的测试 Agent 进行以下验证：**
>
> 1. 有 metadata 表时，分割输出文件名是否为用户自定义名称
> 2. 无 metadata 表时，是否自动回退到 parse_filename 旧逻辑
> 3. 3 只鼠模板（1-3）是否正确跳过第 4 象限
> 4. Tab2 移除 metadata 后，追踪功能是否正常
> 5. OF/NOR/EPM/3CT 四种范式的分析结果中 metadata 是否正确合并
> 6. 旧版本（0.2.x）已分割的数据能否正常加载

---

*本指南继承自 VERSION_0.2.2_UPDATE_GUIDE.md。重构涉及核心工作流，请严格按步骤实施，每完成一步验证一步。*
