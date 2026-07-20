# VERSION 0.3.4 UPDATE GUIDE

> **目标版本**: 0.3.4
> **前置版本**: 0.3.3（metadata 去重表 + 多文件夹追踪 + Flow 修复已实现）
> **更新类型**: 功能增强（文件管理断点入口 + 动态模式识别）
> **设计日期**: 2026-07-20

---

## 一、目标版本和前置条件

从 v0.3.3 升级。前置：文件管理表格、自动识别按钮、一键分类均已就位。

---

## 二、产品需求

### 2.1 文件管理断点入口

用户已有分割好的视频目录，不需重新分割，直接进入文件管理进行重命名/归类。

**新增入口**：Tab1 增加"或加载已有分割文件"区域，选择一个目录后：
- 递归扫描目录（含子目录）中的所有视频
- 直接填充文件管理表格
- 设置 `split_dir`、`split_done=True` 等状态

### 2.2 动态模式识别（替代静态规则）

v0.3.3 的"自动识别"只匹配 4 种固定字段（编号/基因型/性别/阶段），文件名格式稍有不规范就识别失败。

0.3.4 改为**三步走**：

```
1. 分析 → 系统分析全部文件名，自动检测命名模式
2. 验证 → 弹窗展示检测结果，用户确认或修正
3. 提取 → 按确认后的模式，将所有文件名拆解为结构化列
```

**示例**：

输入文件名 `CageA_WT_Male_phase1_1.mp4` `CageB_KO_Female_phase2_3.mp4`：

| 位置 | 检测类型 | 样本值 |
|------|---------|--------|
| 1 | 其他 | CageA |
| 2 | 基因型 | WT |
| 3 | 其他 | Male |
| 4 | 阶段 | phase1 |

用户可将"其他"修正为"笼号"、"性别" → 确认后全部文件名被准确拆解。

---

## 三、指标设计

无新行为学指标。

---

## 四、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 |
|------|---------|------------|---------|
| `common_utils.py` | 新增+替换 | 新增 `detect_filename_pattern()` + `classify_segment()` + `extract_by_pattern()`，替换 `auto_detect_meta()` | ~80 |
| `main.py` | 修改+新增 | 新增断点入口 UI + `_load_split_dir()`；新增模式验证对话框 `PatternVerifyDialog`；替换 `_file_table_auto_detect()` | ~100 |

**预估：~180 行，2 个文件。** 不跨 4 文件，不超 300 行，无需测试 Agent。

---

## 五、架构设计

### 5.1 文件管理断点入口数据流

```
Tab1 UI
├── [原始视频目录] → 分割 → 文件管理    （Flow A，已有）
│
└── [或加载已有分割目录] → 直接进入文件管理  （★ 新增断点入口）
    │  _load_split_dir()
    │  - 用户选目录 → 递归扫描所有视频
    │  - self.split_dir = 用户选的目录
    │  - self.split_done = True
    │  - self.out_dir = 用户选的输出目录（可选，不填则用 split 父目录）
    │  - _derive_paths(out_dir)
    │  - _populate_file_table()
    │  - _grp_file_mgmt.setVisible(True)
```

### 5.2 动态模式识别流程

```
用户点击 [自动识别]
    │
    ▼
detect_filename_pattern(filenames)
    │  1. 去除扩展名 + 末尾象限号
    │  2. 检测分隔符（_ / - / 空格）
    │  3. 逐位置分类：编号/基因型/性别/阶段/固定文本/其他
    │  4. 返回 pattern + segments
    │
    ▼
PatternVerifyDialog(pattern, segments)
    │  ┌─ 位置 │ 样本值 │ 检测类型 │ 修正为（下拉）─┐
    │  │  1   │ 001   │   编号   │ [编号  ▼]     │
    │  │  2   │ WT    │  基因型  │ [基因型 ▼]    │
    │  │  3   │ CageA │   其他   │ [笼号  ▼]     │  ← 用户修正
    │  └──────────────────────────────────────────┘
    │  模式预览: {编号}_{基因型}_{笼号}_{阶段}
    │                                          [确认]
    ▼
extract_by_pattern(filenames, confirmed_pattern, delimiter)
    │  按模式逐个解析文件名 → 结构化 dict
    │  → 追加为表格列
    │  → 刷新分类下拉选项
```

### 5.3 模式检测算法

```python
def classify_segment(values):
    """分类一个位置（所有文件同位置的取值集合）"""
    vals = [v for v in values if v]
    if not vals: return ("空", "")
    
    # 1. 全部是数字 → 编号
    if all(re.match(r'^\d+$', v) for v in vals):
        return ("编号", vals[0])
    
    # 2. 全部是基因型关键词
    upper = [v.upper() for v in vals]
    if all(v in ('WT','HET','KO','HOM') for v in upper):
        return ("基因型", vals[0])
    
    # 3. 全部是性别
    if all(v.upper() in ('F','M') for v in vals):
        return ("性别", vals[0])
    
    # 4. 全部是阶段格式 (phaseN / pN)
    if all(re.match(r'^(?:phase|p)\d+$', v, re.IGNORECASE) for v in vals):
        return ("阶段", vals[0])
    
    # 5. 全部相同 → 固定文本
    if len(set(vals)) == 1:
        return ("固定文本", vals[0])
    
    # 6. 其他（变化但无法识别）
    return ("其他", vals[0])
```

---

## 六、详细实现规格

### 6.1 `common_utils.py` — 替换 `auto_detect_meta()` 为模式检测体系

#### 6.1.1 新增 `detect_filename_pattern()`

```python
def detect_filename_pattern(filenames):
    """分析文件名列表，检测命名模式
    
    参数:
        filenames: 文件名列表（可含扩展名，可含路径）
    
    返回:
        {
            "pattern": "{编号}_{基因型}_{性别}_{阶段}",
            "segments": [
                {"position": 0, "label": "编号", "sample": "001"},
                ...
            ],
            "delimiter": "_",
            "positions": 4,
        }
        或 None（无法检测时）
    """
    import re
    from collections import Counter
    
    # 1. 清洗文件名：去扩展名 + 去末尾象限号（_1 ~ _4）
    stems = []
    for f in filenames:
        s = os.path.basename(f).rsplit('.', 1)[0]
        s = re.sub(r'[_\-\s][1-4]$', '', s)  # 去除 _1, -2,  3 等
        stems.append(s)
    
    if not stems:
        return None
    
    # 2. 检测分隔符（统计 _ / - / 空格 在文件名中的出现次数）
    delimiters = ['_', '-', ' ']
    counts = {d: sum(s.count(d) for s in stems) for d in delimiters}
    best_delim = max(counts, key=counts.get)
    if counts[best_delim] == 0:
        best_delim = '_'  # 默认
    
    # 3. 按分隔符拆分
    parts_list = [s.split(best_delim) for s in stems]
    max_parts = max(len(p) for p in parts_list)
    
    # 补齐短文件名（右侧补空字符串）
    for p in parts_list:
        while len(p) < max_parts:
            p.append('')
    
    # 4. 逐位置分类
    segments = []
    pattern_parts = []
    
    for pos in range(max_parts):
        values = [p[pos] for p in parts_list]
        label, sample = classify_segment(values)
        
        segments.append({
            "position": pos,
            "label": label,
            "sample": sample,
        })
        
        if label == "空":
            continue
        elif label == "固定文本":
            pattern_parts.append(sample)
        else:
            pattern_parts.append(f"{{{label}}}")
    
    return {
        "pattern": best_delim.join(pattern_parts),
        "segments": segments,
        "delimiter": best_delim,
        "positions": max_parts,
        "sample_count": len(stems),
    }
```

#### 6.1.2 新增 `classify_segment()`

（见 5.3 节伪代码）

#### 6.1.3 新增 `extract_by_pattern()`

```python
def extract_by_pattern(filenames, segments, delimiter='_'):
    """按确认后的模式提取结构化数据
    
    参数:
        filenames: 文件名列表
        segments:  模式段列表 [{"position":0, "label":"编号"}, ...]
        delimiter: 分隔符
    
    返回:
        [{ "编号": "001", "基因型": "WT", ... }, ...]
    """
    import re
    
    results = []
    for f in filenames:
        s = os.path.basename(f).rsplit('.', 1)[0]
        s = re.sub(r'[_\-\s][1-4]$', '', s)
        parts = s.split(delimiter)
        
        row = {}
        for seg in segments:
            pos = seg["position"]
            label = seg["label"]
            if label in ("空", "固定文本"):
                continue
            val = parts[pos] if pos < len(parts) else ""
            row[label] = val
        results.append(row)
    
    return results
```

#### 6.1.4 `auto_detect_meta()` 处理

保留函数本身不删除（已被 `_aggregate_meta_from_files()` 调用），但 `_file_table_auto_detect()` 不再使用它 —— 改用 `detect_filename_pattern()` + 对话框。

### 6.2 `main.py` — 断点入口 + 模式验证对话框

#### 6.2.1 新增：断点入口 UI

在 Tab1 的 raw/out 目录区域下方增加一行：

```python
# ---- 或加载已有分割文件（断点入口）----
g_load = QGroupBox("或加载已有分割文件（跳过分割，直接管理）")
load_l = QHBoxLayout(g_load)
load_l.addWidget(QLabel("分割文件目录:"))
self._t1_load_split = QTextEdit()
self._t1_load_split.setMaximumHeight(26)
load_l.addWidget(self._t1_load_split, 1)
load_l.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self._t1_load_split)))
load_l.addWidget(QLabel("输出目录(可选):"))
self._t1_load_out = QTextEdit()
self._t1_load_out.setMaximumHeight(26)
self._t1_load_out.setPlaceholderText("留空则用分割目录的父目录")
load_l.addWidget(self._t1_load_out, 1)
load_l.addWidget(QPushButton("选择", clicked=lambda: self._pick_dir(self._t1_load_out)))
btn_load = QPushButton("加载并管理文件")
btn_load.setStyleSheet("background:#FF9800;color:white;font-weight:bold;")
btn_load.clicked.connect(self._load_split_dir)
load_l.addWidget(btn_load)
l.addWidget(g_load)
```

#### 6.2.2 新增 `_load_split_dir()`

```python
def _load_split_dir(self):
    """断点入口：加载已有分割目录，直接进入文件管理"""
    split_dir = self._t1_load_split.toPlainText().strip()
    if not split_dir:
        QMessageBox.warning(self, "错误", "请选择分割文件目录")
        return
    if not os.path.isdir(split_dir):
        QMessageBox.warning(self, "错误", f"目录不存在: {split_dir}")
        return
    
    # 确定输出目录
    out = self._t1_load_out.toPlainText().strip()
    if not out:
        out = os.path.dirname(split_dir)  # 默认：split 的父目录
    
    self.split_dir = split_dir
    self.out_dir = out
    self._derive_paths(out)              # 派生 tracked/ analyzed/ 等目录
    self.split_done = True
    
    # 递归扫描所有视频
    video_files = glob.glob(os.path.join(split_dir, "**", "*.mp4"), recursive=True) + \
                  glob.glob(os.path.join(split_dir, "**", "*.avi"), recursive=True)
    self.mouse_ids = sorted(set(os.path.basename(f).rsplit('.', 1)[0] for f in video_files))
    
    # 填充文件管理表格 + 展开面板
    self._populate_file_table()
    self._grp_file_mgmt.setVisible(True)
    
    self.lbl1.setText(f"已加载: {len(self.mouse_ids)} 个视频文件")
    self._lbl2_split_status.setText(f"已加载分割视频: {len(self.mouse_ids)} 个 — 请点击开始追踪")
    self.btn_track.setEnabled(True)
    QMessageBox.information(self, "加载完成", f"已加载 {len(self.mouse_ids)} 个视频文件\n可进行重命名、归类操作")
```

#### 6.2.3 新增：模式验证对话框 `PatternVerifyDialog`

```python
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTableWidget, QComboBox

SEGMENT_LABELS = ["编号", "基因型", "性别", "阶段", "固定文本", "笼号", "处理", "日期", "其他", "忽略此段"]

class PatternVerifyDialog(QDialog):
    """命名模式验证和修正对话框"""
    
    def __init__(self, pattern_info, parent=None):
        super().__init__(parent)
        self.setWindowTitle("验证命名模式")
        self.setMinimumWidth(600)
        self.pattern_info = pattern_info
        self._build_ui()
    
    def _build_ui(self):
        layout = QVBoxLayout(self)
        
        # 提示
        hint = QLabel(f"从 {self.pattern_info['sample_count']} 个文件名中检测到以下模式，请确认或修正：")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        
        # Segments 表格
        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["位置", "样本值", "检测类型", "修正为"])
        segments = self.pattern_info["segments"]
        self._table.setRowCount(len(segments))
        
        self._combos = []  # 每行的修正下拉
        for i, seg in enumerate(segments):
            # 位置
            self._table.setItem(i, 0, QTableWidgetItem(str(seg["position"] + 1)))
            # 样本
            self._table.setItem(i, 1, QTableWidgetItem(seg["sample"]))
            # 检测类型
            detected = QTableWidgetItem(seg["label"])
            detected.setBackground(QColor("#fff3e0"))
            self._table.setItem(i, 2, detected)
            # 修正为（下拉）
            combo = QComboBox()
            combo.addItems(SEGMENT_LABELS)
            # 选中检测到的类型
            if seg["label"] in SEGMENT_LABELS:
                combo.setCurrentText(seg["label"])
            else:
                combo.setCurrentText("其他")
            self._table.setCellWidget(i, 3, combo)
            self._combos.append(combo)
        
        self._table.resizeColumnsToContents()
        layout.addWidget(self._table)
        
        # 分隔符选择
        delim_layout = QHBoxLayout()
        delim_layout.addWidget(QLabel("分隔符:"))
        self._delim_combo = QComboBox()
        self._delim_combo.addItems(["_", "-", " ", "."])
        current_delim = self.pattern_info.get("delimiter", "_")
        if current_delim in ["_", "-", " ", "."]:
            self._delim_combo.setCurrentText(current_delim)
        delim_layout.addWidget(self._delim_combo)
        delim_layout.addStretch()
        layout.addLayout(delim_layout)
        
        # 模式预览
        self._lbl_preview = QLabel()
        self._lbl_preview.setStyleSheet("background:#e8f5e9; padding:8px; font-family:monospace; font-size:12px;")
        layout.addWidget(self._lbl_preview)
        self._update_preview()
        
        # 连接信号：修正下拉变化时更新预览
        for combo in self._combos:
            combo.currentTextChanged.connect(lambda _: self._update_preview())
        self._delim_combo.currentTextChanged.connect(lambda _: self._update_preview())
        
        # 按钮
        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)
    
    def _update_preview(self):
        """根据当前修正和分隔符生成模式预览"""
        delim = self._delim_combo.currentText()
        parts = []
        for i, combo in enumerate(self._combos):
            label = combo.currentText()
            if label == "忽略此段":
                continue
            seg = self.pattern_info["segments"][i]
            if label == "固定文本":
                parts.append(seg["sample"] or f"seg{i+1}")
            else:
                parts.append(f"{{{label}}}")
        self._lbl_preview.setText(f"模式: {delim.join(parts)}")
    
    def get_confirmed_segments(self):
        """返回用户确认后的 segments 列表"""
        segments = []
        for i, combo in enumerate(self._combos):
            label = combo.currentText()
            if label == "忽略此段":
                continue
            seg = dict(self.pattern_info["segments"][i])
            seg["label"] = label
            segments.append(seg)
        return segments
    
    def get_confirmed_delimiter(self):
        return self._delim_combo.currentText()
```

#### 6.2.4 替换 `_file_table_auto_detect()`

用模式检测 + 对话框替代旧的简单正则：

```python
def _file_table_auto_detect(self):
    """动态模式检测：分析文件名 → 弹出验证对话框 → 提取列"""
    from common_utils import detect_filename_pattern, extract_by_pattern
    
    table = self.t1_file_table
    base_cols = len(FILE_TABLE_COLS)
    
    # 1. 收集所有当前文件名
    filenames = []
    for i in range(table.rowCount()):
        item = table.item(i, 2)  # "当前文件名"列
        if item and item.text().strip():
            filenames.append(item.text().strip())
    
    if not filenames:
        QMessageBox.warning(self, "提示", "没有可分析的文件名")
        return
    
    # 2. 检测模式
    pattern_info = detect_filename_pattern(filenames)
    if not pattern_info or not pattern_info.get("segments"):
        QMessageBox.information(self, "提示", "无法检测到明显的命名模式\n请手动编辑文件管理表格")
        return
    
    # 3. 弹出验证对话框
    dlg = PatternVerifyDialog(pattern_info, self)
    if dlg.exec() != QDialog.Accepted:
        return
    
    # 4. 获取确认后的模式
    confirmed_segments = dlg.get_confirmed_segments()
    confirmed_delim = dlg.get_confirmed_delimiter()
    
    if not confirmed_segments:
        return
    
    # 5. 提取数据
    extracted = extract_by_pattern(filenames, confirmed_segments, confirmed_delim)
    if not extracted:
        return
    
    # 6. 列名 = 所有非"固定文本"的 label
    extract_labels = [seg["label"] for seg in confirmed_segments
                      if seg["label"] not in ("固定文本", "空")]
    
    # 7. 移除之前的识别列
    while table.columnCount() > base_cols:
        table.setColumnCount(table.columnCount() - 1)
    
    # 8. 追加新列
    new_count = base_cols + len(extract_labels)
    table.setColumnCount(new_count)
    headers = FILE_TABLE_COLS + extract_labels
    table.setHorizontalHeaderLabels(headers)
    
    for i in range(min(len(extracted), table.rowCount())):
        row_data = extracted[i]
        for j, label in enumerate(extract_labels):
            val = row_data.get(label, "")
            item = QTableWidgetItem(val)
            item.setBackground(QColor("#e3f2fd"))  # 淡蓝色 = 自动识别
            table.setItem(i, base_cols + j, item)
    
    table.resizeColumnsToContents()
    
    # 9. 更新分类下拉
    self._cmb_classify.clear()
    self._cmb_classify.addItem("— 选择列 —")
    self._cmb_classify.addItem("同小鼠（按当前文件名）")
    for col in extract_labels:
        self._cmb_classify.addItem(col)
    self._cmb_classify.addItem("源视频")
    self._cmb_classify.addItem("新文件名")
    self._cmb_classify.addItem("目标子目录")
```

上方的 `_file_table_classify()` 逻辑不变（按列值填目标子目录）。

#### 6.2.5 需要新增的 import

```python
from PySide6.QtWidgets import ..., QDialog, QDialogButtonBox, QComboBox
from common_utils import detect_filename_pattern, extract_by_pattern
```

---

## 七、UI 交互设计

### Tab1 布局（v0.3.4）

```
┌─ 原始视频目录（分割入口）─────────────────────┐
│ [raw路径]  [out路径]                          │
├────────────────────────────────────────────────┤
│ ┌─ 或加载已有分割文件（断点入口）────────┐     │
│ │ 分割文件目录:[___] [选择]              │     │
│ │ 输出目录:    [___] [选择]              │     │
│ │                        [加载并管理文件]│     │
│ └────────────────────────────────────────┘     │
├─ 分割 + 裁剪设置 ──────────────────────────── │
├────────────────────────────────────────────────┤
│ [开始分割]                    进度条...        │
├────────────────────────────────────────────────┤
│ ┌─ 文件管理 ──────────────────────────────┐   │
│ │ ...                                     │   │
│ │ [按视频分组] [自动识别] [按列归类▼][执行]│   │
│ └─────────────────────────────────────────┘   │
└────────────────────────────────────────────────┘
```

两个入口独立工作：
- **分割入口**：选择 raw → 开始分割 → 文件管理（原 Flow A）
- **断点入口**：选择已有目录 → 加载并管理文件 → 直接进入文件管理（新 Flow B 入口）

### 模式验证对话框

```
┌─ 验证命名模式 ────────────────────────────────┐
│ 从 12 个文件名中检测到以下模式，请确认或修正： │
│                                               │
│ 位置│ 样本值   │ 检测类型 │ 修正为           │
│  1  │ CageA    │   其他   │ [笼号     ▼]    │
│  2  │ WT       │  基因型  │ [基因型    ▼]    │
│  3  │ Male     │   其他   │ [性别     ▼]     │  ← 用户修正
│  4  │ phase1   │   阶段   │ [阶段     ▼]    │
│                                               │
│ 分隔符: [_ ▼]                                 │
│                                               │
│ ┌───────────────────────────────────────┐     │
│ │ 模式: {笼号}_{基因型}_{性别}_{阶段}   │     │
│ └───────────────────────────────────────┘     │
│                                               │
│                     [取消]    [确认]           │
└───────────────────────────────────────────────┘
```

- 每行可修正：下拉包含 编号/基因型/性别/阶段/固定文本/笼号/处理/日期/其他/忽略此段
- 模式预览实时更新
- 分隔符可切换（支持 `_` `-` 空格 `.`）

---

## 八、兼容性保证

| 场景 | 行为 |
|------|------|
| 分割入口（原流程） | 完全不变 |
| 断点入口加载目录后 | 文件管理表格正常，后续 metadata/追踪/分析不变 |
| 断点入口不填输出目录 | 自动取分割目录的父目录为 out_dir |
| 文件名无明确模式 | `detect_filename_pattern` 返回 None → 提示"无法检测" |
| 用户取消模式对话框 | 不添加任何列，表格恢复原状 |
| 模式检测错误（如把"Male"识别为"其他"） | 用户在对话框中修正为"性别" |
| `auto_detect_meta()` 仍存在 | `_aggregate_meta_from_files` 继续使用（内部调用，用户无感知） |

---

## 九、实施步骤

| 步骤 | 文件 | 操作 | 预估行数 |
|------|------|------|---------|
| 1 | `common_utils.py` | 新增 `classify_segment()` | ~20 |
| 2 | `common_utils.py` | 新增 `detect_filename_pattern()` | ~40 |
| 3 | `common_utils.py` | 新增 `extract_by_pattern()` | ~20 |
| 4 | `main.py` | import 增加 `QDialog, QDialogButtonBox` | ~2 |
| 5 | `main.py` | 新增断点入口 UI（GroupBox + 2 个 QTextEdit + 按钮） | ~25 |
| 6 | `main.py` | 新增 `_load_split_dir()` | ~25 |
| 7 | `main.py` | 新增 `PatternVerifyDialog` 类 | ~60 |
| 8 | `main.py` | 重写 `_file_table_auto_detect()` 使用模式检测 + 对话框 | ~30 |

**预估：~222 行，2 个文件。** 不跨 4 文件，不超 300 行，无需测试 Agent。

---

## 十、与 v0.3.3 的关系

| 组件 | v0.3.3 | v0.3.4 |
|------|--------|--------|
| 自动识别 | `auto_detect_meta()` 静态 4 字段正则 | `detect_filename_pattern()` 动态模式检测 |
| 提取方式 | 直接追加 4 个固定列 | 弹出对话框 → 用户确认 → 提取任意列 |
| 文件管理入口 | 仅从分割后进入 | 新增独立断点入口 |
| 模式修正 | 不支持 | 对话框逐位置修正 |

`auto_detect_meta()` 函数保留（`_aggregate_meta_from_files` 仍使用），但文件管理表格的自动识别按钮改用新模式检测。

---

*本指南由 AI 助手（产品经理/架构师）编写，交付开发 Agent 执行实现。*
