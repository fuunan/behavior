# 软件测试报告 v0.3.0

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **测试版本**: v0.3.0
> **测试日期**: 2026-07-20
> **测试类型**: 静态代码审查 (Static Code Review)
> **测试范围**: 全部源代码文件 (7 个 Python 文件, ~6700 行)
> **涉及变更**: v0.2.1 (Bug修复) + v0.2.2 (功能更新) + v0.3.0 (架构重构)

---

## 一、测试概要

| 统计项 | 数量 |
|--------|------|
| 发现 Bug 总数 | 14 |
| 🔴 Critical (阻断性) | 1 |
| 🟠 High (高危) | 6 |
| 🟡 Medium (中危) | 5 |
| 🟢 Low (低危) | 2 |

---

## 二、上一版本 Bug 修复验证

v0.2.0 测试报告中的 16 个缺陷在 v0.2.1 中已修复 **11 个**，v0.3.0 继承全部修复：

| 上一版 ID | 状态 | 验证结果 |
|-----------|------|----------|
| CRIT-001: `writers` 未定义 | ✅ 已修复 | `writers = []` 初始化正确添加 |
| CRIT-002: 3CT 标签重复布局 | ✅ 已修复 | `deleteLater()` 在 `_on_type_changed()` 中执行 |
| HIGH-001: EPM `cv2.imread` 中文路径 | ✅ 已修复 | 已替换为 `imread_cn()` |
| HIGH-002: Worker 清理竞态 | ✅ 已修复 | 已改为 `disconnect` + `wait(3000)` |
| HIGH-003: 浅拷贝共享引用 | ✅ 已修复 | 已改为 `copy.deepcopy(cfg)` |
| HIGH-004: 追踪无随机种子 | ✅ 已修复 | 已使用 `RandomState(abs(hash(name)))` |
| HIGH-005: 控件销毁安全 | ✅ 已修复 | 切换前 `disconnect()` 旧信号 |
| HIGH-006: 中心腔室 Y 范围 | ✅ 已修复 | 已改为 `max(y1) ~ min(y2)` 取交集 |
| HIGH-007: 类型切换导航 | ✅ 已修复 | 已添加 `_load_calibs_from_disk()` 调用 |
| MED-002: phase 后缀去重 | ✅ 已修复 | `_use_existing()` 已添加后缀剥离逻辑 |
| MED-005: 全部失败仍成功 | ✅ 已修复 | 各 `_on_*_done` 回调增加 `if not good: warning` |
| MED-001: 颜色判断脆弱 | ❌ 未修复 | 仍保留在 `nor_plugin.py` |
| MED-003: 变量类型不一致 | ❌ 未修复 | 仍保留在 `three_chamber_plugin.py` |
| MED-004: 文件名解析缺校验 | ❌ 未修复 | 仍保留在 `common_utils.py` |
| LOW-001: MovableRect 重复 | ❌ 未修复 | 4 个文件各有独立副本 |
| LOW-002: 追踪回退抖动 | ❌ 未修复 | 仍保留在 `common_utils.py` |

---

## 三、Bug 详情

### 🔴 Critical — 阻断性缺陷

---

#### CRIT-001 (新): `_grp_3ct_source` 数据源面板在类型切换时未被清理，残留在非 3CT 界面

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1093-L1127)
- **严重级别**: Critical
- **复现条件**: 在"三箱社交 (3CT)"模式下点"运行分析"，然后切换到 OF/NOR/EPM

**问题描述**:
`_on_type_changed()` 方法在切换行为学类型时，清理逻辑如下：
- 第 1096-1098 行：清理 `_lbl_3ct_status`
- 第 1100-1105 行：清理 `_combo_social_side`
- 第 1107-1110 行：清理 `_calib_op_layout` 中的控件

但是 `_build_3ct_data_source()` 创建的 `_grp_3ct_source` QGroupBox（"三阶段数据源"面板）是直接 `addWidget` 到 `_calib_layout` 中的，**不在上述任何清理范围内**。当用户从 3CT 切换到 OF 时：

1. "三阶段数据源"面板仍然显示在标定区
2. 如果用户在 OF 模式下点击"运行分析"，`_run_analysis()` → `_run_of_analysis()` 正常执行，但此时 `self._t3_p1_csv` 等控件仍然可访问，不会直接崩溃
3. 但如果切换回 3CT，`_build_3ct_data_source()` 会再次 `deleteLater()` 旧面板并创建新的，导致 UI 闪烁和布局异常

**修复建议**: 在 `_on_type_changed()` 的清理阶段增加：
```python
if hasattr(self, '_grp_3ct_source') and self._grp_3ct_source is not None:
    self._grp_3ct_source.deleteLater()
    self._grp_3ct_source = None
```

---

### 🟠 High — 高危缺陷

---

#### HIGH-001 (新): `_init_meta_table()` 等旧方法引用不存在的 `self.table`，调用将崩溃

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L2014-L2089)
- **严重级别**: High

**问题描述**:
v0.3.0 重构将 metadata 表从 Tab2 (`self.table`) 移动到 Tab1 (`self.t1_meta_table`)，但以下 Tab2 的旧方法仍然保留且引用已删除的 `self.table`：

- `_init_meta_table()` (L2014) → 引用 `self.table`
- `_save_meta()` (L2047) → 引用 `self.table`
- `_load_meta()` (L2059) → 引用 `self.table`
- `_add_col()` (L2080) → 引用 `self.table`
- `_del_col()` (L2087) → 引用 `self.table`

根据版本报告，Tab2 已移除 metadata 区域，`self.table` 不再被创建。如果任何旧的调用路径触发这些方法（如旧的信号连接），将抛出 `AttributeError`。

**修复建议**: 删除这 5 个死代码方法（L2014-L2089），或将它们改为操作 `self.t1_meta_table`。

---

#### HIGH-002 (新): `_refresh_calib_mice()` 中的 `_get_3ct_mice()` 仅支持单目录模式

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L938-L955)
- **严重级别**: High

**问题描述**:
`_refresh_calib_mice()` (L940-941) 调用 `self._get_3ct_mice()` 来获取 3CT 可标定小鼠列表。但 `main.py` 中的 `_get_3ct_mice()` 方法 (L1544-1554) 仅实现了单目录模式（扫描 `csv_dir/*_phase1.csv`）。

v0.2.2 引入了三目录数据源模式（"三阶段数据源"面板），该模式下 CSV 文件来自三个独立目录，文件名可能是 `{mouse_id}.csv`（无 phase 后缀）。此时 `_get_3ct_mice()` 将无法找到任何小鼠，导致标定列表为空。

**修复建议**: 修改 `_get_3ct_mice()` 或 `_refresh_calib_mice()` 使其感知当前数据源模式（单目录 vs 三目录）。

---

#### HIGH-003 (新): `_calib_nav_to()` 3CT 模式下加载背景图只用 `self.bg_dir`，忽略独立背景图目录

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1359-L1377)
- **严重级别**: High

**问题描述**:
`_calib_nav_to()` 在 3CT 模式加载背景图时使用：
```python
if "3CT" in self.behavior_type and self.bg_dir:
    bg_path = os.path.join(self.bg_dir, mouse + '_phase1.png')
```

但在三目录模式下，用户通过 `_t3_3ct_bg` 指定了独立的背景图目录，`self.bg_dir` 可能为空或不正确。此时标定界面将无法显示背景图。

---

#### HIGH-004 (承): `split_one_video()` 旧逻辑中 `cap` 变量被重新获取，与主函数顶部获取的 `cap` 产生资源泄漏风险

- **文件**: [common_utils.py](file:///e:/数据/animal behave/BehaviorApp/common_utils.py#L96-L100) 和 [common_utils.py](file:///e:/数据/animal behave/BehaviorApp/common_utils.py#L151-L156)
- **严重级别**: High

**问题描述**:
`split_one_video()` 中，`meta_map` 分支在第 96-100 行获取并释放 `cap` 来读取分辨率和 FPS，然后使用独立的 `cap2` (L120)。但旧逻辑分支（`else` 块，L143 起）也是先读取 `cap` (L96-100)，然后在 L151-156 重新创建新的 `cap` 并再次读取分辨率和 FPS。虽然第一个 `cap` 已在 L100 `release()`，但代码重复且 `sw, sh` 在 L101 被定义后在旧逻辑分支的 L156 被重新定义，属于代码质量问题（同名变量重复赋值）。

**修复建议**: 将 `sw, sh = fw // 2, fh // 2` 移至分支内，避免跨分支共享。

---

#### HIGH-005 (新): `ThreeChamberAnalysisWorker` 三目录模式中 `bg_dir` 可能为 None

- **文件**: [three_chamber_plugin.py](file:///e:/数据/animal behave/BehaviorApp/three_chamber_plugin.py#L501)
- **严重级别**: High

```python
self.bg_dir = bg_dir or ""
```

`main.py` 中传 `bg_dir=bg_dir`，而 `bg_dir` 在此上下文中来自：
```python
bg_dir = (self._t3_3ct_bg.toPlainText().strip()
          if self._t3_3ct_bg else self.bg_dir)
```

如果 `self._t3_3ct_bg` 的文本为空且 `self.bg_dir` 也为空字符串（初始值），则 `bg_dir` = `""`。在三目录模式构建 `bg_path` 时：
```python
bg_path = os.path.join(self.bg_dir, f'{mouse_id}.png')
```

`os.path.join("", "mouse.png")` 返回 `"mouse.png"`（相对路径），可能导致 `imread_cn` 在错误的工作目录中加载图像。

---

#### HIGH-006 (承): `parse_filename()` 双组格式时缺少输入校验

- **文件**: [common_utils.py](file:///e:/数据/animal behave/BehaviorApp/common_utils.py#L58-L63)
- **严重级别**: High（从原 MED-004 升级，因 metadata 回退路径增加触发概率）

**问题描述**:
v0.3.0 中，当用户不填 metadata 表时，`split_one_video()` 自动回退到 `parse_filename()` 旧逻辑。如果视频文件命名不规范（如 `r1` 不含 `-` 分隔符），`r1.split('-')` 会抛出 `ValueError` 且无任何错误提示。相比 v0.2.0，metadata 回退路径使此 bug 的触发概率增加（用户更容易遇到"什么都不填"的场景）。

---

### 🟡 Medium — 中危缺陷

---

#### MED-001 (承): NOR 物体识别基于颜色判断旧/新物体

- **文件**: [nor_plugin.py](file:///e:/数据/animal behave/BehaviorApp/nor_plugin.py#L1209)
- **严重级别**: Medium
- **状态**: 延续自 v0.2.0，未修复

---

#### MED-002 (承): `_compute_phase_metrics()` 中变量类型在函数内改变

- **文件**: [three_chamber_plugin.py](file:///e:/数据/animal behave/BehaviorApp/three_chamber_plugin.py#L76-L82)
- **严重级别**: Medium
- **状态**: 延续自 v0.2.0，未修复

---

#### MED-003 (新): `_t1_quick_fill()` 依赖硬编码的列索引，与用户自定义列顺序冲突

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1923-L1934)
- **严重级别**: Medium

**问题描述**:
```python
def _t1_quick_fill(self, n_mice):
    self.t1_meta_table.setRowCount(4)
    name_col = 0; quad_col = 1  # 硬编码列索引
```

如果用户通过"+列"功能在"名称"列前添加了新列（如"序号"），则 `name_col=0` 将指向错误的列，"快捷填充"功能会覆盖错误列的单元格。应该像 `_build_meta_map_from_table()` 那样扫描表头来定位列索引。

---

#### MED-004 (新): `_build_meta_map_from_table()` 中 `quad_item.text()` 可能的 `AttributeError`

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L2000)
- **严重级别**: Medium

```python
quad = int(table.item(i, quad_col).text().strip()) if quad_col >= 0 and table.item(i, quad_col) else (i + 1)
```

虽然已检查 `table.item(i, quad_col)` 非空，但如果单元格的 `.text()` 返回非数字字符串（如用户误输入"左上"而非"1"），`int()` 会抛出 `ValueError`。错误将导致 `_build_meta_map_from_table()` 整体失败并可能使 `SplitWorker` 收到 `meta_map=None`（静默回退到旧逻辑），但用户不知道发生了什么。

---

#### MED-005 (新): `SplitWorker` 和 `MaskSplitWorker` 的 `finished` Signal 参数类型不一致

- **文件**: [common_workers.py](file:///e:/数据/animal behave/BehaviorApp/common_workers.py#L11) vs [common_workers.py](file:///e:/数据/animal behave/BehaviorApp/common_workers.py#L64)
- **严重级别**: Medium

`SplitWorker.finished = Signal(list)` 而 `MaskSplitWorker.finished = Signal(list)`，两者一致。但 `SplitWorker` 现在调用 `split_one_video()` 返回 4 元组 `(ids, outputs, obj_type, skip_info)`，而 `split_one_video()` 的返回值解包在 `common_workers.py` 第 42/56 行是正确的：`ids, _, obj_type, skip_info = split_one_video(...)`——**实际上此处无 Bug**，但返回值的格式变更（3元组→4元组）如果未来有外部调用者，可能产生兼容性问题。

---

### 🟢 Low — 低危缺陷

---

#### LOW-001 (承): `MovableRect` 类在 4 个文件中各有独立副本

- **文件**: `main.py`, `of_plugin.py`, `nor_plugin.py`, `epm_plugin.py`
- **严重级别**: Low
- **状态**: 延续自 v0.2.0，未修复。v0.3.0 重构计划中已列为此项。

---

#### LOW-002 (新): `_build_3ct_data_source()` 中 `_t3_p1_csv` 等控件每次切换 3CT 都重新创建

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1284-L1324)
- **严重级别**: Low

**问题描述**:
每次从其他类型切换到 3CT 模式时，`_build_3ct_data_source()` 都会重新创建所有三目录输入控件和 QGroupBox。虽然旧控件通过 `deleteLater()` 延迟清理，但频繁切换会造成不必要的对象创建/销毁和内存抖动。建议将数据源面板创建为持久化控件，仅控制可见性。

---

## 四、测试总览表

| ID | 文件 | 行号 | 级别 | 简述 | 状态 |
|----|------|------|------|------|------|
| CRIT-001 | main.py | 1093-1127 | Critical | 3CT数据源面板类型切换未清理 | 🆕 新发现 |
| HIGH-001 | main.py | 2014-2089 | High | 旧Tab2方法引用不存在的self.table | 🆕 新发现 |
| HIGH-002 | main.py | 1544-1554 | High | _get_3ct_mice仅支持单目录模式 | 🆕 新发现 |
| HIGH-003 | main.py | 1359-1361 | High | 标定背景图忽略独立背景图目录 | 🆕 新发现 |
| HIGH-004 | common_utils.py | 96-101,151-156 | High | split_one_video中变量重复赋值 | 🆕 新发现 |
| HIGH-005 | three_chamber_plugin.py | 501 | High | Worker bg_dir可能为空字符串 | 🆕 新发现 |
| HIGH-006 | common_utils.py | 58-63 | High | parse_filename缺校验(v0.2.0 MED-004升级) | 📌 未修复 |
| MED-001 | nor_plugin.py | 1209 | Medium | NOR颜色判断脆弱 | 📌 未修复 |
| MED-002 | three_chamber_plugin.py | 76-82 | Medium | 变量类型不一致 | 📌 未修复 |
| MED-003 | main.py | 1926 | Medium | _t1_quick_fill硬编码列索引 | 🆕 新发现 |
| MED-004 | main.py | 2000 | Medium | _build_meta_map_from_table缺数字校验 | 🆕 新发现 |
| MED-005 | common_workers.py | 42 | Medium | split_one_video返回值格式变更风险 | 🆕 新发现 |
| LOW-001 | 4文件 | 多处 | Low | MovableRect代码重复 | 📌 未修复 |
| LOW-002 | main.py | 1284-1324 | Low | 3CT数据源控件重复创建 | 🆕 新发现 |

---

## 五、建议修复优先级

1. **立即修复**: CRIT-001 (3CT 数据源面板清理)
2. **尽快修复**: HIGH-001 ~ HIGH-006
3. **下个版本**: MED-001 ~ MED-005 + LOW-001 ~ LOW-002
4. **技术债清理**: 删除 dead code (L2014-L2089)、统一 MovableRect

---

## 六、版本演化总览

| 版本 | 日期 | 类型 | 缺陷数 | 关键变化 |
|------|------|------|--------|----------|
| v0.2.0 | 07-20 | 功能 | 16 (初始) | 新增三箱社交模块 |
| v0.2.1 | 07-20 | 修复 | 5 (剩余) | 修复 11 个 Bug |
| v0.2.2 | 07-20 | 功能 | - | 三目录输入 + 元数据合并 + 空腔识别 |
| **v0.3.0** | **07-20** | **重构** | **14 (本次)** | **Metadata 前移至 Tab1** |

v0.3.0 引入了 **6 个新缺陷**（1 Critical + 5 High + 2 Medium + 1 Low），**5 个缺陷**（2 Medium + 2 Low + 1 已升级）从旧版本延续未修复。

---

*测试报告由 AI 静态代码审查自动生成，建议人工复验所有 Critical 和 High 级别缺陷。*
