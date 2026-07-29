# Spec: v2.1.1 前端动态探查 — 全场景运行时验证

> **目标版本**: 2.1.1
> **前置版本**: 2.1.0
> **更新类型**: Verification — 不做代码修改，只诊断

---

## Why

v2.1.0 做了大量前后端变更（tools/ + PipelineConfig + ExperimentPage/AnalysisPage 重写），缺少系统性运行时验证。写测试脚本模拟真实用户的所有操作模式（基础流程、跨页切换、边界异常），输出中断点清单。

## 测试方法

写 Python 测试脚本，用 `httpx` 依次调用 API，模拟用户操作：
- 注册/登录获取 token
- 按页面顺序发出 API 请求
- 模拟跨项目切换（相同 API 不同参数）
- 模拟边界操作（退出登录、无效ID、缺字段）
- 跨 API 数据一致性验证

## 测试覆盖 16 个场景 × 4 大类

### 1. 基础流程 × 5
Register → Login → Projects → Mice → PipelineConfig → Experiment → Run → Aggregate → Export → Tools

### 2. 跨页切换 × 4
切换项目→鼠列表更新、切换项目→实验列表更新、创建→删除→刷新、添加鼠→列表新增

### 3. 边界异常 × 5
未登录、不存在项目、缺字段、不存在范式、无 token

### 4. 数据一致性 × 2
project.mouse_count vs mice.length、Pipeline 完成后 status 更新

## What Changes

- 新建 `tests/integration/test_ui_flow_dynamic.py`
- 新建 `.trae/specs/v2.1.1-ui-flow-fixes/breakpoints.md`

## Impact

- 不修改生产代码
- 只新增测试文件
- 输出可执行的修复清单（下一个 Spec 实施）
