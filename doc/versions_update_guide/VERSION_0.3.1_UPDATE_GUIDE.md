# VERSION 0.3.1 UPDATE GUIDE

> **目标版本**: 0.3.1
> **前置版本**: 0.3.0.1
> **更新类型**: 功能增强（多视频批量分割命名）
> **设计日期**: 2026-07-20

---

## 一、目标版本和前置条件

从 v0.3.0.1 升级。依赖 v0.3.0 已实现的 Tab1 metadata 表 + `split_one_video(meta_map)` 双模式架构。

---

## 二、产品需求

### 问题

v0.3.0 的 metadata 表只支持填写 **1 个视频 × 4 个象限** 的命名（4 行固定）。当 raw_dir 下放入多个视频时：

```
raw_dir/
├── 2026-07-01_10-00-00.avi   ← 视频1，4只鼠
├── 2026-07-02_10-00-00.avi   ← 视频2，4只鼠  
└── 2026-07-03_10-00-00.avi   ← 视频3，4只鼠
```

SplitWorker 对所有视频复用同一份 `meta_map`，导致：
- 视频1 → `WT-C1-1_old.mp4`, `WT-C1-2_old.mp4`...
- 视频2 → `WT-C1-1_old.mp4`, `WT-C1-2_old.mp4`... ← **同名覆盖！**
- 视频3 → 同上，继续覆盖

用户需要的是：**一个 raw_dir 下 N 个视频，每个视频 4 格（或 3 格），一次性完成分割，且每只鼠有独立命名不冲突。**

### 目标

- 支持 N 个视频的批量命名，每视频最多 4 象限
- 分割时按视频序号分配对应命名，输出无冲突
- 向后兼容：无"视频序号"列时 = 旧行为（所有视频共用同一份命名）

---

## 三、指标设计

无新行为学指标。本次为纯工程增强。

---

## 四、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 |
|------|---------|------------|---------|
| `main.py` | 修改 | `_init_t1_meta_table`, `_t1_quick_fill`, `_build_meta_map_from_table`, UI布局 | ~60 |
| `common_workers.py` | 修改 | `SplitWorker.__init__`, `SplitWorker._do_run` | ~20 |
| `common_utils.py` | 不修改 | — | 0 |

---

## 五、架构设计

### 5.1 数据流

```
Tab1 UI                          SplitWorker                    split_one_video
─────────                        ───────────                    ───────────────
metadata 表
├── 无"视频序号"列 ──→ meta_map = {1: "A", 2: "B"} ──→ 所有视频共用 ──→ {name}_{obj_type}.mp4
│                                                              
└── 有"视频序号"列 ──→ meta_map = [{1:"A",2:"B"}, ──→ 视频0用第0个
                                    {1:"C",2:"D"}] ──→ 视频1用第1个  ──→ {name}_{obj_type}.mp4
```

### 5.2 meta_map 双格式约定

```python
# 格式一（旧）：dict → 所有视频共用
{1: "Mouse_1", 2: "Mouse_2", 3: "Mouse_3", 4: "Mouse_4"}

# 格式二（新）：list of dict → 按视频序号分配
[
    {1: "Video1_M1", 2: "Video1_M2", 3: "Video1_M3", 4: "Video1_M4"},
    {1: "Video2_M1", 2: "Video2_M2", 3: "Video2_M3", 4: "Video2_M4"},
]
```

### 5.3 判断逻辑

`SplitWorker._do_run()` 中：

```python
for i, v in enumerate(videos):
    if isinstance(self.meta_map, list):
        vid_meta = self.meta_map[i] if i < len(self.meta_map) else None
    else:
        vid_meta = self.meta_map  # 旧格式 dict，所有视频共用
    
    split_one_video(v, self.output_dir, vid_meta)
```

`split_one_video()` 无需修改 —— 它只接收单个 `{象限: 名称}` dict，list 拆解在 SplitWorker 层完成。

---

## 六、详细实现规格

### 6.1 `main.py` — metadata 表结构变更

#### 6.1.1 `_init_t1_meta_table()` 修改

新增"视频序号"为**第一列**：

```python
def _init_t1_meta_table(self):
    cols = ["视频序号", "名称", "象限"] + ['Cage', 'Sex', 'Genotype', 'Treatment']
    self.t1_meta_table.setColumnCount(len(cols))
    self.t1_meta_table.setHorizontalHeaderLabels(cols)
    self._t1_quick_fill(1, 4)  # 默认 1视频×4只鼠
```

#### 6.1.2 `_t1_quick_fill(n_videos, n_mice)` 重写

改为接收两个参数：

```python
def _t1_quick_fill(self, n_videos, n_mice=4):
    """生成 N 个视频 × M 只鼠的模板行"""
    total = n_videos * n_mice
    self.t1_meta_table.setRowCount(total)
    # 扫描表头定位列索引
    vid_col = name_col = quad_col = -1
    for j in range(self.t1_meta_table.columnCount()):
        hdr = self.t1_meta_table.horizontalHeaderItem(j).text() if self.t1_meta_table.horizontalHeaderItem(j) else ""
        if hdr == "视频序号":       vid_col = j
        elif hdr == "名称":         name_col = j
        elif hdr == "象限":         quad_col = j
    
    for i in range(total):
        vid_idx = i // n_mice + 1   # 视频序号从1开始
        quad   = (i % n_mice) + 1   # 象限1-N
        
        if vid_col >= 0:
            self.t1_meta_table.setItem(i, vid_col, QTableWidgetItem(str(vid_idx)))
        if name_col >= 0:
            self.t1_meta_table.setItem(i, name_col, QTableWidgetItem(f"Mouse_{i+1}"))
        if quad_col >= 0:
            self.t1_meta_table.setItem(i, quad_col, QTableWidgetItem(str(quad)))
    
    self.t1_meta_table.resizeColumnsToContents()
```

#### 6.1.3 `_build_meta_map_from_table()` 修改

检测"视频序号"列，分组构建：

```python
def _build_meta_map_from_table(self):
    table = self.t1_meta_table
    if table is None or table.rowCount() == 0:
        return None
    
    vid_col = name_col = quad_col = -1
    for j in range(table.columnCount()):
        hdr = table.horizontalHeaderItem(j).text() if table.horizontalHeaderItem(j) else ""
        if hdr == "视频序号":   vid_col = j
        elif hdr == "名称":     name_col = j
        elif hdr == "象限":     quad_col = j
    
    if name_col < 0:
        return None
    
    if vid_col < 0:
        # ---- 旧格式：无"视频序号"列，返回 dict ----
        meta_map = {}
        for i in range(table.rowCount()):
            name_item = table.item(i, name_col)
            if name_item and name_item.text().strip():
                quad = i + 1  # 默认按行号
                if quad_col >= 0 and table.item(i, quad_col):
                    try:
                        quad = int(table.item(i, quad_col).text().strip())
                    except (ValueError, TypeError):
                        pass
                meta_map[quad] = name_item.text().strip()
        return meta_map if meta_map else None
    
    else:
        # ---- 新格式：有"视频序号"列，返回 list of dict ----
        grouped = {}  # {视频序号: {象限: 名称}}
        for i in range(table.rowCount()):
            name_item = table.item(i, name_col)
            if not name_item or not name_item.text().strip():
                continue
            vid_text = table.item(i, vid_col).text().strip() if table.item(i, vid_col) else ""
            try:
                vid = int(vid_text)
            except (ValueError, TypeError):
                vid = 1  # 解析失败，归入第1个视频
            
            quad = i + 1
            if quad_col >= 0 and table.item(i, quad_col):
                try:
                    quad = int(table.item(i, quad_col).text().strip())
                except (ValueError, TypeError):
                    pass
            
            if vid not in grouped:
                grouped[vid] = {}
            grouped[vid][quad] = name_item.text().strip()
        
        # 按视频序号排序，转为 list（list 索引 = 视频序号-1）
        result = []
        for vid in sorted(grouped.keys()):
            result.append(grouped[vid])
        return result if result else None
```

#### 6.1.4 UI 布局变更 — 快捷填充区

替换原有两个按钮，改为参数化输入：

```python
# 替换原来的：
# tpl_btn.addWidget(QPushButton("4只鼠(1-4)", ...))
# tpl_btn.addWidget(QPushButton("3只鼠(1-3,跳过4)", ...))

# 改为：
tpl_btn.addWidget(QLabel("视频数:"))
self._t1_spin_videos = QSpinBox()
self._t1_spin_videos.setRange(1, 50)
self._t1_spin_videos.setValue(1)
self._t1_spin_videos.setFixedWidth(60)
tpl_btn.addWidget(self._t1_spin_videos)

tpl_btn.addWidget(QLabel("每视频鼠数:"))
self._t1_cmb_mice = QComboBox()
self._t1_cmb_mice.addItems(["4", "3", "2", "1"])
self._t1_cmb_mice.setFixedWidth(50)
tpl_btn.addWidget(self._t1_cmb_mice)

tpl_btn.addWidget(QPushButton("快速生成", 
    clicked=lambda: self._t1_quick_fill(
        self._t1_spin_videos.value(), 
        int(self._t1_cmb_mice.currentText())
    )))
tpl_btn.addStretch()
```

需要新增 import：`from PySide6.QtWidgets import ..., QSpinBox, QComboBox`

### 6.2 `common_workers.py` — SplitWorker 适配

#### 6.2.1 `__init__` 文档更新（不改签名）

```python
def __init__(self, raw_dir, output_dir, meta_map=None, trim_start=0, trim_end=0):
    """
    meta_map 支持两种格式:
      - dict {象限: 名称}    → 所有视频共用（旧行为）
      - list [{象限: 名称}]  → 按视频序号分配（新行为）
    """
```

#### 6.2.2 `_do_run` 按视频序号解包

在 `_do_run()` 的 for 循环开头，获取 `split_one_video` 前插入：

```python
for i, v in enumerate(videos):
    # 根据 meta_map 格式提取当前视频的命名映射
    if isinstance(self.meta_map, list):
        vid_meta = self.meta_map[i] if i < len(self.meta_map) else None
    else:
        vid_meta = self.meta_map  # dict 格式，所有视频共用
    
    if self.trim_start > 0 or self.trim_end > 0:
        ...
        ids, _, obj_type, skip_info = split_one_video(tmp_path, self.output_dir, vid_meta)
        ...
    else:
        ids, _, obj_type, skip_info = split_one_video(v, self.output_dir, vid_meta)
        ...
```

### 6.3 `common_utils.py` — 无需修改

`split_one_video()` 只接收单个 `{象限: 名称}` dict，list 拆解已在 SplitWorker 层完成，无需改动。

---

## 七、UI 交互设计

### 改动前

```
┌─ 小鼠信息录入 ─────────────────────────────────┐
│ 名称    │ 象限 │ Cage │ Sex │ Genotype │ ... │
│ Mouse_1 │  1   │      │     │          │     │
│ Mouse_2 │  2   │      │     │          │     │
│ Mouse_3 │  3   │      │     │          │     │
│ Mouse_4 │  4   │      │     │          │     │
├─────────────────────────────────────────────────┤
│ [添加行] [删除行] [+列] [-列] [保存CSV] [加载CSV]│
│ 快捷填充: [4只鼠(1-4)] [3只鼠(1-3,跳过4)]       │
└─────────────────────────────────────────────────┘
```

### 改动后

```
┌─ 小鼠信息录入 ───────────────────────────────────────┐
│ 视频序号 │ 名称    │ 象限 │ Cage │ Sex │ Genotype │ │
│    1     │ Mouse_1 │  1   │      │     │          │ │
│    1     │ Mouse_2 │  2   │      │     │          │ │
│    1     │ Mouse_3 │  3   │      │     │          │ │
│    1     │ Mouse_4 │  4   │      │     │          │ │
│    2     │ Mouse_5 │  1   │      │     │          │ │
│    2     │ Mouse_6 │  2   │      │     │          │ │
│    ...   │  ...    │ ...  │      │     │          │ │
├──────────────────────────────────────────────────────┤
│ [添加行] [删除行] [+列] [-列] [保存CSV] [加载CSV]    │
│ 视频数: [1▼]  每视频鼠数: [4▼]  [快速生成]           │
└──────────────────────────────────────────────────────┘
```

- 默认值：视频数=1，每视频鼠数=4 → 生成 4 行，行为 = v0.3.0 的 "4只鼠(1-4)"
- 视频数=3，每视频鼠数=4 → 生成 12 行（视频1-3各4行）
- 视频数=3，每视频鼠数=3 → 生成 9 行（视频1-3各3行，无用象限不填名/名称为空）

---

## 八、兼容性保证

| 场景 | 行为 |
|------|------|
| 表中有"视频序号"列 + 填了多个视频 | 按视频序号分配命名，无冲突 |
| 表中无"视频序号"列（旧 CSV 加载） | 回退到旧 dict 格式，所有视频共用一份命名 |
| raw_dir 只有 1 个视频 + 默认填 1×4 | = v0.3.0 行为，完全等价 |
| 视频数 > meta_map 中的视频组数 | 超出部分 `vid_meta=None` → 回退 `parse_filename()` |
| meta_map 中某视频的某象限名称为空 | `split_one_video` 自动跳过该象限（不生成视频） |
| 加载旧版 CSV（无"视频序号"列） | 表头自动补齐"视频序号"为第一列，数据行视频序号为空 → `_build_meta_map_from_table` 走旧 dict 路径 |
| 用户手动删除"视频序号"列 | `vid_col < 0` → 走旧 dict 路径 |

---

## 九、实施步骤

| 步骤 | 文件 | 操作 | 预估行数 |
|------|------|------|---------|
| 1 | `main.py` | import 增加 `QSpinBox, QComboBox` | +1 |
| 2 | `main.py` | 重写 `_init_t1_meta_table()` — 表头加"视频序号"列 | ~5 改 |
| 3 | `main.py` | 重写 `_t1_quick_fill(n_videos, n_mice)` | ~30 |
| 4 | `main.py` | 重写 `_build_meta_map_from_table()` — 检测视频序号列 + 分组 | ~35 |
| 5 | `main.py` | 替换快捷填充 UI（两个按钮 → spinbox + combo + 按钮） | ~15 |
| 6 | `common_workers.py` | `_do_run()` 中按 `isinstance(meta_map, list)` 解包 | ~20 |
| 7 | `main.py` | `_t1_load_meta()` 加载旧 CSV 时若无"视频序号"列自动补列 | ~8 |

**总预估：~114 行**，2 个文件。不超过 300 行、不跨 4 个文件，无需测试 Agent。

---

*本指南由 AI 助手（产品经理/架构师）编写，交付开发 Agent 执行实现。*
