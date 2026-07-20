# 项目版本报告 v0.3.1

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.3.1
> **上一版本**: 0.3.0.1
> **报告日期**: 2026-07-20
> **更新类型**: 功能增强 (多视频批量分割命名)

---

## 一、版本概述

v0.3.1 支持 raw_dir 下 **N 个视频的批量分割命名**。metadata 表新增"视频序号"列，meta_map 支持 `list of dict` 格式按视频序号分配命名，解决多视频同名覆盖问题。

---

## 二、用户收益

- raw_dir 下放入多个视频，每个视频 4 格（或 3 格），一次性完成分割
- 每只鼠独立命名，不再出现同名覆盖
- **完全向后兼容**：无"视频序号"列的旧 CSV / 旧行为完全不受影响

---

## 三、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 | 实际行数 |
|------|---------|------------|---------|---------|
| `main.py` | 修改 | `_init_t1_meta_table`, `_t1_quick_fill`, `_build_meta_map_from_table`, UI布局, `_t1_load_meta`, import | ~68 | ~80 |
| `common_workers.py` | 修改 | `SplitWorker.__init__`, `SplitWorker._do_run` | ~20 | ~21 |
| `common_utils.py` | 不修改 | — | 0 | 0 |

---

## 四、新增/修改功能

| 功能 | 状态 |
|------|------|
| metadata 表新增"视频序号"为第一列 | ✅ 实现 |
| `_t1_quick_fill(n_videos, n_mice)` 重写为 N×M 批量填充 | ✅ 实现 |
| `_build_meta_map_from_table()` 双格式输出（dict / list of dict） | ✅ 实现 |
| 快捷填充 UI 改为参数化（视频数 spinbox + 鼠数 combo） | ✅ 实现 |
| `SplitWorker._do_run()` 按 `isinstance(meta_map, list)` 解包 | ✅ 实现 |
| `_t1_load_meta()` 加载旧 CSV 时自动补齐"视频序号"列 | ✅ 实现 |

---

## 五、文件变更

### main.py

| 位置 | 变更类型 | 内容 |
|------|---------|------|
| L16 import | +1 | 新增 `QSpinBox` |
| L632-638 UI | ~+13/-4 | 快捷填充区替换为 spinbox+combo+按钮 |
| L1950-1954 `_init_t1_meta_table` | ~+3/-3 | 表头加"视频序号"，调用改为 `(1, 4)` |
| L1956-1979 `_t1_quick_fill` | ~+16/-12 | 重写为 `(n_videos, n_mice)`，视频序号循环填充 |
| L2024-2075 `_build_meta_map_from_table` | ~+38/-14 | 检测 vid_col，返回 dict（旧）或 list of dict（新） |
| L2009-2045 `_t1_load_meta` | +5/-1 | 旧 CSV 无"视频序号"列时自动补列 |

### common_workers.py

| 位置 | 变更类型 | 内容 |
|------|---------|------|
| L13-18 `__init__` docstring | +5/-2 | 文档说明双格式约定 |
| L39-43 `_do_run` | +6 | `isinstance(meta_map, list)` 解包为 `vid_meta` |
| L45-65 `_do_run` | -2/+2 | `self.meta_map` → `vid_meta`（两处） |

---

## 六、架构变更

### meta_map 双格式约定

```python
# 格式一（旧）：dict → 所有视频共用
{1: "Mouse_1", 2: "Mouse_2", 3: "Mouse_3", 4: "Mouse_4"}

# 格式二（新）：list of dict → 按视频序号分配
[
    {1: "V1_M1", 2: "V1_M2"},
    {1: "V2_M1", 2: "V2_M2"},
]
```

判断逻辑在 `SplitWorker._do_run()` 层完成，`split_one_video()` 无需修改。

### 数据流

```
Tab1 UI                SplitWorker              split_one_video
─────────              ───────────              ───────────────
无"视频序号"列 → dict  → 所有视频共用           → {name}_old.mp4
有"视频序号"列 → list  → 视频i用list[i]          → {name}_old.mp4
```

---

## 七、兼容性

| 场景 | 行为 |
|------|------|
| 默认 1视频×4只鼠 | = v0.3.0 行为，完全等价 |
| 多视频 + 有"视频序号"列 | 按视频序号分配命名，无冲突 |
| 无"视频序号"列（旧 CSV） | `_build_meta_map_from_table` → dict & `_t1_load_meta` 自动补列 |
| 视频数 > meta_map 视频组数 | 超出视频 `vid_meta=None` → 回退 `parse_filename()` |

---

## 八、更新日志

```
v0.3.1 (2026-07-20)
  - [feat] metadata 表新增"视频序号"列，支持多视频批量命名
  - [feat] _t1_quick_fill 支持 N×M 参数化填充（视频数 × 每视频鼠数）
  - [feat] _build_meta_map_from_table 双格式输出（dict / list of dict）
  - [feat] SplitWorker._do_run 按 isinstance(meta_map, list) 按视频解包
  - [feat] 快捷填充 UI 改为视频数 spinbox + 鼠数 combo
  - [feat] _t1_load_meta 加载旧 CSV 自动补齐"视频序号"列
```

---

*本文档随项目迭代持续更新。*
