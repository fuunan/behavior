# 项目版本报告 v0.3.0

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.3.0
> **上一版本**: 0.2.2
> **报告日期**: 2026-07-20
> **更新类型**: 架构重构 (Major Release)

---

## 一、版本概述

v0.3.0 将 metadata 表从 Tab2 前移至 Tab1，使其成为 Split 阶段的命名数据源。用户可在分割前自定义小鼠名称，不再依赖文件名格式。

### 核心变更

```
改造前: Tab1 Split(按文件名解析命名) → Tab2 Track → Tab2 填metadata → Tab3
改造后: Tab1 填metadata → Tab1 Split(按metadata命名) → Tab2 Track → Tab3
```

---

## 二、用户收益

- 视频文件可以**任意命名**，不必包含 Group/Range/日期
- 小鼠名称**完全由用户自定义**（如 `WT-Saline-1`、`KO-Drug-3`）
- metadata 在分割时确定，Tab2/Tab3 自动继承
- **向后兼容**：不填 metadata 时自动回退到旧文件名解析

---

## 三、Metadata 表结构

| 列名 | 说明 | 示例 |
|------|------|------|
| `名称` | 用户自定义 mouse_id（必填） | `WT-C1-1` |
| `象限` | 2×2 网格位置 (1=左上/2=右上/3=左下/4=右下) | `1` |
| `Cage` | 笼号（可选） | `Cage1` |
| `Sex` | 性别（可选） | `M` / `F` |
| `Genotype` | 基因型（可选） | `WT` / `KO` |
| `Treatment` | 处理（可选） | `Saline` |

- 名称为空 → 该象限跳过（不生成视频）
- 用户可动态增删列（与旧 Tab2 功能一致）

---

## 四、文件变更

| 文件 | 变更类型 | 内容 |
|------|----------|------|
| `main.py` | +100/-25行 | Tab1 新增 metadata 表格 + 8个方法；Tab2 移除 metadata 区域；Split 传参 |
| `common_utils.py` | +40/-55行 | `split_one_video()` 新增 `meta_map` 参数 + metadata 驱动分支 |
| `common_workers.py` | +4/-1行 | `SplitWorker.__init__()` 接收 `meta_map` |

---

## 五、新增方法

| 方法 | 说明 |
|------|------|
| `_init_t1_meta_table()` | 初始化 Tab1 metadata 表格 |
| `_t1_quick_fill(n)` | 快捷填充 N 只鼠模板（3/4只） |
| `_t1_meta_add_row/del_row()` | 表格行操作 |
| `_t1_meta_add_col/del_col()` | 表格列操作 |
| `_t1_save_meta()` | 保存 metadata → `mice_metadata.csv` |
| `_t1_load_meta()` | 加载 metadata CSV |
| `_build_meta_map_from_table()` | 构建 `{象限: 名称}` 映射 |

---

## 六、`split_one_video()` 双模式

```
split_one_video(video_path, output_dir, meta_map=None)
├── meta_map is not None
│   └── metadata 驱动：按 {象限: 名称} 映射输出视频
│       └── 名称为空 → 跳过该象限
└── meta_map is None（回退）
    └── parse_filename() 驱动：0.2.2 旧逻辑
        ├── 文件名解析 mouse_id
        └── _quadrant_has_motion() 空腔检测
```

---

## 七、兼容性

| 场景 | 行为 |
|------|------|
| 用户填了 metadata（名称列非空） | metadata 驱动命名 |
| 用户不填 metadata（表为空） | 回退 `parse_filename()` 旧逻辑 |
| 旧版已分割数据 | Tab3 "加载已有数据" 入口不变 |
| 空腔室 | metadata 名称空 = 跳过；运动检测仍保留 |

---

## 八、更新日志

```
v0.3.0 (2026-07-20)
  - [feat] Tab1 新增 metadata 表格，分割前自定义小鼠命名
  - [feat] 快捷填充模板（4只鼠/3只鼠跳过4）
  - [feat] _build_meta_map_from_table() 构建象限→名称映射
  - [feat] split_one_video() 支持 metadata 驱动命名
  - [refactor] Tab2 移除 metadata 区域
  - [refactor] SplitWorker 接收 meta_map 参数
  - [fix] 完全向后兼容：无 metadata 时自动回退旧逻辑
```

---

*本文档随项目迭代持续更新。版本号规则：主版本号.次版本号.修订号 (Semantic Versioning 2.0)*
