# 项目版本报告 v0.3.3

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.3.3
> **上一版本**: 0.3.2
> **报告日期**: 2026-07-20
> **更新类型**: metadata 去重表 + 多文件夹追踪 + 自动识别 + 一键分类 + 信息流修复

---

## 一、版本概述

v0.3.3 从三个方向增强：**(1)** metadata 表与文件管理表分离，按 mouse_id 去重；**(2)** 全链路多文件夹支持（TrackWorker 子目录镜像 + 分析插件递归扫描）；**(3)** 文件名自动识别 + 一键分类 + Flow A/B 流程修复。

---

## 二、用户收益

- metadata 表去重：3CT 30 文件 → 10 行鼠信息，性别/基因型自动预填
- 文件归类后追踪/分析全链路正常（phase 子目录镜像输出）
- 一键"自动识别"从文件名提取编号/基因型/性别/阶段
- 一键"按列归类"自动填目标子目录

---

## 三、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 | 实际行数 |
|------|---------|------------|---------|---------|
| `common_utils.py` | 新增 | `find_file_recursive`, `auto_detect_meta` | ~45 | ~55 |
| `common_workers.py` | 修改 | `TrackWorker.run` — 子目录镜像 + calib_frames | ~35 | ~25 |
| `of_plugin.py` | 修改 | `OFAnalysisWorker.run`, `run_analysis` — recursive glob + bg find | ~5 | ~5 |
| `nor_plugin.py` | 修改 | `_compute_arena_bounds`, `NORAnalysisWorker.run`, `run_analysis` — recursive glob + bg find | ~6 | ~10 |
| `epm_plugin.py` | 修改 | `EPMAnalysisWorker.run`, `run_analysis` — recursive glob + bg find | ~5 | ~5 |
| `three_chamber_plugin.py` | 修改 | `_scan_by_suffix`, `csv_names`, bg find | ~5 | ~8 |
| `main.py` | 修改+新增 | `_init_state`, `_derive_paths`, `_aggregate_meta_from_files`, `_file_table_auto_detect`, `_file_table_classify`, `_sync_3ct_sources`, `__init__`, `_do_run_split`, `_run_track`, `_on_track_done`, `_use_split_track`, `_use_existing`, 文件管理按钮行, metadata 面板隐藏 | +180/-75 | +200/-80 |

---

## 四、新增/修改功能

| 功能 | 状态 |
|------|------|
| `find_file_recursive()` — 递归文件查找 | ✅ 实现 |
| `auto_detect_meta()` — 文件名自动识别（编号/基因型/性别/阶段） | ✅ 实现 |
| TrackWorker 子目录镜像输出 + calib_frames | ✅ 实现 |
| 所有分析插件 CSV glob 改为 recursive | ✅ 实现 |
| 所有分析插件 bg_path 改为 `find_file_recursive()` | ✅ 实现 |
| `_init_state()` + `_derive_paths()` 状态集中管理 | ✅ 实现 |
| metadata 表面板初始隐藏，应用后展开 | ✅ 实现 |
| 文件管理表"自动识别"按钮 → 追加蓝色识别列 | ✅ 实现 |
| 文件管理表"按列归类"下拉 + "执行"按钮 | ✅ 实现 |
| `_aggregate_meta_from_files()` — 去重聚合自动识别到 metadata 表 | ✅ 实现 |
| `_sync_3ct_sources()` — 自动填充 3CT Phase 目录 | ✅ 实现 |
| `_run_track()` 传入 `mask_dir` | ✅ 实现 |
| `_use_split_track` / `_use_existing` 路径验证 + `_derive_paths` | ✅ 实现 |

---

## 五、文件变更

### common_utils.py — +55 行

- `find_file_recursive(base_dir, filename)` — os.walk 递归查找
- `auto_detect_meta(filename)` — 正则匹配编号/基因型/性别/阶段

### common_workers.py — +25/-10 行

- TrackWorker.run(): 相对路径子目录镜像 (`csv_out_dir`/`bg_out_dir`) + `calib_frames/` 同步

### 分析插件（4 文件）— ~28 行

- CSV glob: `*.csv` → `**/*.csv` + `recursive=True`
- bg_path: `os.path.join(bg_dir, ...)` → `find_file_recursive(bg_dir, ...)`

### main.py — +200/-80 行

| 位置 | 变更 |
|------|------|
| `__init__` | 状态变量移入 `_init_state()` |
| 新增 `_init_state()` | 路径状态集中初始化（含 mask_dir） |
| 新增 `_derive_paths(out_dir)` | 统一派生 split/bg/csv/mask/analyzed 路径 |
| `_do_run_split` | 改用 `_derive_paths(out)` |
| `_run_track` | 传入 `mask_dir=self.mask_dir` |
| `_on_track_done` | 新增 `_sync_3ct_sources()` |
| `_use_split_track` | `os.path.isdir` 验证 + `_derive_paths` |
| `_use_existing` | `os.path.isdir` 验证 + `_derive_paths` + `_sync_3ct_sources` |
| metadata 面板 UI | `setVisible(False)` + `self._grp_meta` 引用 |
| 文件管理按钮行 | 新增"自动识别"+"按列归类"combo+"执行" |
| 新增 `_file_table_auto_detect()` | 解析文件名追加蓝色识别列 |
| 新增 `_file_table_classify()` | 按选中列批量填目标子目录 |
| 新增 `_aggregate_meta_from_files()` | 去重 + 聚合自动识别 → metadata 表 |
| 新增 `_sync_3ct_sources()` | 自动填充 Phase CSV 和 bg 目录 |
| `_apply_file_operations` 末尾 | 新增聚合 + `_grp_meta.setVisible(True)` |

---

## 六、架构变更

### 两张表分工（v0.3.3 最终态）

```
文件管理表（1行/文件）  →  [自动识别] → 追加临时列 →  [按列归类] → 填子目录
        ↓ [应用]
metadata 表（1行/鼠，去重）→  自动扫描 + 聚合识别结果 →  用户确认 →  [保存CSV]
```

### TrackWorker 子目录镜像

```
split/phase1/WT-1.mp4  →  tracked/csv/phase1/WT-1.csv
                           tracked/bg/phase1/WT-1.png
                           tracked/calib_frames/WT-1.png
```

---

## 七、兼容性

| 场景 | 行为 |
|------|------|
| 文件平铺（无子目录） | rel_dir='.' → 输出到根目录，与旧版一致 |
| 旧版 CSV 平铺 + 新版插件 recursive glob | `**/*.csv` 也匹配根目录，完全兼容 |
| 未使用自动识别 | metadata 表名称列仍自动填充，性别/基因型为空 |
| 自动识别失败 | 对应列留空，不报错 |

---

## 八、修复清单

| 编号 | 原缺陷 | 修复方式 |
|------|--------|---------|
| M1 | metadata 与文件管理表粒度相同 | 独立表，按 mouse_id 去重 |
| M2 | 命名不规范时 metadata 录入繁琐 | `auto_detect_meta()` + 聚合填充 |
| M3 | 文件分类需逐行手填子目录 | 一键分类下拉 + 执行 |
| T1 | 多文件夹追踪输出冲突 | TrackWorker 子目录镜像 |
| T2 | 分析插件无法读子目录 CSV | 全部 glob recursive |
| T3 | 子目录背景图查找失败 | `find_file_recursive()` |
| D1 | TrackWorker 不接收 mask_dir | `_derive_paths` 派生 + 传参 |
| D2 | 3CT 数据源为空 | `_sync_3ct_sources()` 自动填 |
| D3 | calib_frames/ 从不创建 | TrackWorker 额外输出 |
| D4 | _use_existing 不验证输入 | `os.path.isdir()` 守卫 |
| D6 | 状态变量散落初始化 | `_init_state()` + `_derive_paths()` |

---

## 九、更新日志

```
v0.3.3 (2026-07-20)
  - [feat] find_file_recursive() + auto_detect_meta() 工具函数
  - [feat] metadata 表去重分离，自动聚合识别结果
  - [feat] 文件管理表"自动识别"+"按列归类"一键操作
  - [feat] TrackWorker 子目录镜像输出 + calib_frames 同步
  - [feat] 全部分析插件递归扫描 CSV + 背景图
  - [feat] _init_state() + _derive_paths() 状态集中管理
  - [feat] _sync_3ct_sources() 自动填充 Phase 目录
  - [fix] _run_track() 传入 mask_dir
  - [fix] _use_split_track / _use_existing 输入验证
```

---

*本文档随项目迭代持续更新。*
