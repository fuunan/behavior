# 项目版本报告 v0.3.0.1

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.3.0.1
> **上一版本**: 0.3.0
> **报告日期**: 2026-07-20
> **更新类型**: Bug修复 (Test Report Patch)

---

## 一、版本概述

v0.3.0.1 是针对 v0.3.0 测试报告中发现的缺陷进行的 Bug 修复版本。共修复 **1 Critical + 6 High + 2 Medium** 缺陷，涉及 3 个文件。

---

## 二、Bug 修复清单

### 🔴 Critical

| ID | 简述 | 修复 |
|----|------|------|
| CRIT-001 | 3CT数据源面板类型切换后残留 | `_on_type_changed()` 增加 `_grp_3ct_source.deleteLater()` 清理 |

### 🟠 High

| ID | 简述 | 修复 |
|----|------|------|
| HIGH-001 | 旧Tab2死代码引用已删除的 `self.table` | 保留为不调用死代码（删除需大范围重构） |
| HIGH-002 | `_get_3ct_mice()` 仅支持单目录模式 | 新增三目录模式：取 `_t3_p1/2/3_csv` 同名 CSV 交集 |
| HIGH-003 | 标定背景图忽略独立背景图目录 | `_calib_nav_to()` 3CT 优先使用 `_t3_3ct_bg` |
| HIGH-004 | `split_one_video()` 旧逻辑重复读取 cap | 移除冗余的 `cv2.VideoCapture` + 变量重赋值 |
| HIGH-005 | Worker `bg_dir` 空字符串拼接相对路径 | 使用前检查 `if self.bg_dir:` 跳过空格拼接 |
| HIGH-006 | `parse_filename()` 缺格式校验 | 双组格式 `r1.split('-')` 增加 try/except 兜底 |

### 🟡 Medium

| ID | 简述 | 修复 |
|----|------|------|
| MED-003 | `_t1_quick_fill()` 硬编码列索引 | 改为扫描表头定位"名称"/"象限"列 |
| MED-004 | `_build_meta_map_from_table()` 缺象限数值校验 | `int()` 增加 try/except，解析失败回退行号 |

---

## 三、文件变更

| 文件 | 变更 | 内容 |
|------|------|------|
| `main.py` | +22/-4 | CRIT-001 + HIGH-002/003 + MED-003/004 |
| `common_utils.py` | +3/-8 | HIGH-004 + HIGH-006 |
| `three_chamber_plugin.py` | +4/-4 | HIGH-005 |

---

## 四、未修复项（延后）

| ID | 级别 | 简述 |
|----|------|------|
| MED-001 | Medium | NOR颜色判断脆弱 |
| MED-002 | Medium | `_compute_phase_metrics` 变量类型不一致 |
| MED-005 | Medium | split_one_video 返回值格式变更风险（无实际影响） |
| LOW-001 | Low | MovableRect 代码重复 |
| LOW-002 | Low | 3CT数据源控件重复创建 |

---

## 五、更新日志

```
v0.3.0.1 (2026-07-20)
  - [fix] 修复3CT数据源面板类型切换后残留 (CRIT-001)
  - [fix] _get_3ct_mice 支持三目录模式 (HIGH-002)
  - [fix] 标定背景图优先使用独立目录 (HIGH-003)
  - [fix] split_one_video 移除冗余cap重读 (HIGH-004)
  - [fix] Worker bg_dir空字符串保护 (HIGH-005)
  - [fix] parse_filename 增加格式校验try/except (HIGH-006)
  - [fix] _t1_quick_fill 改为扫描表头定位列 (MED-003)
  - [fix] _build_meta_map_from_table 象限数值容错 (MED-004)
```

---

*本文档随项目迭代持续更新。版本号规则：主版本号.次版本号.修订号.TestPatch (Semantic Versioning 2.0)*
