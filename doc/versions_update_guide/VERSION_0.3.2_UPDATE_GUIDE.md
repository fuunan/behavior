# VERSION 0.3.2 UPDATE GUIDE

> **目标版本**: 0.3.2
> **前置版本**: 0.3.0.1
> **更新类型**: 功能增强（两步走：先自动命名分割，再表格管理文件）
> **设计日期**: 2026-07-20
> **备注**: 本指南替代 VERSION_0.3.1（废弃"视频序号列"方案）

---

## 一、目标版本和前置条件

从 v0.3.0.1 升级。废弃 v0.3.1 的"视频序号列"方案，采用更自然的"先分割、后命名"工作流。

---

## 二、产品需求

### 当前 Bug

metadata 表固定 4 行，SplitWorker 对所有视频复用同一份 `meta_map`：

```
raw_dir/
├── Video1.avi  → 输出 Mouse_1_old.mp4, Mouse_2_old.mp4...
├── Video2.avi  → 输出 Mouse_1_old.mp4...  ← 覆盖！
└── Video3.avi  → 输出 Mouse_1_old.mp4...  ← 再次覆盖！
```

最终 split 目录只剩最后处理的那个视频的内容。

### 新工作流

```
┌──────────────┐     ┌──────────────────┐     ┌──────────────┐
│ 第一步：分割   │ ──→ │ 第二步：文件管理   │ ──→ │ 第三步：追踪   │
│ {原名}_{象限}  │     │ 重命名/归类/确认   │     │ 递归扫描 split │
│ 天然不冲突    │     │                  │     │              │
└──────────────┘     └──────────────────┘     └──────────────┘
```

1. 分割输出 `{原文件名}_{象限}.mp4`，天然唯一不冲突
2. 分割完成后展示文件表格，用户自由重命名、归类到子目录
3. 确认后批量执行

> **注意**：本版**保留**旧的 metadata 表不动。metadata 归并和信息流修复延后到 0.3.3。

---

## 三、指标设计

无新行为学指标。纯工程增强。

---

## 四、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 |
|------|---------|------------|---------|
| `common_utils.py` | 重写 | `split_one_video` — 移除 meta_map，auto-name 主路径 | ~65 |
| `common_workers.py` | 修改 | `SplitWorker` 移除 meta_map；`TrackWorker` 递归扫描 | ~15 |
| `main.py` | 修改+新增 | 新增文件管理面板 + 6 方法，修改 `_do_run_split`/`_on_split_done`/`_use_split_track` | ~120 |

**预估总变更：~200 行，3 个文件。** 无需测试 Agent。

---

## 五、架构设计

### 5.1 数据流

```
Tab1 分割（无 meta_map）
    │  split_one_video(video_path, output_dir)
    │  → 输出: {basename}_1.mp4, {basename}_2.mp4, ...
    │  → 返回: [ids], [output_paths], skip_info
    ▼
Tab1 文件管理表格（初始隐藏，分割完成后显示）
    │  扫描 split/ 目录 → 填充表格
    │  用户编辑 → 暂存内存
    ▼
点击「应用」
    │  批量 rename / move
    │
    ▼
Tab2 追踪（递归扫描 split/ 含子目录）
```

### 5.2 `split_one_video()` 简化

移除 `meta_map` 参数，永远按 `{basename}_{象限}.mp4` 输出，结合 `_quadrant_has_motion()` 跳过空象限。

### 5.3 旧 metadata 表

**不动。** 用户可在 metadata 表填写 Cage/Sex/Genotype/Treatment。分割仍用 auto-name，metadata 表不再参与命名。

---

## 六、详细实现规格

### 6.1 `common_utils.py` — `split_one_video()` 重写

```python
def split_one_video(video_path, output_dir):
    """四分分割视频 → 输出 {原文件名}_{象限}.mp4

    自动检测空象限跳过，保证多视频批量分割不重名。

    参数:
        video_path:  原始视频路径
        output_dir:  输出目录

    返回: (mouse_ids, output_paths, skip_info)
    """
    fn = os.path.basename(video_path)
    name = fn.rsplit('.', 1)[0]

    cap = cv2.VideoCapture(video_path)
    fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    sw, sh = fw // 2, fh // 2

    quadrants = [(0, 0, 1), (sw, 0, 2), (0, sh, 3), (sw, sh, 4)]

    active, skip_list = [], []
    for qx, qy, qnum in quadrants:
        if _quadrant_has_motion(video_path, qx, qy, sw, sh):
            active.append((qx, qy, qnum))
        else:
            skip_list.append(str(qnum))

    if not active:
        return [], [], "4格全空，已跳过"

    cap2 = cv2.VideoCapture(video_path)
    writers, outputs, ids = [], [], []
    for qx, qy, qnum in active:
        out = os.path.join(output_dir, f"{name}_{qnum}.mp4")
        outputs.append(out)
        ids.append(f"{name}_{qnum}")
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

    skip_info = f"跳过象限{','.join(skip_list)}" if skip_list else None
    return ids, outputs, skip_info
```

**关键变更**：
- 移除 `meta_map` 参数和整个 metadata 驱动分支
- 移除 `parse_filename()` 回退分支
- 输出固定 `{basename}_{象限}.mp4`
- 保留 `_quadrant_has_motion()` 空腔室跳过
- 返回值从 4 元组 → 3 元组 `(ids, outputs, skip_info)`

### 6.2 `common_workers.py`

#### 6.2.1 SplitWorker — 移除 meta_map

```python
class SplitWorker(QThread):
    """四分分割视频 → 单只小鼠，支持裁剪开头/结尾"""
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, raw_dir, output_dir, trim_start=0, trim_end=0):
        super().__init__()
        self.raw_dir = raw_dir
        self.output_dir = output_dir
        self.trim_start = trim_start
        self.trim_end = trim_end

    def run(self):
        try:
            self._do_run()
        except Exception as e:
            self.progress.emit(0, 1, f"错误: {e}")
            self.finished.emit([])

    def _do_run(self):
        os.makedirs(self.output_dir, exist_ok=True)
        videos = glob.glob(os.path.join(self.raw_dir, "*.avi"))
        videos += glob.glob(os.path.join(self.raw_dir, "*.mp4"))
        total = len(videos)
        all_ids = []

        for i, v in enumerate(videos):
            if self.trim_start > 0 or self.trim_end > 0:
                fd, tmp_path = tempfile.mkstemp(suffix='.mp4')
                os.close(fd)
                ok, dur, fps = trim_video(v, tmp_path, self.trim_start, self.trim_end)
                if ok:
                    ids, _, skip_info = split_one_video(tmp_path, self.output_dir)
                    all_ids.extend(ids)
                    msg = f"裁剪+分割: {os.path.basename(v)}"
                    if skip_info:
                        msg += f" [{skip_info}]"
                    self.progress.emit(i + 1, total, msg)
                else:
                    self.progress.emit(i + 1, total, f"裁剪失败: {os.path.basename(v)}")
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            else:
                ids, _, skip_info = split_one_video(v, self.output_dir)
                all_ids.extend(ids)
                msg = f"分割: {os.path.basename(v)}"
                if skip_info:
                    msg += f" [{skip_info}]"
                self.progress.emit(i + 1, total, msg)

        self.finished.emit(sorted(set(all_ids)))
```

#### 6.2.2 TrackWorker — 递归扫描（适配文件归类到子目录）

```python
def run(self):
    os.makedirs(self.bg_dir, exist_ok=True)
    os.makedirs(self.csv_dir, exist_ok=True)
    # ★ 递归扫描子目录（用户可能在文件管理中归类到子目录）
    videos = sorted(glob.glob(os.path.join(self.video_dir, "**", "*.avi"), recursive=True) +
                    glob.glob(os.path.join(self.video_dir, "**", "*.mp4"), recursive=True))
    total = len(videos)
    for i, v in enumerate(videos):
        name = os.path.basename(v).rsplit('.', 1)[0]
        # ... 其余逻辑不变 ...
        name, ok = track_one_mouse(v, self.bg_dir, self.csv_dir, mask_path)
        self.progress.emit(i + 1, total, f"追踪: {name}")
    self.finished.emit()
```

### 6.3 `main.py` — 核心变更

#### 6.3.1 `_do_run_split()` — 移除 meta_map

```python
def _do_run_split(self):
    raw = self.t1_raw.toPlainText().strip()
    out = self.t1_out.toPlainText().strip()
    if not raw or not out:
        QMessageBox.warning(self, "错误", "请设置路径")
        return
    self.raw_dir = raw
    self.out_dir = out
    self.split_dir = os.path.join(out, "split")
    self.bg_dir = os.path.join(out, "tracked", "background")
    self.csv_dir = os.path.join(out, "tracked", "csv")
    self.analyzed_dir = os.path.join(out, "analyzed")
    os.makedirs(self.split_dir, exist_ok=True)

    if self.split_mode == "mask":
        if self.mask_rect is None:
            QMessageBox.warning(self, "错误", "请先绘制掩膜区域")
            return

    self.pbar1.setVisible(True)
    self.btn_split.setEnabled(False)
    trim_s = self.t1_trim_start.value()
    trim_e = self.t1_trim_end.value()

    # 清理旧 worker（不变）
    ...

    if self.split_mode == "4way":
        # ★ 不再传 meta_map
        self.split_worker = SplitWorker(raw, self.split_dir, trim_start=trim_s, trim_end=trim_e)
    else:
        self.split_worker = MaskSplitWorker(raw, self.split_dir,
                                             self.mask_rect, self.mask_shape,
                                             self.mask_data, trim_s, trim_e)

    self.split_worker.progress.connect(lambda c, t, s: self._pb(self.pbar1, self.lbl1, c, t, s))
    self.split_worker.finished.connect(self._on_split_done)
    self.split_worker.start()
```

#### 6.3.2 `_on_split_done()` — 填充文件管理表格

```python
def _on_split_done(self, ids):
    self.mouse_ids = sorted(ids)
    self.split_done = True
    self.btn_split.setEnabled(True)
    self.lbl1.setText(f"分割完成: {len(self.mouse_ids)} 个视频文件")

    # ★ 填充文件管理表格 + 展开面板
    self._populate_file_table()
    self._grp_file_mgmt.setVisible(True)

    # 更新 Tab2 状态（不变）
    self._lbl2_split_status.setText(f"已分割: {len(self.mouse_ids)} 个视频文件 — 请点击开始追踪")
    self.btn_track.setEnabled(True)
```

#### 6.3.3 新增：文件管理面板 UI

在 Tab1 分割模式区域下方新增（metadata 表下方）：

```python
# ---- 文件管理面板（初始隐藏，分割完成后显示）----
self._grp_file_mgmt = QGroupBox("分割文件管理（重命名 / 归类到子目录）")
self._grp_file_mgmt.setVisible(False)
fm_l = QVBoxLayout(self._grp_file_mgmt)

self._lbl_fm_hint = QLabel("编辑「新文件名」和「目标子目录」列，点击「应用」执行操作")
self._lbl_fm_hint.setStyleSheet("color:#666; font-size:11px;")
fm_l.addWidget(self._lbl_fm_hint)

self.t1_file_table = QTableWidget()
self.t1_file_table.setAlternatingRowColors(True)
self.t1_file_table.setFont(QFont("Microsoft YaHei", 9))
fm_l.addWidget(self.t1_file_table)

fm_btn = QHBoxLayout()
fm_btn.addWidget(QLabel("快捷操作:"))
self._btn_group_by_video = QPushButton("按视频分组", clicked=self._file_table_group_by_video)
fm_btn.addWidget(self._btn_group_by_video)
fm_btn.addStretch()
self._btn_apply_files = QPushButton("应用", clicked=self._apply_file_operations)
self._btn_apply_files.setStyleSheet("background:#4CAF50;color:white;font-weight:bold;")
fm_btn.addWidget(self._btn_apply_files)
fm_l.addLayout(fm_btn)

l.addWidget(self._grp_file_mgmt)
```

表格列定义：

```python
FILE_TABLE_COLS = ["源视频", "象限", "当前文件名", "新文件名", "目标子目录"]
```

- "源视频"、"象限"、"当前文件名" — **只读**（灰色背景）
- "新文件名"、"目标子目录" — **可编辑**

#### 6.3.4 文件管理表格方法（4 个）

| 方法 | 说明 |
|------|------|
| `_populate_file_table()` | 递归扫描 `split/`，解析 `{basename}_{象限}` 格式，填充表格 |
| `_read_file_table_edits()` | 从表格回读用户编辑到 `self._file_ops` |
| `_apply_file_operations()` | 批量 rename + move |
| `_file_table_group_by_video()` | 按源视频自动填"目标子目录"列 |

##### `_populate_file_table()`

```python
def _populate_file_table(self):
    """扫描 split/ 目录，填充文件管理表格"""
    table = self.t1_file_table
    cols = FILE_TABLE_COLS
    table.setColumnCount(len(cols))
    table.setHorizontalHeaderLabels(cols)

    # 递归扫描
    split_dir = self.split_dir
    videos = glob.glob(os.path.join(split_dir, "**", "*.mp4"), recursive=True) + \
             glob.glob(os.path.join(split_dir, "**", "*.avi"), recursive=True)

    self._file_ops = []
    for v in sorted(videos):
        fn = os.path.basename(v)
        name_no_ext = fn.rsplit('.', 1)[0]
        quad = ""
        source = name_no_ext
        m = re.match(r'(.+)_([1-4])$', name_no_ext)
        if m:
            source = m.group(1)
            quad = m.group(2)
        self._file_ops.append({
            "src_path": v,
            "src_name": name_no_ext,
            "quadrant": quad,
            "source_video": source,
            "new_name": "",
            "target_subdir": "",
        })

    table.setRowCount(len(self._file_ops))
    for i, op in enumerate(self._file_ops):
        for j, key in enumerate(["source_video", "quadrant", "src_name"]):
            item = QTableWidgetItem(op[key])
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            item.setBackground(QColor("#f0f0f0"))
            table.setItem(i, j, item)
        for j, key in enumerate(["new_name", "target_subdir"], start=3):
            table.setItem(i, j, QTableWidgetItem(op[key]))
    table.resizeColumnsToContents()
```

##### `_read_file_table_edits()`

```python
def _read_file_table_edits(self):
    table = self.t1_file_table
    edit_keys = ["new_name", "target_subdir"]
    for i, op in enumerate(self._file_ops):
        for j, key in enumerate(edit_keys, start=3):
            item = table.item(i, j)
            if item:
                op[key] = item.text().strip()
```

##### `_apply_file_operations()`

```python
def _apply_file_operations(self):
    self._read_file_table_edits()
    if not self._file_ops:
        return
    split_dir = self.split_dir
    renamed = 0; moved = 0; errors = []

    for op in self._file_ops:
        src = op["src_path"]
        if not os.path.exists(src):
            continue
        current_path = src
        ext = os.path.splitext(src)[1]

        if op["new_name"]:
            new_path = os.path.join(os.path.dirname(src), op["new_name"] + ext)
            try:
                os.rename(current_path, new_path)
                current_path = new_path
                renamed += 1
            except OSError as e:
                errors.append(f"重命名失败: {os.path.basename(src)}: {e}")
                continue

        if op["target_subdir"]:
            subdir = os.path.join(split_dir, op["target_subdir"])
            os.makedirs(subdir, exist_ok=True)
            dest = os.path.join(subdir, os.path.basename(current_path))
            try:
                os.rename(current_path, dest)
                op["src_path"] = dest
                moved += 1
            except OSError as e:
                errors.append(f"移动失败: {os.path.basename(current_path)}: {e}")

    self._populate_file_table()
    msg = f"完成: {renamed} 个重命名, {moved} 个移动"
    if errors:
        msg += f"\n{len(errors)} 个错误:\n" + "\n".join(errors[:5])
    QMessageBox.information(self, "应用完成", msg)
```

##### `_file_table_group_by_video()`

```python
def _file_table_group_by_video(self):
    self._read_file_table_edits()
    for op in self._file_ops:
        if not op["target_subdir"]:
            op["target_subdir"] = op["source_video"]
    table = self.t1_file_table
    for i, op in enumerate(self._file_ops):
        item = table.item(i, 4)
        if item:
            item.setText(op["target_subdir"])
```

#### 6.3.5 `_use_split_track()` — 递归扫描

```python
def _use_split_track(self):
    ...
    # 旧（仅顶层）
    # self.mouse_ids = sorted(
    #     set(f.rsplit('.', 1)[0] for f in os.listdir(split_dir)
    #         if f.endswith(('.mp4', '.avi'))))

    # ★ 新（递归扫描子目录，适配文件管理归类功能）
    video_files = glob.glob(os.path.join(split_dir, "**", "*.mp4"), recursive=True) + \
                  glob.glob(os.path.join(split_dir, "**", "*.avi"), recursive=True)
    self.mouse_ids = sorted(set(os.path.basename(f).rsplit('.', 1)[0] for f in video_files))
    ...
```

#### 6.3.6 需要新增的 import

```python
import glob
import re
from PySide6.QtGui import QColor
```

---

## 七、UI 交互设计

### Tab1 布局（改动后）

```
┌─ 原始视频目录 ───────────────────────────────┐
│ [raw路径]                            [选择]  │
├─ 输出目录 ───────────────────────────────────┤
│ [out路径]                            [选择]  │
├─ 小鼠信息录入（为分割提供命名）— ⚠️ 保留但不再参与命名 │
│ [metadata表 — 仅用于填写 Cage/Sex 等元数据]   │
├─ 分割模式 ───────────────────────────────────┤
│ ○ 四分分割  ○ 掩膜截取                        │
├─ 裁剪: 开头 [0]秒  结尾 [0]秒                │
├───────────────────────────────────────────────┤
│ [开始分割]                 进度条...          │
├───────────────────────────────────────────────┤
│ ┌─ 分割文件管理（重命名 / 归类到子目录）┐     │
│ │ 源视频  │象限│当前文件名  │新文件名│子目录│    │
│ │ V1.avi │ 1  │V1.avi_1  │WT-C1-1│Group1│   │
│ │ V1.avi │ 2  │V1.avi_2  │WT-C1-2│Group1│   │
│ │ V2.avi │ 1  │V2.avi_1  │KO-D1-1│Group2│   │
│ │─────────────────────────────────────│     │
│ │ [按视频分组]                  [应用] │     │
│ └─────────────────────────────────────┘     │
└───────────────────────────────────────────────┘
```

- 旧 metadata 表**保留不动**（仅用于 Cage/Sex 等元数据，不参与命名）
- 文件管理面板**初始隐藏**，分割完成后自动展开
- 只读列灰色背景，可编辑列白色背景

---

## 八、兼容性保证

| 场景 | 行为 |
|------|------|
| raw_dir 有 N 个视频 | 各自输出 `{basename}_1~4.mp4`，永不冲突 |
| 用户不编辑文件管理表格 | 文件名保持 `{basename}_{象限}.mp4`，可后续再改 |
| 用户只填"新文件名"不填"目标子目录" | 文件留在 `split/` 根目录，仅重命名 |
| 用户填了"目标子目录" | 文件移入 `split/{子目录}/`，Tab2 递归扫描可达 |
| 空象限（无鼠活动） | 自动跳过，不生成文件，不出现在表格中 |
| 旧 metadata 表 | **保留不动**，仅用于 Cage/Sex/Genotype 填写，不参与命名 |
| `_build_meta_map_from_table()` | **保留不动**（无人调用但不影响） |

---

## 九、实施步骤

| 步骤 | 文件 | 操作 | 预估行数 |
|------|------|------|---------|
| 1 | `common_utils.py` | 重写 `split_one_video()` — 移除 meta_map，固定 auto-name | ~65 |
| 2 | `common_workers.py` | `SplitWorker` 移除 meta_map 参数和逻辑 | ~10 |
| 3 | `common_workers.py` | `TrackWorker.run()` glob 改为 recursive=True | ~5 |
| 4 | `main.py` | import 确认 `glob, re, QColor` | ~3 |
| 5 | `main.py` | `_do_run_split()` 移除 meta_map 调用 | ~3 |
| 6 | `main.py` | `_on_split_done()` 增加 `_populate_file_table()` + 面板展开 | ~5 |
| 7 | `main.py` | 新增文件管理面板 UI（GroupBox + 表格 + 按钮） | ~30 |
| 8 | `main.py` | 新增 `_populate_file_table()` | ~35 |
| 9 | `main.py` | 新增 `_read_file_table_edits()` | ~12 |
| 10 | `main.py` | 新增 `_apply_file_operations()` | ~35 |
| 11 | `main.py` | 新增 `_file_table_group_by_video()` | ~15 |
| 12 | `main.py` | `_use_split_track()` os.listdir → 递归 glob | ~5 |

**总预估：~223 行，3 个文件。** 无需测试 Agent。

---

*本指南由 AI 助手（产品经理/架构师）编写，交付开发 Agent 执行实现。*
