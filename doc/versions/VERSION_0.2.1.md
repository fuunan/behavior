# 项目版本报告 v0.2.1

> **项目名称**: 动物行为学分析平台 (BehaviorApp)
> **版本号**: 0.2.1
> **上一版本**: 0.2.0
> **报告日期**: 2026-07-20
> **更新类型**: Bug修复 (Patch Release)

---

## 一、版本概述

v0.2.1 是针对 v0.2.0 测试报告中发现的缺陷进行的 Bug 修复版本。共修复 **2 个 Critical、7 个 High、2 个 Medium** 级别缺陷，涉及 6 个源文件。

---

## 二、Bug 修复清单

### 🔴 Critical — 阻断性缺陷

| ID | 文件 | 简述 | 修复方式 |
|----|------|------|----------|
| CRIT-001 | common_utils.py | `split_one_video()` 中 `writers` 变量未定义，四分分割崩溃 | 添加 `writers = []` 初始化 + `writers.append(w)` |
| CRIT-002 | main.py | `_lbl_3ct_status` 每次类型切换重复添加到布局 | 在 `_on_type_changed()` 开头 `deleteLater()` 旧标签 |

### 🟠 High — 高危缺陷

| ID | 文件 | 简述 | 修复方式 |
|----|------|------|----------|
| HIGH-001 | epm_plugin.py | EPM掩膜生成使用 `cv2.imread`，中文路径失败 | 替换为 `imread_cn()` |
| HIGH-002 | main.py | Worker清理 `quit()` 对无事件循环线程无效 | 断开旧信号连接 + `wait(3000)` |
| HIGH-003 | main.py | `_apply_all_calibs()` 浅拷贝导致嵌套字典共享引用 | 使用 `copy.deepcopy(cfg)` |
| HIGH-004 | common_utils.py | 追踪背景采样无随机种子，结果不可复现 | 以视频名哈希为 `RandomState` 种子 |
| HIGH-005 | main.py | 类型切换时可能访问已销毁的 `_combo_social_side` | 切换前 `disconnect()` 旧信号 |
| HIGH-006 | three_chamber_plugin.py | 中心腔室 Y 范围取并集而非交集 | Y 范围改为 `max(y1) ~ min(y2)` 取交集 |
| HIGH-007 | main.py | 类型切换后导航加载可能显示不匹配背景图 | 添加显式 `_load_calibs_from_disk()` 调用 |

### 🟡 Medium — 中危缺陷

| ID | 文件 | 简述 | 修复方式 |
|----|------|------|----------|
| MED-002 | main.py | `_use_existing()` 未去重 phase 后缀导致重复 mouse_id | 剥离 `_phase1` 等后缀后去重 |
| MED-005 | 6个文件 | 分析全部失败时仍弹出"完成"提示 | 全部回调增加 `if not good: warning` 分支 |

---

## 三、文件变更

| 文件 | 变更类型 | 说明 |
|------|----------|------|
| `common_utils.py` | 修改 | CRIT-001 + HIGH-004（+4行） |
| `main.py` | 修改 | CRIT-002 + HIGH-002/003/005/007 + MED-002/005（+35行） |
| `three_chamber_plugin.py` | 修改 | HIGH-006（+1行） |
| `of_plugin.py` | 修改 | MED-005（+3行） |
| `nor_plugin.py` | 修改 | MED-005（+4行） |
| `epm_plugin.py` | 修改 | HIGH-001 + MED-005（+6行） |

---

## 四、未修复项（延后至 v0.3.0）

| ID | 级别 | 简述 | 原因 |
|----|------|------|------|
| MED-001 | Medium | NOR 物体识别基于颜色判断脆弱 | 需重新设计物体检测逻辑 |
| MED-003 | Medium | `_compute_phase_metrics` 变量类型不一致 | 不影响功能，属代码风格 |
| MED-004 | Medium | `parse_filename` 缺少格式校验 | 需统一文件名解析策略 |
| LOW-001 | Low | MovableRect 在4个文件中重复 | 需配合 v0.3.0 重构计划 |
| LOW-002 | Low | 追踪无检测时坐标回退抖动 | 需重新设计追踪算法 |

---

## 五、更新日志

```
v0.2.1 (2026-07-20)
  - [fix] 修复四分分割 writers 变量未定义导致崩溃
  - [fix] 修复 3CT 状态标签重复添加到布局
  - [fix] 修复 EPM 掩膜生成中文路径兼容性
  - [fix] 修复 Worker 清理竞态条件
  - [fix] 修复标定"应用到全部"浅拷贝问题
  - [fix] 修复追踪背景采样不可复现
  - [fix] 修复类型切换控件销毁安全
  - [fix] 修复中心腔室 Y 范围计算错误
  - [fix] 修复类型切换后导航加载
  - [fix] 修复 _use_existing phase ID 未去重
  - [fix] 修复分析全部失败时仍显示成功提示
```

---

*本文档随项目迭代持续更新。版本号规则：主版本号.次版本号.修订号 (Semantic Versioning 2.0)*
