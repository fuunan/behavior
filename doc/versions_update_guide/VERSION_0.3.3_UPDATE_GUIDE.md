# VERSION 0.3.3 UPDATE GUIDE

> **目标版本**: 0.3.3
> **前置版本**: 0.3.2（文件管理表格 + auto-name 分割已实现）
> **更新类型**: metadata 去重表 + 多文件夹追踪 + 自动识别 + 一键分类 + 信息流修复
> **设计日期**: 2026-07-20

---
## 一、目标版本和前置条件

从 v0.3.2 升级。前置：文件管理表格 + `split_one_video` auto-name 已就位。

---
## 二、产品需求

### 2.1 metadata 表去重（与文件管理表分离）

v0.3.2 中旧 metadata 表仍为"每象限一行"。3CT 里 10 只鼠 × 3 阶段 = 30 个文件，metadata 只需 10 行。

**文件管理表（1行/文件）≠ metadata 表（1行/鼠）。** 两张表独立，metadata 表在文件管理"应用"后自动扫描填充。

### 2.2 多文件夹追踪适配

用户按 phase 归类文件到 `split/phase1/` `split/phase2/` 子目录后，追踪和分析必须正常工作：

- TrackWorker 输出镜像子目录结构到 `tracked/csv/` 和 `tracked/background/`
- 所有分析插件（OF/NOR/EPM/3CT）改为递归扫描 CSV
- 背景图查找改为递归搜索

### 2.3 文件名自动识别 metadata

自动从文件名中提取：编号、基因型、性别、阶段。

识别规则（高容错，未识别不报错）：

| 字段 | 匹配规则 | 示例 |
|------|---------|------|
| 编号 | 开头的 1-4 位数字 | `001_WT_M_phase1` → `001` |
| 基因型 | WT/HET/KO/HOM（不区分大小写），单字母 W/H/K | `ko_m_1` → `KO` |
| 性别 | 独立的 F 或 M | `WT_F_01` → `F` |
| 阶段 | phase + 数字 或 p + 数字 | `WT_M_phase2` → `phase2` |

### 2.4 一键分类

用户选择一个分类依据列，文件管理表的"目标子目录"自动填充：

- **按阶段**：同一 phase 的文件归入 `phase1/` `phase2/` 等
- **按基因型**：`WT/` `KO/` 等
- **按同小鼠**：同一 mouse_id 的文件归入同名子目录

### 2.5 Flow A/B 修复

mask_dir 传递、3CT 数据源自动填充、calib_frames 输出、路径守卫、输入验证、状态集中管理。

---
## 三、指标设计

无新行为学指标。

---
## 四、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 |
|------|---------|------------|---------|
| `common_utils.py` | 新增 | `find_file_recursive()` + `auto_detect_meta()` | ~45 |
| `common_workers.py` | 修改 | `TrackWorker.run()` — 子目录镜像输出 + calib_frames | ~35 |
| `of_plugin.py` | 修改 | `OFAnalysisWorker.run()` — recursive glob + recursive bg find | ~5 |
| `nor_plugin.py` | 修改 | `NORAnalysisWorker.run()` + `_compute_arena_bounds()` + 备用入口 | ~6 |
| `epm_plugin.py` | 修改 | `EPMAnalysisWorker.run()` + 备用入口 | ~5 |
| `three_chamber_plugin.py` | 修改 | `_scan_by_suffix()` + `csv_names()` — recursive glob | ~5 |
| `main.py` | 修改+删除+新增 | metadata 去重表 + 自动识别 UI + 一键分类 + Flow A/B 入口修改 + 状态管理 | +180 / -75 |

**预估：+280 / -75 ≈ 净增 205 行，7 个文件。跨 4 文件 ✅ 超过 300 行边缘 → ⚠️ 建议启用测试 Agent。**

---
## 五、架构设计

### 5.1 两张表的分工

```
┌─ 文件管理表（1行/文件）──────────────────────┐
│ 源视频│象限│当前文件名│新文件名│子目录│[识别列]│
│                                              │
│ [按视频分组] [自动识别] [按列归类▼] [应用]    │
└──────────────────────────────────────────────┘
                    │ 点击「应用」
                    ▼
┌─ metadata 表（1行/鼠，去重）─────────────────┐
│ 名称  │Cage│Sex│Genotype│Treatment          │
│ （自动扫描填充 + 自动识别预填）               │
│ [+行] [-行] [+列] [-列] [保存] [加载]        │
└──────────────────────────────────────────────┘
```

### 5.2 Tab1 完整数据流

```
_do_run_split()
│   split_one_video → {basename}_{象限}.mp4
│
_on_split_done()
│   _populate_file_table()              # 文件管理表
│
用户操作（可选）：
│   [自动识别] → 解析文件名，新增临时列（编号/基因型/性别/阶段）
│   [按列归类▼] → 选一列 → 自动填目标子目录
│   手动编辑新文件名、子目录
│
点击「应用」
│   _apply_file_operations()            # rename + move 文件
│   _aggregate_meta_from_files()        # ★ 扫描去重 + 聚合识别结果 → metadata 表
│
用户确认 metadata → [保存CSV]
```

### 5.3 多文件夹追踪数据流

```
split/
├── phase1/WT-1.mp4  ──→ TrackWorker ──→ tracked/csv/phase1/WT-1.csv
│                                        tracked/bg/phase1/WT-1.png
├── phase2/WT-1.mp4  ──→              ──→ tracked/csv/phase2/WT-1.csv
│                                        tracked/bg/phase2/WT-1.png
└── phase3/WT-1.mp4  ──→              ──→ tracked/csv/phase3/WT-1.csv
                                         tracked/bg/phase3/WT-1.png

分析插件: recursive glob("**/*.csv") + recursive find bg
```

### 5.4 状态变量集中管理

```python
def _init_state(self):
    self.raw_dir = self.out_dir = self.split_dir = ""
    self.bg_dir = self.csv_dir = self.mask_dir = self.analyzed_dir = ""
    self.mouse_ids = []
    self.split_done = self.track_done = False

def _derive_paths(self, out_dir):
    if not out_dir: return
    self.split_dir    = os.path.join(out_dir, "split")
    self.bg_dir       = os.path.join(out_dir, "tracked", "background")
    self.csv_dir      = os.path.join(out_dir, "tracked", "csv")
    self.mask_dir     = os.path.join(out_dir, "tracked", "masks")
    self.analyzed_dir = os.path.join(out_dir, "analyzed")
```

---
## 六、详细实现规格

### 6.1 `common_utils.py` — 新增两个工具函数

#### 6.1.1 `find_file_recursive()` — 递归文件查找

```python
def find_file_recursive(base_dir, filename):
    """在 base_dir 及其子目录中递归查找文件，返回完整路径或 None"""
    for root, dirs, files in os.walk(base_dir):
        if filename in files:
            return os.path.join(root, filename)
    return None
```

#### 6.1.2 `auto_detect_meta()` — 文件名自动识别

```python
import re

def auto_detect_meta(filename):
    """从文件名自动识别元数据，容错度高，未识别返回空字符串
    
    返回: {"编号": str, "基因型": str, "性别": str, "阶段": str}
    """
    result = {"编号": "", "基因型": "", "性别": "", "阶段": ""}
    
    # 编号：匹配独立的 1-4 位数字（前后为边界或分隔符）
    m = re.search(r'(?:^|[_\s\-])(\d{1,4})(?:[_\s\-]|$|\.)', filename)
    if m:
        result["编号"] = m.group(1)
    
    # 基因型：WT/HET/KO/HOM（不区分大小写）
    m = re.search(r'\b(WT|HET|KO|HOM)\b', filename, re.IGNORECASE)
    if m:
        result["基因型"] = m.group(1).upper()
    else:
        # 单字母简写：独立的 W/H/K
        m = re.search(r'(?:^|[_\s\-])([WHKwhk])(?:[_\s\-]|$)', filename)
        if m:
            mapping = {'W': 'WT', 'H': 'HET', 'K': 'KO'}
            result["基因型"] = mapping.get(m.group(1).upper(), "")
    
    # 性别：独立的 F 或 M
    m = re.search(r'\b([FMfm])\b', filename)
    if m:
        result["性别"] = m.group(1).upper()
    
    # 阶段：phase 或 p 后跟数字
    m = re.search(r'(?:phase|p)[_\s\-]*(\d+)', filename, re.IGNORECASE)
    if m:
        result["阶段"] = f"phase{m.group(1)}"
    
    return result
```

### 6.2 `common_workers.py` — TrackWorker 子目录镜像 + calib_frames

```python
def run(self):
    os.makedirs(self.bg_dir, exist_ok=True)
    os.makedirs(self.csv_dir, exist_ok=True)
    videos = sorted(glob.glob(os.path.join(self.video_dir, "**", "*.avi"), recursive=True) +
                    glob.glob(os.path.join(self.video_dir, "**", "*.mp4"), recursive=True))
    total = len(videos)

    calib_frames_dir = os.path.join(os.path.dirname(self.bg_dir), "calib_frames")
    os.makedirs(calib_frames_dir, exist_ok=True)

    for i, v in enumerate(videos):
        name = os.path.basename(v).rsplit('.', 1)[0]
        
        # ★ 子目录镜像：计算相对路径，在输出端创建对应子目录
        rel_dir = os.path.relpath(os.path.dirname(v), self.video_dir)
        if rel_dir == '.':
            csv_out_dir = self.csv_dir
            bg_out_dir  = self.bg_dir
        else:
            csv_out_dir = os.path.join(self.csv_dir, rel_dir)
            bg_out_dir  = os.path.join(self.bg_dir, rel_dir)
            os.makedirs(csv_out_dir, exist_ok=True)
            os.makedirs(bg_out_dir, exist_ok=True)

        # mask_path 查找（不变）
        mask_path = None
        if self.mask_dir:
            for ext in ['.png', '.jpg', '.bmp']:
                mp = os.path.join(self.mask_dir, name + ext)
                if os.path.exists(mp):
                    mask_path = mp
                    break
        if not mask_path:
            mp = os.path.join(os.path.dirname(v), name + '_mask.png')
            if os.path.exists(mp):
                mask_path = mp

        # 追踪：输出到子目录镜像路径
        track_name, ok = track_one_mouse(v, bg_out_dir, csv_out_dir, mask_path)

        # calib_frames 同步
        bg_src = os.path.join(bg_out_dir, track_name + '.png')
        if os.path.exists(bg_src):
            import shutil
            shutil.copy2(bg_src, os.path.join(calib_frames_dir, track_name + '.png'))

        self.progress.emit(i + 1, total, f"追踪: {track_name}")
    self.finished.emit()
```

### 6.3 分析插件 — 递归扫描改造

所有分析插件（OF/NOR/EPM/3CT）中，仅改 CSV 扫描和背景图查找两处：

#### 6.3.1 CSV 扫描：`glob(*.csv)` → `glob("**/*.csv", recursive=True)`

影响位置（每个插件 1-2 处）：
- `of_plugin.py`: `OFAnalysisWorker.run()` L341 + `run_analysis()` L879
- `nor_plugin.py`: `_compute_arena_bounds()` L244 + `NORAnalysisWorker.run()` L663 + `run_analysis()` L1553
- `epm_plugin.py`: `EPMAnalysisWorker.run()` L473 + `run_analysis()` L1062
- `three_chamber_plugin.py`: `_scan_by_suffix()` L600 + `csv_names()` L612

改动模式：
```python
# 旧
csv_files = sorted(glob.glob(os.path.join(self.csv_dir, "*.csv")))

# 新
csv_files = sorted(glob.glob(os.path.join(self.csv_dir, "**", "*.csv"), recursive=True))
```

#### 6.3.2 背景图查找：`bg_dir/{name}.png` → `find_file_recursive(bg_dir, name + '.png')`

影响位置（每个插件的 run() 方法内）：

```python
# 旧
bg_path = os.path.join(self.bg_dir, name + '.png')

# 新
from common_utils import find_file_recursive
bg_path = find_file_recursive(self.bg_dir, name + '.png')
```

OF 插件特殊处理（有 `_OF` 后缀回退逻辑）：
```python
bg_path = find_file_recursive(self.bg_dir, name + '.png')
if not bg_path:
    bg_path = find_file_recursive(self.bg_dir, name + '_OF.png')
```

### 6.4 `main.py` — 核心变更

#### 6.4.1 metadata 表改造

metadata 表是文件管理"应用"后的第二步。**保留**旧的 UI 框架（QGroupBox + QTableWidget + 按钮），改造填充逻辑。

**保留**：`_init_t1_meta_table`, `_t1_meta_add_row/del_row`, `_t1_meta_add_col/del_col`, `_t1_save_meta`, `_t1_load_meta`

**删除**：`_t1_quick_fill()`, `_build_meta_map_from_table()`, 快捷填充按钮行

**metadata 面板初始隐藏**：
```python
self._grp_meta.setVisible(False)  # 等文件管理"应用"后才显示
```

#### 6.4.2 新增 `_aggregate_meta_from_files()`

扫描 split/ 去重 mouse_id，聚合自动识别结果，填充 metadata 表：

```python
def _aggregate_meta_from_files(self):
    """扫描 split/ 去重 mouse_id，聚合识别结果，填充 metadata 表"""
    videos = glob.glob(os.path.join(self.split_dir, "**", "*.mp4"), recursive=True) + \
             glob.glob(os.path.join(self.split_dir, "**", "*.avi"), recursive=True)
    
    # 提取唯一 mouse_id
    unique_ids = sorted(set(os.path.basename(v).rsplit('.', 1)[0] for v in videos))
    
    # 聚合：对每个 mouse_id，收集所有同名文件的自动识别结果，取第一个非空值
    from common_utils import auto_detect_meta
    meta_rows = []
    for mid in unique_ids:
        row = {"名称": mid, "Cage": "", "Sex": "", "Genotype": "", "Treatment": ""}
        # 找同名文件（可能在多个子目录中）
        for v in videos:
            if os.path.basename(v).rsplit('.', 1)[0] == mid:
                detected = auto_detect_meta(os.path.basename(v))
                if detected["性别"] and not row["Sex"]:
                    row["Sex"] = detected["性别"]
                if detected["基因型"] and not row["Genotype"]:
                    row["Genotype"] = detected["基因型"]
                if row["Sex"] and row["Genotype"]:
                    break
        meta_rows.append(row)
    
    # 填充表格
    table = self.t1_meta_table
    cols = ["名称", "Cage", "Sex", "Genotype", "Treatment"]
    table.setColumnCount(len(cols))
    table.setHorizontalHeaderLabels(cols)
    table.setRowCount(len(meta_rows))
    for i, row in enumerate(meta_rows):
        for j, key in enumerate(cols):
            table.setItem(i, j, QTableWidgetItem(row.get(key, "")))
    table.resizeColumnsToContents()
```

3CT 场景：30 文件 → 去重 10 个 mouse_id → 每个 mouse_id 的性别/基因型从命名中提取 → metadata 表 10 行。

#### 6.4.3 文件管理表 — 自动识别功能

##### 新增 UI 按钮

在文件管理面板的按钮行中增加：

```python
fm_btn.addWidget(QLabel("快捷操作:"))
self._btn_group_by_video = QPushButton("按视频分组", clicked=self._file_table_group_by_video)
fm_btn.addWidget(self._btn_group_by_video)

# ★ 新增：自动识别
self._btn_auto_detect = QPushButton("自动识别", clicked=self._file_table_auto_detect)
self._btn_auto_detect.setStyleSheet("background:#2196F3;color:white;")
fm_btn.addWidget(self._btn_auto_detect)

# ★ 新增：按列归类下拉
fm_btn.addWidget(QLabel("按列归类:"))
self._cmb_classify = QComboBox()
self._cmb_classify.addItem("— 选择列 —")
self._cmb_classify.setFixedWidth(120)
fm_btn.addWidget(self._cmb_classify)
self._btn_classify = QPushButton("执行", clicked=self._file_table_classify)
fm_btn.addWidget(self._btn_classify)

fm_btn.addStretch()
self._btn_apply_files = QPushButton("应用", ...)
```

##### `_file_table_auto_detect()`

```python
def _file_table_auto_detect(self):
    """自动识别文件名中的元数据，追加为表格临时列"""
    from common_utils import auto_detect_meta
    
    table = self.t1_file_table
    base_cols = len(FILE_TABLE_COLS)  # 原始列数
    
    # 移除之前的识别列（如果存在）
    while table.columnCount() > base_cols:
        table.setColumnCount(table.columnCount() - 1)
    
    # 追加 4 个识别列
    detect_cols = ["编号", "基因型", "性别", "阶段"]
    new_count = base_cols + len(detect_cols)
    table.setColumnCount(new_count)
    headers = FILE_TABLE_COLS + detect_cols
    table.setHorizontalHeaderLabels(headers)
    
    # 解析每行的当前文件名
    for i in range(table.rowCount()):
        src_item = table.item(i, 2)  # "当前文件名"列
        if not src_item:
            continue
        filename = src_item.text().strip()
        meta = auto_detect_meta(filename)
        for j, key in enumerate(detect_cols):
            val = meta.get(key, "")
            item = QTableWidgetItem(val)
            item.setBackground(QColor("#e3f2fd"))  # 淡蓝色标识为自动识别
            table.setItem(i, base_cols + j, item)
    
    table.resizeColumnsToContents()
    
    # 更新分类下拉选项：可用的识别列 + 特殊选项
    self._cmb_classify.clear()
    self._cmb_classify.addItem("— 选择列 —")
    self._cmb_classify.addItem("同小鼠（按当前文件名）")
    for col_name in detect_cols:
        self._cmb_classify.addItem(col_name)
    self._cmb_classify.addItem("源视频")
    self._cmb_classify.addItem("新文件名")
```

##### `_file_table_classify()`

```python
def _file_table_classify(self):
    """按选中列的值填充目标子目录"""
    choice = self._cmb_classify.currentText()
    if choice == "— 选择列 —":
        return
    
    table = self.t1_file_table
    headers = [table.horizontalHeaderItem(j).text() if table.horizontalHeaderItem(j) else ""
               for j in range(table.columnCount())]
    
    if choice == "同小鼠（按当前文件名）":
        # 按"当前文件名"列（列索引 2）作为子目录
        for i in range(table.rowCount()):
            item = table.item(i, 2)
            if item:
                table.setItem(i, 4, QTableWidgetItem(item.text().strip()))
    else:
        # 按指定列的值
        try:
            col_idx = headers.index(choice)
        except ValueError:
            return
        for i in range(table.rowCount()):
            item = table.item(i, col_idx)
            if item and item.text().strip():
                table.setItem(i, 4, QTableWidgetItem(item.text().strip()))
    
    table.resizeColumnsToContents()
```

#### 6.4.4 `_apply_file_operations()` 末尾

```python
def _apply_file_operations(self):
    # ... 原有 rename + move 逻辑不变 ...
    
    self._populate_file_table()             # 刷新文件管理表格
    self._aggregate_meta_from_files()       # ★ 去重 + 聚合识别 → metadata 表
    self._grp_meta.setVisible(True)         # ★ 展开 metadata 面板
    
    msg = f"完成: {renamed} 个重命名, {moved} 个移动"
    QMessageBox.information(self, "应用完成", msg)
```

#### 6.4.5 Flow A/B 修复（与上版相同）

| 方法 | 变更 |
|------|------|
| `_init_state()` + `_derive_paths()` | 新增，统一管理状态变量 |
| `_do_run_split()` | 改用 `_derive_paths(out)` |
| `_run_track()` | 传入 `mask_dir=self.mask_dir` |
| `_on_track_done()` | 增加 `_sync_3ct_sources()` |
| `_sync_3ct_sources()` | 新增：auto-fill 3CT Phase CSV 目录 |
| `_use_split_track()` | `os.path.isdir` 验证 + `_derive_paths` |
| `_use_existing()` | `os.path.isdir` 验证 + `_derive_paths` + `_sync_3ct_sources` |
| 保存类方法 | `if not self.out_dir` 守卫 |

实现代码见上版 0.3.3 指南第 6.2.6 ~ 6.2.11 节，此处不重复。

---
## 七、UI 交互设计

### Tab1 布局（v0.3.3 完整版）

```
┌─ 原始视频 / 输出目录 ─────────────────────────┐
│ [raw路径]  [out路径]                          │
├─ 分割模式 + 裁剪设置 ──────────────────────── │
│ ○ 四分分割  ○ 掩膜         开头[0]秒 结尾[0]秒│
├────────────────────────────────────────────────┤
│ [开始分割]                    进度条...        │
├────────────────────────────────────────────────┤
│ ┌─ 文件管理（重命名/归类）─ 1行/文件 ──────┐  │
│ │ 源视频│象限│当前文件名│新文件名│子目录│编号│..│
│ │ V1    │ 1  │001_WT_M │WT-1   │phase1│001 │WT│ ← 蓝色列=自动识别
│ │ V1    │ 2  │002_WT_F │WT-2   │phase1│002 │WT│
│ │ V2    │ 1  │001_KO_M │KO-1   │phase2│001 │KO│
│ │──────────────────────────────────────────│  │
│ │[按视频分组][自动识别][按列归类:阶段▼][执行]│  │
│ │                                   [应用]  │  │
│ └──────────────────────────────────────────┘  │
├────────────────────────────────────────────────┤
│ ┌─ 小鼠信息录入 ─ 1行/鼠（自动填充）─────┐   │
│ │ 名称  │Cage│Sex│Genotype│Treatment    │   │  ← 初始隐藏
│ │ WT-1  │    │ M │   WT   │             │   │    "应用"后
│ │ WT-2  │    │ F │   WT   │             │   │    自动展开
│ │ KO-1  │    │ M │   KO   │             │   │
│ │ [+行][-行][+列][-列][保存CSV][加载CSV]│   │
│ └────────────────────────────────────────┘   │
└────────────────────────────────────────────────┘
```

### 交互时序

```
1. [开始分割] → 文件管理表出现（30行 for 3CT）
2. [自动识别] → 追加蓝色识别列（编号/基因型/性别/阶段）
3. [按列归类: 阶段▼] [执行] → 目标子目录自动填充（phase1/phase2/phase3）
   或 [按列归类: 同小鼠▼] [执行] → 按鼠分组（WT-1/WT-2/...）
4. 手动微调 → [应用]
5. 文件改名/移动 + metadata 表自动展开（10行，性别/基因型预填）
6. 确认 → [保存CSV]
```

---
## 八、兼容性保证

| 场景 | 行为 |
|------|------|
| metadata 表初始隐藏 | 流程引导：先文件管理再填 metadata |
| 未使用自动识别 | metadata 表名称列仍自动填充，Sex/Genotype 为空 |
| 自动识别失败（不规范命名） | 对应列留空，不报错 |
| 文件在子目录中 | 递归扫描正常发现 |
| 同一 mouse_id 在多个子目录（3CT） | 去重为 1 行 metadata |
| TrackWorker 处理子目录视频 | 输出镜像子目录结构，无冲突 |
| 分析插件读 CSV | recursive glob 覆盖子目录 |
| 背景图在子目录 | `find_file_recursive` 递归查找 |
| 加载旧的 `mice_metadata.csv` | `_t1_load_meta()` 不变 |
| 空 out_dir | 路径守卫拦截 |

---
## 九、实施步骤

| 步骤 | 文件 | 操作 | 预估行数 |
|------|------|------|---------|
| 1 | `common_utils.py` | 新增 `find_file_recursive()` | ~8 |
| 2 | `common_utils.py` | 新增 `auto_detect_meta()` | ~37 |
| 3 | `common_workers.py` | `TrackWorker.run()` 子目录镜像输出 + calib_frames | ~35 |
| 4 | `of_plugin.py` | CSV glob 改 recursive + bg 改 recursive find（2处） | ~5 |
| 5 | `nor_plugin.py` | 同上（3处） | ~6 |
| 6 | `epm_plugin.py` | 同上（2处） | ~5 |
| 7 | `three_chamber_plugin.py` | CSV glob 改 recursive（2处） | ~5 |
| 8 | `main.py` | 新增 `_init_state()` + `_derive_paths()` | ~20 |
| 9 | `main.py` | `__init__` 调用 `_init_state()` | ~3 |
| 10 | `main.py` | metadata 面板 `setVisible(False)` | ~1 |
| 11 | `main.py` | 删除 `_t1_quick_fill()` + `_build_meta_map_from_table()` + 快捷填充按钮 | ~-78 |
| 12 | `main.py` | `_init_t1_meta_table()` 改为空初始化 | ~3 |
| 13 | `main.py` | 新增 `_aggregate_meta_from_files()` | ~40 |
| 14 | `main.py` | 新增文件管理表按钮行：自动识别 + 按列归类 | ~15 |
| 15 | `main.py` | 新增 `_file_table_auto_detect()` | ~35 |
| 16 | `main.py` | 新增 `_file_table_classify()` | ~25 |
| 17 | `main.py` | `_apply_file_operations()` 末尾增加聚合 + 面板展开 | ~4 |
| 18 | `main.py` | `_do_run_split()` 改用 `_derive_paths(out)` | ~3 |
| 19 | `main.py` | `_run_track()` 传入 `mask_dir=self.mask_dir` | ~2 |
| 20 | `main.py` | `_on_track_done()` 增加 `_sync_3ct_sources()` | ~2 |
| 21 | `main.py` | 新增 `_sync_3ct_sources()` | ~12 |
| 22 | `main.py` | `_use_split_track()` 验证 + `_derive_paths` | ~8 |
| 23 | `main.py` | `_use_existing()` 验证 + `_derive_paths` + `_sync_3ct_sources` | ~18 |
| 24 | `main.py` | 保存方法空路径守卫（4-5 处） | ~10 |

**预估：+298 / -78 ≈ 净增 220 行，7 个文件。⚠️ 跨 4+ 文件，建议启用测试 Agent。**

---
## 十、修复点汇总

| 编号 | 原缺陷 | 修复方式 |
|------|--------|---------|
| M1 | metadata 与文件管理表粒度相同 | 独立表，按 mouse_id 去重 |
| M2 | 命名不规范时 metadata 录入繁琐 | `auto_detect_meta()` 自动识别 + 聚合填充 |
| M3 | 文件分类需逐行手填子目录 | 一键分类：按列值批量填目标子目录 |
| T1 | 多文件夹追踪输出冲突 | TrackWorker 子目录镜像 + 插件递归扫描 |
| T2 | 分析插件无法读取子目录 CSV | 全部 glob 改为 `recursive=True` |
| T3 | 子目录背景图查找失败 | `find_file_recursive()` 递归搜索 |
| D1 | TrackWorker 不接收 mask_dir | `_derive_paths` 派生，传参 |
| D2 | 3CT 数据源为空 | `_sync_3ct_sources()` 自动填 |
| D3 | `calib_frames/` 从不创建 | TrackWorker 额外输出 |
| D4 | `_use_existing` 不验证输入 | `os.path.isdir()` 守卫 |
| D5 | 空 out_dir 静默错误 | 保存方法路径守卫 |
| D6 | 状态变量散落初始化 | `_init_state()` + `_derive_paths()` |

---

⚠️ 建议启用测试 Agent

- 预估变更 ~220 行（接近 300）
- 跨 7 个文件（超过 4 文件阈值）
- 涉及多插件递归改造（回归风险中等）

---
*本指南由 AI 助手（产品经理/架构师）编写，交付开发 Agent 执行实现。*
