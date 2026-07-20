# 项目版本报告 v0.3.4

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.3.4
> **上一版本**: 0.3.3
> **报告日期**: 2026-07-20
> **更新类型**: 功能增强（文件管理断点入口 + 动态模式识别）

---

## 一、版本概述

v0.3.4 从两个方向增强：
**(1)** 新增文件管理断点入口，用户可跳过分割步骤直接加载已有分割目录进行管理；
**(2)** 将静态正则"自动识别"升级为动态模式检测 + 验证对话框，用户可逐位置修正识别结果，支持任意列名。

---

## 二、用户收益

- 已有分割视频不需重新分割，直接"加载并管理文件"
- 模式检测自动适配任意命名格式（`CageA_WT_Male_phase1_1.mp4` 等）
- 用户可逐列修正识别类型（笼号/性别/处理/日期…），不再受限于 4 种固定字段
- 模式预览实时更新，确认后全表自动拆解

---

## 三、受影响范围

| 文件 | 变更类型 | 涉及函数/类 | 预估行数 | 实际行数 |
|------|---------|------------|---------|---------|
| `common_utils.py` | 新增 | `classify_segment`, `detect_filename_pattern`, `extract_by_pattern` | ~80 | ~125 |
| `main.py` | 修改+新增 | 断点入口 UI, `_load_split_dir`, `PatternVerifyDialog`, `_file_table_auto_detect` 重写 | ~100 | ~130 |

---

## 四、新增/修改功能

| 功能 | 状态 |
|------|------|
| `classify_segment()` — 逐位置分类（编号/基因型/性别/阶段/固定文本/其他） | ✅ 实现 |
| `detect_filename_pattern()` — 自动检测分隔符 + 命名模式 | ✅ 实现 |
| `extract_by_pattern()` — 按确认模式批量提取结构化数据 | ✅ 实现 |
| 断点入口 UI（或加载已有分割文件区域） | ✅ 实现 |
| `_load_split_dir()` — 递归扫描 + 填充文件管理表格 | ✅ 实现 |
| `PatternVerifyDialog` — 模式验证和修正对话框 | ✅ 实现 |
| `_file_table_auto_detect()` 重写为三步走（检测→验证→提取） | ✅ 实现 |
| `auto_detect_meta()` 保留（`_aggregate_meta_from_files` 仍使用） | ✅ 保留 |

---

## 五、文件变更

### common_utils.py — +125 行

| 位置 | 变更 |
|------|------|
| `classify_segment(values)` | 逐位置分类：编号/基因型/性别/阶段/固定文本/其他 |
| `detect_filename_pattern(filenames)` | 清洗文件名 → 检测分隔符 → 拆分 → 逐位分类 → 返回模式 |
| `extract_by_pattern(filenames, segments, delimiter)` | 按确认模式提取结构化数据 |
| `auto_detect_meta()` | 保留不动（内部聚合使用） |

### main.py — +130 行

| 位置 | 变更 |
|------|------|
| 断点入口 UI（L623-644） | 新增 GroupBox：分割文件目录 + 输出目录 + 加载按钮 |
| `_load_split_dir()`（~L2025） | 断点入口逻辑：验证 → `_derive_paths` → 递归扫描 → 填充表格 |
| `PatternVerifyDialog`（~L431） | 模式验证对话框：段表格 + 修正下拉 + 分隔符选择 + 实时预览 |
| `_file_table_auto_detect()` 重写 | 收集文件名 → `detect_filename_pattern` → `PatternVerifyDialog` → `extract_by_pattern` → 追加蓝色列 |

---

## 六、架构变更

### 动态模式识别流程

```
[自动识别] 按钮
    │
    ▼
detect_filename_pattern(filenames)
    │  检测分隔符 + 逐位分类
    ▼
PatternVerifyDialog
    │  用户逐列修正 + 预览实时更新
    ▼
extract_by_pattern(filenames, confirmed_segments, delimiter)
    │  按确认模式批量解析
    ▼
表格追加蓝色识别列 + 更新分类下拉
```

### 两个入口

```
Tab1
├── 分割入口（原 Flow A）: raw → 分割 → 文件管理
└── 断点入口（新 Flow B）: 选已有目录 → 直接进入文件管理
```

---

## 七、兼容性

| 场景 | 行为 |
|------|------|
| 分割入口（原流程） | 完全不变 |
| 断点入口加载后 | 文件管理/追踪/分析正常 |
| 文件名无明确模式 | 提示"无法检测"，不添加列 |
| 用户取消对话框 | 表格恢复原状 |
| 模式检测错误 | 用户在对话框中修正 |
| `auto_detect_meta()` 仍存在 | `_aggregate_meta_from_files` 内部使用 |

---

## 八、更新日志

```
v0.3.4 (2026-07-20)
  - [feat] classify_segment() 逐位置分类函数
  - [feat] detect_filename_pattern() 动态模式检测
  - [feat] extract_by_pattern() 按模式批量提取
  - [feat] 断点入口：直接加载已有分割目录管理
  - [feat] PatternVerifyDialog 模式验证和修正对话框
  - [refactor] _file_table_auto_detect 升级为检测→验证→提取三步走
```

---

*本文档随项目迭代持续更新。*
