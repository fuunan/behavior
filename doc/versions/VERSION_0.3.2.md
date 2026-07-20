# 项目版本报告 v0.3.2

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.3.2
> **上一版本**: 0.3.1
> **报告日期**: 2026-07-20
> **更新类型**: 功能增强（拆分两步走：先自动命名分割，再表格管理文件）

---

## 一、版本概述

v0.3.2 废弃 v0.3.1 的"视频序号列"方案，采用"先分割、后命名"工作流。分割阶段输出 `{原文件名}_{象限}.mp4` 天然无冲突，分割完成后通过文件管理表格统一重命名和归类。

---

## 二、用户收益

- raw_dir 下任意数量视频批量分割，命名永不冲突
- 分割后统一管理：表格化重命名、归类到子目录、录入元数据
- 一键"自动分组"按源视频归类，"应用"批量执行 rename/move
- `_quadrant_has_motion()` 自动跳过空象限
- 完全向后兼容：TrackWorker 递归扫描子目录

---

## 三、核心工作流

```
分割（auto-name） → 文件管理表格（重命名/归类/录metadata） → 应用 → 追踪（递归扫描）
```

---

## 四、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 | 实际行数 |
|------|---------|------------|---------|---------|
| `common_utils.py` | 重写 | `split_one_video` — 移除 meta_map，简化签名 | ~60 | ~55 |
| `common_workers.py` | 修改 | `SplitWorker.__init__`/`._do_run`, `TrackWorker.run` | ~15 | ~12 |
| `main.py` | 修改+新增 | 删除 `_t1_quick_fill`/`_build_meta_map_from_table`，新增 4 个文件管理方法，修改 `_do_run_split`/`_on_split_done`/`_use_split_track`，新增文件管理面板 UI | ~130 | ~155 |

---

## 五、新增/修改功能

| 功能 | 状态 |
|------|------|
| `split_one_video()` 移除 meta_map，固定 auto-name: `{basename}_{象限}.mp4` | ✅ 实现 |
| `SplitWorker` 移除 meta_map 参数和 list/dict 判断逻辑 | ✅ 实现 |
| `TrackWorker.glob` 改为 recursive=True（递归扫描子目录） | ✅ 实现 |
| 新增文件管理面板（GroupBox + QTableWidget + 按钮） | ✅ 实现 |
| `_populate_file_table()` 扫描 split/ 递归填充表格 | ✅ 实现 |
| `_read_file_table_edits()` 表格编辑回读 | ✅ 实现 |
| `_apply_file_operations()` 批量 rename/move + 生成 metadata CSV | ✅ 实现 |
| `_file_table_group_by_video()` 一键按源视频填子目录 | ✅ 实现 |
| `_on_split_done()` 填充表格 + 展开面板（不再自动跳 Tab2） | ✅ 实现 |
| `_use_split_track()` os.listdir → 递归 glob | ✅ 实现 |
| 移除快捷填充 UI（spinner+combo+按钮） | ✅ 实现 |
| 移除 `_t1_quick_fill()` / `_build_meta_map_from_table()` | ✅ 实现 |
| metadata 表保留为可选工具，不自动填充 | ✅ 实现 |

---

## 六、文件变更

### common_utils.py

| 位置 | 变更 | 内容 |
|------|------|------|
| `split_one_video()` | ~+55/-110 | 移除 meta_map 参数和 metadata/fallback 双分支，简化为单一 auto-name 路径，返回值 4→3 元组 |

### common_workers.py

| 位置 | 变更 | 内容 |
|------|------|------|
| `SplitWorker.__init__` | -6/+1 | 移除 meta_map 参数和 docstring |
| `SplitWorker._do_run` | -11/+4 | 移除 isinstance 判断，split_one_video 调用 3 返回值 |
| `TrackWorker.run` | -2/+2 | glob 改为 `**/*.mp4` recursive |

### main.py

| 位置 | 变更类型 | 内容 |
|------|---------|------|
| L6 import | +1 | 新增 `re` |
| L616-632 UI | -22 | 移除快捷填充 UI（spinbox+combo+按钮行） |
| L707-730 UI | +28 | 新增文件管理面板 GroupBox（表格 + 按钮） |
| L805-806 `_do_run_split` | -2/+1 | 移除 `_build_meta_map_from_table()` 调用和 meta_map 传参 |
| L819-823 `_on_split_done` | +4/-2 | 增加 `_populate_file_table()` + 面板展开，移除自动跳 Tab2 |
| L912-916 `_use_split_track` | -2/+3 | os.listdir → 递归 glob |
| L1971-1976 `_init_t1_meta_table` | -2/+2 | 移除"视频序号"列，不再 auto-fill |
| ~L1978-2121 | -23/+148 | 删除 `_t1_quick_fill` 和 `_build_meta_map_from_table`，新增 4 个文件管理方法 |

---

## 七、架构变更

### split_one_video 简化

```python
# 旧（v0.3.1）
def split_one_video(video_path, output_dir, meta_map=None):
    # 双分支：meta_map元数据驱动 / parse_filename回退
    return ids, outputs, obj_type, skip_info

# 新（v0.3.2）
def split_one_video(video_path, output_dir):
    # 单一 auto-name 路径: {basename}_{象限}.mp4
    # 用 _quadrant_has_motion() 跳过空象限
    return ids, outputs, skip_info
```

### 数据流

```
分割 → {basename}_1~4.mp4
  ↓
文件管理表格（用户编辑）
  ↓ 点击"应用"
rename/move + 生成 mice_metadata.csv
  ↓
TrackWorker 递归扫描 split/ 含子目录
```

---

## 八、兼容性

| 场景 | 行为 |
|------|------|
| 1 个视频 raw_dir | 输出 `{name}_1~4.mp4`，表格 4 行 |
| N 个视频 raw_dir | 各自 `{name}_1~4.mp4`，永不冲突 |
| 用户不编辑表格 | 保持 `{name}_{象限}.mp4` |
| 只填"新文件名" | 文件留在 split/，仅重命名 |
| 填了"目标子目录" | 文件移入 `split/{子目录}/`，Tab2 递归可达 |
| 空象限 | 自动跳过，不出现在表格中 |
| 旧版 metadata 表 | 保留加载/保存，作为可选工具 |
| Tab3 分析 | 无影响 — 分析插件读 `tracked/csv/` |

---

## 九、更新日志

```
v0.3.2 (2026-07-20)
  - [feat] split_one_video 移除 meta_map，固定 auto-name 命名
  - [feat] 新增文件管理面板（重命名/归类/元数据录入）
  - [feat] _populate_file_table 递归扫描 split/ 填充表格
  - [feat] _apply_file_operations 批量 rename/move + 生成 metadata CSV
  - [feat] _file_table_group_by_video 一键按源视频分组
  - [feat] TrackWorker 递归扫描子目录（支持归类后的追踪）
  - [feat] _on_split_done 不再自动跳 Tab2，展示文件管理面板
  - [refactor] 移除 meta_map 机制和 _t1_quick_fill / _build_meta_map_from_table
  - [refactor] metadata 表改为可选工具，不再参与分割流程
```

---

*本文档随项目迭代持续更新。*
