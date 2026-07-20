# 软件测试报告 v0.2.0

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **测试版本**: v0.2.0
> **测试日期**: 2026-07-20
> **测试类型**: 静态代码审查 (Static Code Review)
> **测试范围**: 全部源代码文件 (7 个 Python 文件, ~6400 行)

---

## 一、测试概要

| 统计项 | 数量 |
|--------|------|
| 发现 Bug 总数 | 16 |
| 🔴 Critical (阻断性) | 2 |
| 🟠 High (高危) | 7 |
| 🟡 Medium (中危) | 5 |
| 🟢 Low (低危) | 2 |

---

## 二、Bug 详情

### 🔴 Critical — 阻断性缺陷

---

#### CRIT-001: `split_one_video()` 中 `writers` 变量未定义，导致四分分割运行时崩溃

- **文件**: [common_utils.py](file:///e:/数据/animal behave/BehaviorApp/common_utils.py#L99-L113)
- **严重级别**: Critical
- **复现条件**: 当视频文件名解析为 `is2x2=True` 且 `len(ids)==4` 时（标准 OF/NOR 四合一画面分割）

**问题描述**:
代码中在第 100 行创建 `VideoWriter` 对象但未将其收集到 `writers` 列表变量中，随后第 110 行直接遍历不存在的 `writers` 变量：

```python
# 当前错误代码 (L99-L113):
else:
    for mid in ids[:4]:
        out = os.path.join(output_dir, f"{mid}_{obj_type}.mp4")
        outputs.append(out)
        w = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*'mp4v'), fps, (sw, sh))
    # ← 缺少: writers = [] 然后在循环中 writers.append(w)
    while True:
        ret, frame = cap2.read()
        if not ret:
            break
        regions = [frame[0:sh, 0:sw], frame[0:sh, sw:fw],
                   frame[sh:fh, 0:sw], frame[sh:fh, sw:fw]]
        for w, r in zip(writers, regions):  # ← NameError: name 'writers' is not defined
            w.write(r)
    for w in writers:  # ← 同样未定义
        w.release()
```

**影响**: OF/NOR 模式的四分分割功能完全不可用，用户点击"开始分割"后程序将崩溃。

**修复建议**:
```python
writers = []  # 在 for 循环前初始化
for mid in ids[:4]:
    out = os.path.join(output_dir, f"{mid}_{obj_type}.mp4")
    outputs.append(out)
    w = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*'mp4v'), fps, (sw, sh))
    writers.append(w)  # 添加到列表
```

---

#### CRIT-002: `_build_3ct_ops()` 每次类型切换时向布局重复添加 `_lbl_3ct_status` 控件

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1229-L1231)
- **严重级别**: Critical
- **复现条件**: 多次从其他行为学类型切换到"三箱社交 (3CT)"

**问题描述**:
`_build_3ct_ops()` 方法被 `_on_type_changed()` 调用，而 `_on_type_changed()` 中仅清理了 `_calib_op_layout`（操作按钮区），但 `_lbl_3ct_status` 是直接添加到 `_calib_layout` 中的。每次切换到 3CT 模式时，该控件都被重复 `addWidget`，导致：

1. 界面上出现大量重复的状态标签
2. 旧标签仍然可见但状态不更新（因为实例变量 `self._lbl_3ct_status` 指向最新的标签）
3. 内存泄漏（旧控件未 `deleteLater`）

**修复建议**:
在 `_on_type_changed()` 中增加对 `_lbl_3ct_status` 的清理，或将 `_lbl_3ct_status` 视为持久化控件（初始化一次后只更新文本）。

---

### 🟠 High — 高危缺陷

---

#### HIGH-001: EPM 插件掩膜生成使用 `cv2.imread` 而非 `imread_cn`，中文路径失败

- **文件**: [epm_plugin.py](file:///e:/数据/animal behave/BehaviorApp/epm_plugin.py#L784)
- **严重级别**: High

```python
img = cv2.imread(img_path)  # ← 中文路径会返回 None
```

应替换为：
```python
img = imread_cn(img_path)  # 项目已有的中文路径安全读取函数
```

---

#### HIGH-002: `_run_split()` 中旧 Worker 清理逻辑存在竞态条件

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L742-L750)
- **严重级别**: High

```python
if hasattr(self, 'split_worker') and self.split_worker is not None:
    try:
        if self.split_worker.isRunning():
            self.split_worker.quit()      # QThread.quit() 仅对 event-loop 线程有效
            self.split_worker.wait(2000)  # 非 event-loop Worker 无法被 quit 终止
    except Exception:
        pass
    self.split_worker = None
```

`QThread.quit()` 仅适用于有事件循环的线程。`SplitWorker`/`MaskSplitWorker` 的 `run()` 方法中没有事件循环，因此 `quit()` 无效。如果用户快速连续点击"开始分割"，可能导致多个 Worker 同时运行并写入同一输出目录，造成数据错乱或文件损坏。

---

#### HIGH-003: `_apply_all_calibs()` 使用浅拷贝，嵌套字典共享引用

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1591-L1603)
- **严重级别**: High

```python
for mid in self._calib_mice:
    self._calibs[mid] = dict(cfg)  # ← 浅拷贝：内部嵌套 dict 仍共享引用
```

当用户修改某只小鼠的标定后，由于内层 `{'arena': {...}, 'open_arms': [...]}` 等字典是共享引用的，会影响之前"应用到全部"的标定。

**修复建议**: 使用 `copy.deepcopy(cfg)`。

---

#### HIGH-004: `track_one_mouse()` 缺少随机种子，结果不可复现

- **文件**: [common_utils.py](file:///e:/数据/animal behave/BehaviorApp/common_utils.py#L278)
- **严重级别**: High

```python
rfs = np.random.choice(fc, n_s, replace=False)
```

未设置 `np.random.seed()`，每次追踪的背景帧采样不同，导致同一视频每次追踪的坐标结果不一致。这对科学研究数据的可重复性构成严重影响。

---

#### HIGH-005: `_build_3ct_ops()` 中 `_combo_social_side` 和 `_lbl_3ct_status` 在类型切换时被销毁但未重新创建前可能被引用

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1056-L1076)
- **严重级别**: High

`_on_type_changed()` 中调用 `item.widget().deleteLater()` 清空旧的 `_calib_op_layout` 时，会一起销毁上次创建的 `_combo_social_side` QComboBox。如果此时有 bound 信号尚未断开，可能导致访问已删除对象（segfault）。

---

#### HIGH-006: `_classify_chamber()` 在左右腔室不重叠时中心腔室的 Y 范围计算错误

- **文件**: [three_chamber_plugin.py](file:///e:/数据/animal behave/BehaviorApp/three_chamber_plugin.py#L29-L36)
- **严重级别**: High

```python
cx1 = min(left_rect['x2'], right_rect['x2'])
cx2 = max(left_rect['x1'], right_rect['x1'])
if cx1 < cx2:
    cy1 = min(left_rect['y1'], right_rect['y1'])
    cy2 = max(left_rect['y2'], right_rect['y2'])
```

当左右腔室的 Y 范围差异很大时（如左腔室 Y: 100-400，右腔室 Y: 200-500），中心区范围会覆盖 100-500，这会将腔室上方/下方的区域也错误地计入"中心"类别。预期行为应该是取交集而非并集。

---

#### HIGH-007: `_on_type_changed()` 切换行为学类型后未调用 `_update_tab3_nav()` 重新加载当前小鼠

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L1056-L1076)
- **严重级别**: High

方法末尾调用 `self._update_tab3_nav()` 但此时背景图场景已被 `_calib_scene.clear()` 清空，而 `_update_tab3_nav()` 在 `self._calib_mice` 非空时直接调用 `_calib_nav_to()`，这可能导致显示与当前行为学类型不匹配的背景图。

---

### 🟡 Medium — 中危缺陷

---

#### MED-001: NOR 物体识别基于颜色判断旧/新物体，过于脆弱

- **文件**: [nor_plugin.py](file:///e:/数据/animal behave/BehaviorApp/nor_plugin.py#L1209)
- **严重级别**: Medium

```python
is_old = (color.red() > 100)
```

通过颜色分量区分旧/新物体，如果将来调整颜色方案，此逻辑会失效。

---

#### MED-002: `_use_existing()` 中 `mouse_ids` 未过滤 phase 后缀文件

- **文件**: [main.py](file:///e:/数据/animal behave/BehaviorApp/main.py#L881-L899)
- **严重级别**: Medium

```python
csv_files = [f for f in os.listdir(csv) if f.endswith('.csv')]
self.mouse_ids = [f.replace('.csv', '') for f in csv_files]
```

当 csv_dir 中包含 `mouse1_phase1.csv`, `mouse1_phase2.csv` 等多个 phase 文件时，会产生重复的 mouse_id。

---

#### MED-003: `_compute_phase_metrics()` 中 `chambers` 变量先被 Python list 赋值后被 numpy array 覆盖

- **文件**: [three_chamber_plugin.py](file:///e:/数据/animal behave/BehaviorApp/three_chamber_plugin.py#L76-L82)
- **严重级别**: Medium

```python
chambers = []          # Python list
zones = []
for px, py in zip(xs, ys):
    chambers.append(...)
    zones.append(...)
chambers = np.array(chambers)  # 转为 numpy array
zones = np.array(zones)
```

虽非功能性 Bug，但这种在同一函数内改变变量类型的做法降低了代码可读性和类型安全性。

---

#### MED-004: `parse_filename()` 解析双组格式时未验证 range 格式

- **文件**: [common_utils.py](file:///e:/数据/animal behave/BehaviorApp/common_utils.py#L58-L63)
- **严重级别**: Medium

```python
elif len(id_parts) == 4:
    g1, r1, g2, r2 = id_parts
    s1, e1 = r1.split('-')
    s2, e2 = r2.split('-')
```

如果 `r1` 或 `r2` 中不含 `-`（格式异常），将抛出 `ValueError`，导致整个分割流程失败。缺乏格式校验和友好的错误提示。

---

#### MED-005: 分析完成后无论成功与否都弹出"完成"对话框

- **文件**: [of_plugin.py](file:///e:/数据/animal behave/BehaviorApp/of_plugin.py#L859-L868), [nor_plugin.py](file:///e:/数据/animal behave/BehaviorApp/nor_plugin.py#L1521-L1539), [epm_plugin.py](file:///e:/数据/animal behave/BehaviorApp/epm_plugin.py#L1036-L1045)
- **严重级别**: Medium

多个 `_on_*_done` 回调中，即使所有分析项都失败（全部带 `error`），仍然弹出 `QMessageBox.information` 显示"分析完成"。这会让用户在全部失败的情况下误以为分析成功。

---

### 🟢 Low — 低危缺陷

---

#### LOW-001: `MovableRect` 类在 4 个文件中各有独立副本

- **文件**: `main.py` L429, `of_plugin.py` L23, `nor_plugin.py` L103, `epm_plugin.py` L24
- **严重级别**: Low

四个文件中的 `MovableRect` 实现高度相似但有细微差异（颜色参数化方式、`set_default_pen` 方法的有无）。如果修复一个 Bug，需要同步修改 4 处，极易遗漏。版本报告中已将此列为待办项。

---

#### LOW-002: `track_one_mouse()` 跳跃帧回退逻辑可能导致坐标抖动

- **文件**: [common_utils.py](file:///e:/数据/animal behave/BehaviorApp/common_utils.py#L314-L335)
- **严重级别**: Low

当无法找到合适轮廓时（`flt` 和 `contours` 都为空），坐标回退到上一帧 `(lx, ly)`，连续多帧无检测会导致轨迹"卡住"而非平滑插值。

---

## 三、测试总览表

| ID | 文件 | 行号 | 级别 | 简述 |
|----|------|------|------|------|
| CRIT-001 | common_utils.py | 99-113 | Critical | `writers` 变量未定义导致四分分割崩溃 |
| CRIT-002 | main.py | 1229-1231 | Critical | 3CT状态标签重复添加到布局 |
| HIGH-001 | epm_plugin.py | 784 | High | 掩膜生成中文路径未使用 `imread_cn` |
| HIGH-002 | main.py | 742-750 | High | Worker 清理 quit() 对无事件循环线程无效 |
| HIGH-003 | main.py | 1600-1601 | High | 标定"应用到全部"浅拷贝导致共享引用 |
| HIGH-004 | common_utils.py | 278 | High | 追踪背景采样无随机种子 |
| HIGH-005 | main.py | 1056-1076 | High | 类型切换时可能访问已销毁控件 |
| HIGH-006 | three_chamber_plugin.py | 29-36 | High | 中心腔室 Y 范围应取交集而非并集 |
| HIGH-007 | main.py | 1056-1076 | High | 类型切换后导航重新加载不正确 |
| MED-001 | nor_plugin.py | 1209 | Medium | 颜色值判断物体身份脆弱 |
| MED-002 | main.py | 894-895 | Medium | `_use_existing` 未去重 phase 后缀 ID |
| MED-003 | three_chamber_plugin.py | 76-82 | Medium | 变量类型在函数内不一致 |
| MED-004 | common_utils.py | 58-63 | Medium | 文件名解析缺少格式校验 |
| MED-005 | 多处 | 多处 | Medium | 全部失败仍弹出成功提示 |
| LOW-001 | 4文件 | 多处 | Low | MovableRect 代码重复 |
| LOW-002 | common_utils.py | 314-335 | Low | 追踪无检测时坐标回退抖动 |

---

## 四、建议修复优先级

1. **立即修复**: CRIT-001 (`writers` 未定义), CRIT-002 (3CT 布局泄露)
2. **尽快修复**: HIGH-001 ~ HIGH-007
3. **下个版本**: MED-001 ~ MED-005
4. **技术债清理**: LOW-001 ~ LOW-002 (配合 v0.3.0 重构计划)

---

*测试报告由 AI 静态代码审查自动生成，建议人工复验所有 Critical 和 High 级别缺陷。*
